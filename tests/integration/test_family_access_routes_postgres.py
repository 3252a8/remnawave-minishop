"""Shared access through the routes of the customer's cabinet and of the admin panel."""

from __future__ import annotations

import base64
import io
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.webapp.devices import _device_hwid_token
from bot.app.web.webapp.serializers import _shared_access_payload
from bot.services import family_access
from db.dal import user_dal
from db.models import AccountRole, User
from tests.support.family_shop import (
    FATHER,
    FRIEND,
    MOM,
    OWNER,
    FamilyShop,
    Site,
    check,
    needs_postgres,
)

pytestmark = needs_postgres


def test_the_list_asks_the_panel_for_everybody_at_once_and_without_a_session() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        mom = await shop.join(await shop.invite("Mom", 2), MOM)
        friend = await shop.join(await shop.invite("Friend", 1), FRIEND)
        invited = await shop.invite("Father", 1)
        await shop.connect(OWNER, "phone", "tablet")
        await shop.connect(MOM, "mom-phone")

        sessions = 0
        answer = shop.panel.get_user_devices

        async def devices(reference: str) -> list[dict[str, Any]] | None:
            assert sessions == 0
            return await answer(reference)

        class Session:
            def __init__(self) -> None:
                self.session = shop_factory()

            async def __aenter__(self) -> AsyncSession:
                nonlocal sessions
                sessions += 1
                return await self.session.__aenter__()

            async def __aexit__(self, *error: Any) -> None:
                nonlocal sessions
                sessions -= 1
                await self.session.__aexit__(*error)

        async def hand_over(session: AsyncSession) -> None:
            row = await session.get(type(mom), mom.id)
            assert row is not None
            row.device_token = _device_hwid_token("tablet")

        await shop.run(hand_over)
        shop_factory = shop.factory
        async with shop.site() as site:
            with (
                patch.object(shop, "factory", Session),
                patch.object(shop.panel, "get_user_devices", devices),
            ):
                payload = await site.family()
            assert payload["enabled"] is True
            assert (payload["access"], payload["excess"]) == (None, None)
            assert (payload["plan"]["occupied"], payload["plan"]["devices_left"]) == (2, 4)
            people = {item["id"]: item for item in payload["members"]}
            assert [item["id"] for item in payload["members"]] == [mom.id, friend.id, invited.id]
            # The panel does not answer for the friend.
            assert [item["occupied"] for item in payload["members"]] == [1, None, None]
            assert people[mom.id]["old_device"]["token"] == _device_hwid_token("tablet")
            assert people[invited.id]["url"].startswith("https://shop.test/?family=")
            assert shop.panel.asked_together == 3

            payload = await site.family(MOM)
            assert payload["access"]["occupied"] == 1
            assert payload["access"]["ends_at"] is not None

    check(scenario)


async def _change(site: Site, user_id: int, membership: int, devices: int = 2) -> tuple[int, str]:
    status, payload = await site.post(
        "/api/family/member", user_id, id=membership, name="Mother", devices=devices
    )
    return status, payload.get("error", "")


def test_only_the_owner_makes_the_panel_count_a_persons_devices() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        await shop.subscribe(FATHER, "plus", 40)
        mom = await shop.join(await shop.invite("Mom", 3), MOM)
        await shop.connect(OWNER, "phone")
        await shop.connect(MOM, "mom-phone", "mom-laptop")
        async with shop.site() as site:
            for membership in (mom.id, mom.id + 100):
                assert await _change(site, FATHER, membership) == (404, "family_member_not_found")
            assert shop.panel.asked_together == 0

            assert await _change(site, OWNER, mom.id, 1) == (409, "family_devices_unavailable")
            assert await _change(site, OWNER, mom.id) == (200, "")
        assert (await shop.profile(MOM))["hwidDeviceLimit"] == 2

    check(scenario)


@pytest.mark.parametrize("state", ["banned", "suspended"])
def test_a_person_switched_off_by_the_administrator_can_be_edited(state: str) -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        mom = await shop.join(await shop.invite("Mom", 3), MOM)
        await shop.connect(OWNER, "phone")
        profile = await shop.connect(MOM)

        async def switch(session: AsyncSession, off: bool) -> None:
            user = await session.get(User, MOM)
            assert user is not None
            user.is_banned = off

        if state == "banned":
            await shop.run(lambda s: switch(s, True))
        else:
            # The panel does not answer for a suspended profile either.
            shop.panel.devices.pop(profile)
            await shop.edit(MOM, suspended_at=datetime.now(UTC))
        shop.panel.users[profile]["status"] = "DISABLED"

        async with shop.site() as site:
            assert await _change(site, OWNER, mom.id, 1) == (200, "")
        changed = await shop.member(mom.id)
        assert (changed.name, changed.devices) == ("Mother", 1)
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 9
        # Editing must not switch the person on.
        assert shop.panel.users[profile]["status"] == "DISABLED"
        assert shop.panel.users[profile]["hwidDeviceLimit"] == 3

        if state == "banned":
            await shop.run(lambda s: switch(s, False))
        else:
            await shop.edit(MOM, suspended_at=None)
        await shop.tick(full=True)
        assert shop.panel.users[profile]["hwidDeviceLimit"] == 1

    check(scenario)


async def _preview(site: Site, token: str, user_id: int | None = None) -> tuple[int, str]:
    status, payload = await site.post("/api/family/invitation", user_id, token=token)
    return status, payload["invitation"]["conflict"] if status == 200 else payload["error"]


def test_the_preview_of_a_link_tells_what_stops_it() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        token = str((await shop.invite("Mom", 6)).token)
        async with shop.site() as site:
            assert await _preview(site, token, MOM) == (200, "")
            assert await _preview(site, token, OWNER) == (409, "family_own_link")
            await shop.subscribe(FRIEND, "basic", 10)
            assert await _preview(site, token, FRIEND) == (200, "family_own_subscription")
            _, payload = await site.post("/api/family/invitation", FRIEND, token=token)
            ends = datetime.fromisoformat(payload["invitation"]["own_subscription_ends_at"])
            assert ends == (await shop.need(FRIEND)).end_date
            await shop.move(OWNER, "basic")
            for guest in (MOM, None):
                assert await _preview(site, token, guest) == (200, "family_owner_no_room")
            # The person's own reason comes first: the owner cannot help with it.
            assert await _preview(site, token, FRIEND) == (200, "family_own_subscription")
            status, payload = await site.post("/api/family/accept", MOM, token=token)
            assert (status, payload["error"]) == (409, "family_owner_no_room")
            await shop.edit(OWNER, end_date=datetime.now(UTC) - timedelta(days=1))
            for guest in (MOM, None):
                assert await _preview(site, token, guest) == (200, "family_owner_inactive")
            shop.service.settings.FAMILY_ACCESS_ENABLED = False
            for guest in (MOM, None):
                assert await _preview(site, token, guest) == (403, "family_disabled")

    check(scenario)


def _png(width: int, height: int) -> bytes:
    output = io.BytesIO()
    Image.new("RGBA", (width, height), (200, 30, 30, 255)).save(output, "PNG")
    return output.getvalue()


async def _portrait(shop: FamilyShop, user_id: int, image: bytes) -> None:
    await shop.run(
        lambda s: user_dal.upsert_user_telegram_avatar(
            s, user_id=user_id, file_unique_id="1", content_type="image/png", image_bytes=image
        )
    )


def test_a_link_is_shown_before_signing_in() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)

        async def introduce(session: AsyncSession) -> None:
            owner = await session.get(User, OWNER)
            assert owner is not None
            owner.first_name, owner.email = "Alex", "alex@example.com"

        await shop.run(introduce)
        invited = await shop.invite("Mom", 2, premium=True)
        token = str(invited.token)
        async with shop.site() as site:
            status, payload = await site.post("/api/family/invitation", token=token)
            assert (status, payload) == (
                200,
                {
                    "ok": True,
                    "invitation": {
                        "owner_name": "Alex",
                        "owner_avatar_url": None,
                        "devices": 2,
                        "share_premium": True,
                        "shares_traffic": False,
                        "conflict": "",
                        "own_subscription_ends_at": None,
                    },
                },
            )

            await _portrait(shop, OWNER, _png(600, 300))
            _, payload = await site.post("/api/family/invitation", token=token)
            kind, _, content = payload["invitation"]["owner_avatar_url"].partition(",")
            assert kind == "data:image/jpeg;base64"
            with Image.open(io.BytesIO(base64.b64decode(content))) as picture:
                assert (picture.format, picture.size) == ("JPEG", (192, 96))
            # A picture that cannot be read does not hide the invitation.
            await _portrait(shop, OWNER, b"not a picture")
            _, payload = await site.post("/api/family/invitation", token=token)
            assert payload["invitation"]["owner_name"] == "Alex"
            assert payload["invitation"]["owner_avatar_url"] is None

            # Everything else still needs an account.
            for path in ("/api/family", "/api/family/avatar"):
                assert (await site.get(path))[0] == 401
            assert (await site.post("/api/family/accept", token=token))[0] == 401

            assert await _preview(site, "x") == (400, "invalid_payload")
            assert await _preview(site, "x" * 43) == (404, "family_link_used")
            await shop.join(invited, MOM)
            assert await _preview(site, token) == (404, "family_link_used")
            assert await _preview(site, token, MOM) == (409, "family_already_open")

            late = await shop.invite("Friend", 1)

            async def expire(session: AsyncSession) -> None:
                row = await session.get_one(type(late), late.id)
                row.invite_expires_at = datetime.now(UTC) - timedelta(seconds=1)

            await shop.run(expire)
            assert await _preview(site, str(late.token)) == (410, "family_link_expired")

    check(scenario)


def test_visitors_have_a_limit_of_their_own() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        token = str((await shop.invite("Mom", 2)).token)
        shop.service.settings.WEBAPP_RATE_LIMIT_MAX_REQUESTS = 2
        async with shop.site() as site:
            answers = [(await _preview(site, token))[0] for _ in range(3)]
            assert answers == [200, 200, 429]
            # Whoever has signed in from the same address is not stopped by them.
            assert await _preview(site, token, MOM) == (200, "")

    check(scenario)


def test_the_owners_picture_is_for_the_person_with_access() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        image = _png(20, 20)

        async def shared(session: AsyncSession) -> dict[str, Any] | None:
            payload: dict[str, Any] | None = await _shared_access_payload(session, MOM, active=True)
            return payload

        async with shop.site() as site:
            assert (await site.picture("/api/family/avatar", MOM))[0] == 404
            assert (await site.family(MOM))["access"]["owner_avatar_url"] is None
            assert (await shop.run(shared))["owner_avatar_url"] is None

            await _portrait(shop, OWNER, image)
            url = (await site.family(MOM))["access"]["owner_avatar_url"]
            assert url.startswith("/api/family/avatar?v=")
            assert await shop.run(shared) == {
                "owner_name": "",
                "owner_avatar_url": url,
                "paused": False,
            }
            assert await site.picture(url, MOM) == (200, "image/png", image)
            for user_id in (OWNER, FRIEND):
                assert (await site.picture(url, user_id))[0] == 404

            await shop.run(lambda s: family_access.close(s, shop.service, OWNER, joined.id))
            assert (await site.picture(url, MOM))[0] == 404
            assert await shop.run(shared) is None

    check(scenario)


def test_the_offer_is_the_smallest_tariff_with_more_places() -> None:
    async def scenario(shop: FamilyShop) -> None:
        settings = shop.service.settings
        catalog = settings.tariffs_config
        assert catalog is not None
        async with shop.site() as site:

            async def offer(user_id: int = OWNER) -> tuple[str, int, int] | None:
                found = (await site.family(user_id))["offer"]
                return (found["tariff_title"], found["seats"], found["devices"]) if found else None

            # Nothing yet, a trial and a tariff that nobody can be invited to.
            assert (await site.family())["plan"] is None
            assert await offer() == ("basic", 2, 5)
            await shop.subscribe(OWNER, "basic", 3, provider="trial")
            assert (await site.family())["plan"] is None
            assert await offer() == ("basic", 2, 5)
            await shop.edit(OWNER, provider="platega")
            await shop.move(OWNER, "lite")
            assert (await site.family())["plan"]["seats"] == 0
            assert await offer() == ("basic", 2, 5)

            await shop.move(OWNER, "basic")
            assert await offer() == ("unlimited", 3, 0)
            # Without a device limit the tariff may still set one for every person.
            catalog.require("unlimited").family_member_devices = 3
            assert (await site.family())["offer"]["person_limit"] == 3
            await shop.move(OWNER, "unlimited")
            assert await offer() == ("plus", 4, 10)
            await shop.move(OWNER, "plus")
            assert await offer() is None

            # Tariffs that are not on sale are not offered.
            await shop.move(OWNER, "basic")
            catalog.require("unlimited").enabled = False
            assert await offer() == ("plus", 4, 10)

            # A tariff without a number of its own has the limit of the shop.
            catalog.require("plus").hwid_device_limit = None
            settings.USER_HWID_DEVICE_LIMIT = 7
            assert await offer() == ("plus", 4, 7)
            settings.USER_HWID_DEVICE_LIMIT = None
            assert await offer() == ("plus", 4, 0)

            await shop.join(await shop.invite("Mom", 1), MOM)
            # The person has no tariff of their own to share.
            assert await offer(MOM) == ("basic", 2, 5)
            settings.FAMILY_ACCESS_ENABLED = False
            payload = await site.family()
            # The people stay visible, so the owner can still close them.
            assert (payload["enabled"], payload["offer"], len(payload["members"])) == (
                False,
                None,
                1,
            )

    check(scenario)


async def _closing(site: Site) -> tuple[dict[str, Any] | None, dict[int, str]]:
    """What has to be freed and who would be closed on which day."""
    payload = await site.family()
    return payload["excess"], {
        item["id"]: item["closes_at"] for item in payload["members"] if item["closes_at"]
    }


async def _three(shop: FamilyShop, *devices: int) -> list[int]:
    await shop.subscribe(OWNER, "plus", 40)
    people = zip(("Mom", "Friend", "Father"), devices, (MOM, FRIEND, FATHER), strict=True)
    return [
        (await shop.join(await shop.invite(name, count), user_id)).id
        for name, count, user_id in people
    ]


def test_too_many_people_after_a_smaller_tariff() -> None:
    async def scenario(shop: FamilyShop) -> None:
        mom, friend, father = await _three(shop, 2, 2, 2)
        async with shop.site() as site:
            assert await _closing(site) == (None, {})
            await shop.move(OWNER, "basic")
            # Until the worker has set the day there is nothing to promise.
            assert await _closing(site) == ({"people": 1, "devices": 2, "until": None}, {})
            await shop.tick()
            excess, closing = await _closing(site)
            assert excess is not None
            until = datetime.fromisoformat(excess["until"])
            assert abs(until - datetime.now(UTC) - timedelta(days=7)) < timedelta(minutes=1)
            assert (excess["people"], excess["devices"]) == (1, 2)
            assert closing == {father: excess["until"]}

            # Any of them may leave; the rest fits and nobody is closed later.
            status, _ = await site.post("/api/family/close", OWNER, id=mom, status="active")
            assert status == 200
            assert await _closing(site) == (None, {})
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 1
        await shop.end_of_excess()
        await shop.tick(full=True)
        assert [(await shop.member(item)).status for item in (friend, father)] == ["active"] * 2

    check(scenario)


def test_lower_numbers_are_enough_when_only_devices_are_missing() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        mom = (await shop.join(await shop.invite("Mom", 4), MOM)).id
        friend = (await shop.join(await shop.invite("Friend", 3), FRIEND)).id
        await shop.connect(OWNER, "phone", "tablet")
        await shop.connect(MOM, "mom-phone")
        await shop.connect(FRIEND, "friend-phone")
        await shop.move(OWNER, "basic")
        await shop.tick()
        async with shop.site() as site:
            excess, closing = await _closing(site)
            assert excess is not None
            assert (excess["people"], excess["devices"]) == (0, 3)
            assert list(closing) == [friend]
            # Nobody gets more while something has to be freed.
            assert await _change(site, OWNER, friend, 4) == (409, "family_devices_unavailable")
            status, payload = await site.post("/api/family/invite", OWNER, name="A", devices=1)
            assert (status, payload["error"]) == (409, "family_full")

            assert await _change(site, OWNER, mom, 2) == (200, "")
            excess, closing = await _closing(site)
            assert excess is not None and excess["devices"] == 1
            assert list(closing) == [friend]
            assert await _change(site, OWNER, friend, 2) == (200, "")
            assert await _closing(site) == (None, {})
        for membership in (mom, friend):
            assert (await shop.member(membership)).choose_until is None

    check(scenario)


def test_the_shop_closes_exactly_those_it_named() -> None:
    async def scenario(shop: FamilyShop) -> None:
        # Five devices: the first and the third fit next to the owner's own, the second does not.
        people = await _three(shop, 3, 3, 1)
        await shop.move(OWNER, "basic")
        await shop.tick()
        async with shop.site() as site:
            _, named = await _closing(site)
            assert list(named) == [people[1]]
            await shop.end_of_excess()
            await shop.tick()
            assert await _closing(site) == (None, {})
        closed = [item for item in people if (await shop.member(item)).status == "closed"]
        assert closed == list(named)
        assert (await shop.member(people[1])).close_reason == "no_room"
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 1

    check(scenario)


def test_a_bigger_tariff_ends_the_excess() -> None:
    async def scenario(shop: FamilyShop) -> None:
        people = await _three(shop, 2, 2, 2)
        await shop.move(OWNER, "basic")
        await shop.tick()
        await shop.move(OWNER, "plus")
        async with shop.site() as site:
            assert await _closing(site) == (None, {})
        await shop.end_of_excess()
        await shop.tick()
        for membership in people:
            member = await shop.member(membership)
            assert (member.status, member.choose_until) == ("active", None)

    check(scenario)


def test_the_administrator_sees_the_same_days() -> None:
    async def scenario(shop: FamilyShop) -> None:
        mom, friend, father = await _three(shop, 1, 1, 1)

        async def promote(session: AsyncSession) -> None:
            session.add(AccountRole(user_id=FRIEND, role="admin"))

        await shop.run(promote)
        await shop.move(OWNER, "basic")
        await shop.tick()
        until = (await shop.member(father)).choose_until
        assert until is not None
        async with shop.site() as site:
            assert (await site.get("/api/admin/family", MOM))[0] == 403
            status, payload = await site.get("/api/admin/family", FRIEND)
            assert status == 200
            [shared] = payload["families"]
            assert (shared["tariff_title"], shared["capacity"]) == ("basic", 5)
            assert {item["id"]: item["closes_at"] is not None for item in shared["members"]} == {
                mom: False,
                friend: False,
                father: True,
            }
            _, payload = await site.get(f"/api/admin/users/{FATHER}/family", FRIEND)
            assert payload["owner"]["user_id"] == OWNER
            assert datetime.fromisoformat(payload["received"]["closes_at"]) == until
            _, payload = await site.get(f"/api/admin/users/{MOM}/family", FRIEND)
            assert payload["received"]["closes_at"] is None
            assert payload["received"]["returns_devices"] is True

            # Closing one of the others from the owner's card frees the place.
            status, payload = await site.post(
                f"/api/admin/users/{OWNER}/family/{mom}/close", FRIEND
            )
            assert status == 200
            assert [(item["id"], item["closes_at"]) for item in payload["given"]] == [
                (friend, None),
                (father, None),
            ]

    check(scenario)


@pytest.mark.parametrize("late_charge", [False, True])
def test_the_time_to_make_room_waits_for_the_renewal(late_charge: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        people = await _three(shop, 1, 1, 1)
        await shop.move(OWNER, "basic")
        await shop.tick()
        await shop.end_of_excess()
        now = datetime.now(UTC)
        ended = now - (timedelta(minutes=5) if late_charge else timedelta(days=2))
        await shop.edit(OWNER, end_date=ended)
        for user_id in (MOM, FRIEND, FATHER):
            await shop.edit(user_id, end_date=ended)
        await shop.tick()
        kept = [(await shop.member(item)).choose_until is not None for item in people]
        # A charge that is a few minutes late renews the same days, without a second notice.
        assert any(kept) is late_charge
        if late_charge:
            return
        await shop.edit(OWNER, end_date=now + timedelta(days=30))
        await shop.tick()
        async with shop.site() as site:
            excess, closing = await _closing(site)
            assert excess is not None and list(closing) == [people[2]]
            until = datetime.fromisoformat(excess["until"])
            assert abs(until - now - timedelta(days=7)) < timedelta(minutes=1)
        assert [(await shop.member(item)).status for item in people] == ["active"] * 3

    check(scenario)


def test_a_tariff_deleted_from_the_catalog_is_not_an_ended_subscription() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        await shop.join(await shop.invite("Mom", 2), MOM)
        async with shop.site() as site:
            assert (await site.family())["active"] is True
            catalog = shop.service.settings.tariffs_config
            assert catalog is not None
            catalog.tariffs = [item for item in catalog.tariffs if item.key != "plus"]
            payload = await site.family()
            assert (payload["active"], payload["plan"]) == (True, None)
            await shop.edit(OWNER, end_date=datetime.now(UTC) - timedelta(days=1))
            payload = await site.family()
            assert (payload["active"], payload["plan"]) == (False, None)

    check(scenario)


def test_premium_servers_are_promised_only_while_the_tariff_has_them() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        await shop.join(await shop.invite("Mom", 1, premium=True), MOM)
        token = str((await shop.invite("Friend", 1, premium=True)).token)
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None

        async def promised(site: Site) -> tuple[bool, bool]:
            _, link = await site.post("/api/family/invitation", token=token)
            access = (await site.family(MOM))["access"]
            return access["share_premium"], link["invitation"]["share_premium"]

        async with shop.site() as site:
            assert await promised(site) == (True, True)
            tariff = catalog.require("plus")
            tariff.premium_squad_uuids, tariff.premium_monthly_gb = [], 0
            await shop.tick(full=True)
            assert await promised(site) == (False, False)

    check(scenario)
