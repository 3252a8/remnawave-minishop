"""A shop with a fake panel on real PostgreSQL, for the tests of shared access."""

from __future__ import annotations

import asyncio
import os
import uuid
import warnings
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from aiohttp.web_exceptions import NotAppKeyWarning
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl import family as admin_family
from bot.app.web.admin_api_impl.auth import admin_auth_middleware
from bot.app.web.admin_api_impl.users_traffic_reset import admin_user_traffic_reset_route
from bot.app.web.context import (
    BOT_USERNAME,
    SESSION_FACTORY,
    SETTINGS,
    SUBSCRIPTION_SERVICE,
    WEBAPP_RATE_LIMIT_BUCKETS,
    WEBAPP_RATE_LIMIT_LOCK,
)
from bot.app.web.webapp import family
from bot.app.web.webapp.family_avatar import family_avatar_route
from bot.app.web.webapp_auth import create_webapp_session_token
from bot.services import family_access
from bot.services.account_checkout_merge import merge_confirmed_accounts
from bot.services.family_access import FamilyAccessError
from bot.services.family_access_worker import family_access_tick
from bot.services.subscription_service_impl.core import SubscriptionService
from config.settings import get_settings
from config.tariffs_config import TariffsConfig
from db.dal import family_dal, subscription_dal
from db.family_models import FamilyMember
from db.models import Payment, Subscription, User

URL = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
needs_postgres = pytest.mark.skipif(not URL, reason="Disposable PostgreSQL URL is required")

OWNER, MOM, FRIEND, FATHER = 101, 102, 103, 104
MAIN, PREMIUM, EXTRA = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
GIB = 1024**3
LIMITS = {
    "basic": 5,
    "plus": 10,
    "unlimited": 0,
    "lite": 1,
    "extra": 5,
    "endless": 5,
    "quota": 5,
    "small": 5,
    "capped": 0,
}


def _catalog() -> TariffsConfig:
    def tariff(key: str, devices: int, people: int, **values: Any) -> dict[str, Any]:
        return {
            "key": key,
            "names": {"en": key},
            "descriptions": {"en": ""},
            "billing_model": "period",
            "monthly_gb": 0,
            "prices_rub": {"1": 200},
            "prices_stars": {"1": 100},
            "enabled_periods": [1],
            "squad_uuids": [MAIN],
            "premium_squad_uuids": [PREMIUM],
            "premium_monthly_gb": 65,
            "hwid_device_limit": devices,
            "family_members": people,
            **values,
        }

    no_premium: dict[str, Any] = {"premium_squad_uuids": [], "premium_monthly_gb": None}
    return TariffsConfig.model_validate(
        {
            "default_tariff": "basic",
            "tariffs": [
                tariff("basic", LIMITS["basic"], 2),
                tariff("plus", LIMITS["plus"], 4),
                # Without a device limit there is nothing to divide.
                tariff("unlimited", LIMITS["unlimited"], 3),
                tariff("lite", LIMITS["lite"], 0),
                tariff("metered", 5, 0, monthly_gb=100),
                # A server that no other tariff has.
                tariff("extra", LIMITS["extra"], 2, squad_uuids=[MAIN, EXTRA]),
                # Only regular traffic: without a limit, then with one.
                tariff("endless", LIMITS["endless"], 2, **no_premium),
                tariff("quota", LIMITS["quota"], 2, monthly_gb=100, **no_premium),
                tariff("small", LIMITS["small"], 2, monthly_gb=40, **no_premium),
                tariff("capped", LIMITS["capped"], 2, family_member_devices=3),
                {
                    "key": "packs",
                    "names": {"en": "packs"},
                    "descriptions": {"en": ""},
                    "billing_model": "traffic",
                    "squad_uuids": [MAIN],
                    "traffic_packages": {"rub": [{"gb": 10, "price": 50}]},
                },
            ],
        }
    )


class FakePanel:
    """Keeps profiles in memory and answers like Remnawave."""

    def __init__(self) -> None:
        self.users: dict[str, dict[str, Any]] = {}
        self.available = True
        # Profiles the panel refuses to change.
        self.broken: set[str] = set()
        # Connected devices by profile; the panel does not answer for an unknown one.
        self.devices: dict[str, list[str]] = {}
        # Profiles for which the request for devices never ends, so the client gives up.
        self.hanging: set[str] = set()
        self.asked_together = self._asking = 0

    async def create_panel_user(self, **kwargs: Any) -> dict[str, Any]:
        reference = str(uuid.uuid4())
        self.users[reference] = {
            "uuid": reference,
            "shortUuid": reference[:8],
            "username": kwargs["username_on_panel"],
            "status": "ACTIVE",
            "expireAt": kwargs["expire_at"].isoformat(),
            "hwidDeviceLimit": kwargs["hwid_device_limit"],
            "trafficLimitBytes": kwargs["default_traffic_limit_bytes"],
            "trafficLimitStrategy": kwargs["default_traffic_limit_strategy"],
            "activeInternalSquads": [{"uuid": item} for item in kwargs["specific_squad_uuids"]],
            "externalSquadUuid": None,
            "telegramId": kwargs["telegram_id"],
            "description": kwargs["description"],
            "tag": kwargs["tag"],
            "userTraffic": {"usedTrafficBytes": 0, "lifetimeUsedTrafficBytes": 0},
        }
        return {"response": dict(self.users[reference])}

    async def update_user_details_on_panel(
        self, reference: str, payload: dict[str, Any], **_: Any
    ) -> dict[str, Any] | None:
        if not self.available or reference in self.broken:
            return None
        user = self.users[reference]
        for key, value in payload.items():
            if key == "activeInternalSquads":
                value = [{"uuid": item} for item in value]
            user[key] = value
        return dict(user)

    async def get_user_by_uuid(self, reference: str, **_: Any) -> dict[str, Any] | None:
        return dict(self.users[reference]) if reference in self.users else None

    async def get_user_by_uuid_lookup(self, reference: str) -> dict[str, Any]:
        user = self.users.get(reference)
        return {"ok": user is not None, "user": user, "not_found": self.available and user is None}

    async def reset_user_traffic(self, reference: str) -> bool:
        if not self.available or reference in self.broken:
            return False
        self.restart(reference)
        return True

    async def get_user_devices(
        self, reference: str, *, force_refresh: bool = False
    ) -> list[dict[str, Any]] | None:
        self._asking += 1
        self.asked_together = max(self.asked_together, self._asking)
        await asyncio.sleep(0.01)
        self._asking -= 1
        if reference in self.hanging:
            raise TimeoutError
        if not self.available or reference not in self.devices:
            return None
        return [{"hwid": hwid} for hwid in self.devices[reference]]

    def spend(self, reference: str, used: int) -> None:
        """Set the counter of regular traffic."""
        self.users[reference]["userTraffic"] = {
            "usedTrafficBytes": used,
            "lifetimeUsedTrafficBytes": 500 * GIB,
        }

    def use(self, reference: str, count: int) -> None:
        """Spend regular traffic as a device does: both counters grow."""
        traffic = self.users[reference]["userTraffic"]
        self.users[reference]["userTraffic"] = {key: traffic[key] + count for key in traffic}

    def restart(self, reference: str) -> None:
        """A new period of the profile: only the counter of the period starts from zero."""
        user = self.users[reference]
        user["userTraffic"] = {**user["userTraffic"], "usedTrafficBytes": 0}
        user["lastTrafficResetAt"] = datetime.now(UTC).isoformat()

    async def get_users_by_filter(self, **_: Any) -> list[dict[str, Any]]:
        return []

    def squads(self, reference: str) -> set[str]:
        return {item["uuid"] for item in self.users[reference]["activeInternalSquads"]}


class Site:
    """Requests to the web part of the shop, signed in as a customer or not at all."""

    def __init__(self, client: TestClient[Any, Any], shop: FamilyShop) -> None:
        self.client = client
        self.shop = shop

    def _headers(self, user_id: int | None) -> dict[str, str]:
        if user_id is None:
            return {}
        token = create_webapp_session_token(self.shop.service.settings, user_id)
        return {"Authorization": f"Bearer {token}"}

    async def get(self, path: str, user_id: int | None = None) -> tuple[int, dict[str, Any]]:
        async with self.client.get(path, headers=self._headers(user_id)) as response:
            return response.status, await response.json()

    async def post(
        self, path: str, user_id: int | None = None, **body: Any
    ) -> tuple[int, dict[str, Any]]:
        async with self.client.post(path, headers=self._headers(user_id), json=body) as response:
            return response.status, await response.json()

    async def picture(self, path: str, user_id: int | None = None) -> tuple[int, str, bytes]:
        async with self.client.get(path, headers=self._headers(user_id)) as response:
            return response.status, response.content_type, await response.read()

    async def family(self, user_id: int = OWNER) -> dict[str, Any]:
        status, payload = await self.get("/api/family", user_id)
        assert (status, payload["ok"]) == (200, True)
        return payload


class FamilyShop:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.factory = factory
        self.panel = FakePanel()
        settings = get_settings().model_copy(
            update={
                "FAMILY_ACCESS_ENABLED": True,
                "FAMILY_ACCESS_INVITE_DAYS": 3,
                "FAMILY_ACCESS_CHOICE_DAYS": 7,
                "REDIS_URL": "",
                "SUBSCRIPTION_MINI_APP_URL": "https://shop.test",
                "WEBAPP_SESSION_SECRET": "family-session-secret",
            }
        )
        # A class of its own: the shop of these tests must not change the settings of others.
        catalog = _catalog()
        settings.__class__ = type(
            "ShopSettings", (type(settings),), {"tariffs_config": property(lambda _self: catalog)}
        )
        self.service = SubscriptionService(settings, self.panel, None, None)  # type: ignore[arg-type]

    async def run(self, action: Callable[[AsyncSession], Awaitable[Any]]) -> Any:
        async with self.factory() as session:
            result = await action(session)
            await session.commit()
            return result

    async def subscribe(
        self, user_id: int, tariff: str, days: int, provider: str = "platega"
    ) -> None:
        end_at = datetime.now(UTC) + timedelta(days=days)
        reference = str(uuid.uuid4())
        devices = LIMITS[tariff]
        self.panel.users[reference] = {
            "uuid": reference,
            "shortUuid": reference[:8],
            "status": "ACTIVE",
            "expireAt": end_at.isoformat(),
            "hwidDeviceLimit": devices,
            "trafficLimitBytes": 0,
            "activeInternalSquads": [{"uuid": MAIN}, {"uuid": PREMIUM}],
            "telegramId": user_id,
            "userTraffic": {"usedTrafficBytes": 0, "lifetimeUsedTrafficBytes": 0},
        }

        async def add(session: AsyncSession) -> None:
            user = await session.get(User, user_id)
            assert user is not None
            user.panel_user_uuid = reference
            session.add(
                Subscription(
                    user_id=user_id,
                    panel_user_uuid=reference,
                    panel_subscription_uuid=reference[:8],
                    start_date=datetime.now(UTC),
                    end_date=end_at,
                    is_active=True,
                    status_from_panel="ACTIVE",
                    provider=provider,
                    tariff_key=tariff,
                    hwid_device_limit=devices,
                )
            )

        await self.run(add)

    async def buy(self, user_id: int, tariff: str) -> dict[str, Any] | None:
        """A paid month, with everything that the payment brings about."""

        async def pay(session: AsyncSession) -> dict[str, Any] | None:
            payment = Payment(
                user_id=user_id,
                amount=200,
                currency="RUB",
                status="succeeded",
                provider="platega",
                sale_mode=f"subscription@{tariff}",
                tariff_key=tariff,
                subscription_duration_months=1,
            )
            session.add(payment)
            await session.flush()
            result: dict[str, Any] | None = await self.service.activate_subscription(
                session,
                user_id,
                1,
                200,
                payment.payment_id,
                provider="platega",
                sale_mode=f"subscription@{tariff}",
                tariff_key=tariff,
            )
            return result

        result: dict[str, Any] | None = await self.run(pay)
        return result

    async def move(self, user_id: int, tariff: str, **values: Any) -> None:
        """What a change of the tariff leaves on the row."""
        await self.edit(user_id, tariff_key=tariff, hwid_device_limit=LIMITS[tariff], **values)

    async def connect(self, user_id: int, *hwids: str) -> str:
        reference = str((await self.need(user_id)).panel_user_uuid)
        self.panel.devices[reference] = list(hwids)
        return reference

    async def invite(
        self, name: str, devices: int, *, premium: bool = False, used: int | None = 1
    ) -> FamilyMember:
        return await self.run(
            lambda s: family_access.invite(
                s,
                self.service,
                OWNER,
                name=name,
                devices=devices,
                share_premium=premium,
                occupied=used,
            )
        )

    async def join(self, member: FamilyMember, user_id: int) -> FamilyMember:
        return await self.run(
            lambda s: family_access.accept(
                s, self.service, token=str(member.token), user_id=user_id
            )
        )

    async def service_subscription(self, session: AsyncSession, user_id: int) -> Subscription:
        """The row itself, to change within ``run``."""
        sub = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
        assert sub is not None
        return sub

    async def active(self, user_id: int) -> Subscription | None:
        return await self.run(
            lambda s: subscription_dal.get_active_subscription_by_user_id(s, user_id)
        )

    async def need(self, user_id: int) -> Subscription:
        sub = await self.active(user_id)
        assert sub is not None
        return sub

    async def profile(self, user_id: int) -> dict[str, Any]:
        profile: dict[str, Any] = self.panel.users[str((await self.need(user_id)).panel_user_uuid)]
        return profile

    async def member(self, member_id: int) -> FamilyMember:
        found = await self.run(lambda s: s.get(FamilyMember, member_id))
        assert found is not None
        return found

    async def edit(self, user_id: int, **values: Any) -> None:
        async def apply(session: AsyncSession) -> None:
            sub = await session.scalar(
                select(Subscription)
                .where(Subscription.user_id == user_id)
                .order_by(Subscription.subscription_id.desc())
                .limit(1)
            )
            assert sub is not None
            for key, value in values.items():
                setattr(sub, key, value)

        await self.run(apply)

    async def merge(self, source: int, target: int) -> None:
        async def apply(session: AsyncSession) -> None:
            user = await session.get(User, source)
            assert user is not None
            user.telegram_id = None
            await session.flush()
            await merge_confirmed_accounts(
                self.service,
                session,
                source_user_id=source,
                target_user_id=target,
                reason="test",
                send_user_email=False,
            )

        await self.run(apply)

    async def tick(self, *, full: bool = False) -> None:
        await family_access_tick(self.factory, self.service, full=full)

    async def end_of_excess(self) -> None:
        """The day by which the owner had to free places has come."""

        async def apply(session: AsyncSession) -> None:
            for member in await family_dal.open_for_owner(session, OWNER):
                if member.choose_until is not None:
                    member.choose_until = datetime.now(UTC) - timedelta(seconds=1)

        await self.run(apply)

    @asynccontextmanager
    async def site(self) -> AsyncIterator[Site]:
        app = web.Application(middlewares=[admin_auth_middleware])
        app[SETTINGS] = self.service.settings
        # Looked up with every request: a test may replace the factory.
        app[SESSION_FACTORY] = cast(Any, lambda: self.factory())
        app[SUBSCRIPTION_SERVICE] = self.service
        app[BOT_USERNAME] = "shop_bot"
        app[WEBAPP_RATE_LIMIT_BUCKETS] = {}
        app[WEBAPP_RATE_LIMIT_LOCK] = asyncio.Lock()
        app.router.add_get("/api/family", family.family_route)
        app.router.add_get("/api/family/avatar", family_avatar_route)
        for action, handler in {
            "invite": family.family_invite_route,
            "member": family.family_member_route,
            "close": family.family_close_route,
            "leave": family.family_leave_route,
            "invitation": family.family_invitation_route,
            "accept": family.family_accept_route,
        }.items():
            app.router.add_post(f"/api/family/{action}", handler)
        app.router.add_get("/api/admin/family", admin_family.admin_families_route)
        app.router.add_get(
            r"/api/admin/users/{user_id:\d+}/family", admin_family.admin_user_family_route
        )
        app.router.add_post(
            r"/api/admin/users/{user_id:\d+}/traffic-reset", admin_user_traffic_reset_route
        )
        app.router.add_post(
            r"/api/admin/users/{user_id:\d+}/family/{member_id:\d+}/close",
            admin_family.admin_family_close_route,
        )
        with warnings.catch_warnings():
            # The check of the administrator's role keeps its answer under a plain string key.
            warnings.simplefilter("ignore", NotAppKeyWarning)
            async with TestClient(TestServer(app, host="127.0.0.1")) as client:
                yield Site(client, self)


@asynccontextmanager
async def _shop() -> AsyncIterator[FamilyShop]:
    schema = "family_" + uuid.uuid4().hex
    admin = create_async_engine(URL)
    async with admin.begin() as connection:
        await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_async_engine(URL, connect_args={"server_settings": {"search_path": schema}})
    try:
        async with engine.begin() as connection:
            await connection.run_sync(User.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory.begin() as session:
            session.add_all(
                [User(user_id=item, telegram_id=item) for item in (OWNER, MOM, FRIEND, FATHER)]
            )
        yield FamilyShop(factory)
    finally:
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        await admin.dispose()


def check(scenario: Callable[[FamilyShop], Awaitable[None]]) -> None:
    async def run() -> None:
        async with _shop() as shop:
            await scenario(shop)

    asyncio.run(run())


def code(error: pytest.ExceptionInfo[FamilyAccessError]) -> str:
    return str(error.value.code)
