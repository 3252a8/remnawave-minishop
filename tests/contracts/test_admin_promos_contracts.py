from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web

import bot.app.web.admin_api  # noqa: F401 - populates admin_api_impl module namespaces
from bot.app.web.admin_api_impl import common as common_module
from bot.app.web.admin_api_impl import promos as promos_module
from bot.app.web.admin_api_impl.schemas import (
    PromoActivationOut,
    PromoCreateBody,
    PromoOptionOut,
    PromoOut,
    PromoUpdateBody,
)


class _FakeRequest:
    def __init__(self, payload, *, app=None, match_info=None, query=None):
        self._payload = payload
        self.app = app or {}
        self.match_info = match_info or {}
        self.query = query or {}

    async def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class _FakeSession:
    def __init__(self):
        self.commit = AsyncMock()
        self.refresh = AsyncMock()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None


def _promo(**overrides):
    values = {
        "promo_code_id": 5,
        "code": "GIFT",
        "bonus_days": 7,
        "regular_traffic_gb": None,
        "premium_traffic_gb": None,
        "max_activations": 3,
        "current_activations": 1,
        "is_active": True,
        "valid_until": datetime(2026, 1, 8, tzinfo=UTC),
        "created_at": datetime(2026, 1, 1, tzinfo=UTC),
        "created_by_admin_id": 100,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _settings():
    return SimpleNamespace(
        PROMO_DURATION_MULTIPLIER_MAX=12.0,
        PROMO_TRAFFIC_MULTIPLIER_MAX=12.0,
        SUBSCRIPTION_MINI_APP_URL=None,
        balance_settings=SimpleNamespace(currency="RUB"),
    )


def _json_body(response):
    return json.loads(response.text)


def _run_direct_bad_request(coro):
    try:
        return asyncio.run(coro)
    except web.HTTPBadRequest as exc:
        return exc


def test_promo_response_model_matches_legacy_serializer():
    promo = _promo(created_by_admin_id=None)

    assert PromoOut.from_orm_promo(promo).model_dump(mode="json") == common_module._serialize_promo(
        promo
    )


def test_promo_response_can_include_application_links():
    promo = _promo(code="SAVE20")
    request = _FakeRequest(
        {},
        app={
            "bot_username": "shop_bot",
            "settings": SimpleNamespace(
                SUBSCRIPTION_MINI_APP_URL="https://app.example.com/webapp?lang=ru",
            ),
        },
    )

    payload = promos_module._serialize_promo_for_request(request, promo)

    assert payload["bot_link"] == "https://t.me/shop_bot?start=promo_SAVE20"
    assert payload["webapp_link"] == "https://app.example.com/webapp?lang=ru&startapp=promo_SAVE20"


def test_personal_promo_response_labels_existing_and_new_issuers():
    for fields, expected in (
        ({"origin": "admin"}, ("manual", None, None)),
        ({"origin": "birthday-2026"}, ("birthday", None, None)),
        ({"origin": "extension"}, ("plugin", None, None)),
        ({"origin": "survey_10"}, ("survey", None, None)),
        ({"origin": "legacy"}, ("unknown", None, None)),
        (
            {"origin": "example_offer_24", "owner_plugin_id": "example"},
            ("plugin", "example", "offer_24"),
        ),
        (
            {"origin": "extension", "issuer_plugin_id": "rewards", "issuance_reason": "Welcome"},
            ("plugin", "rewards", "Welcome"),
        ),
    ):
        source = PromoOut.from_orm_promo(_promo(user_id=77, **fields)).issuance_source
        assert source is not None
        assert (source.kind, source.plugin, source.reason) == expected
    assert PromoOut.from_orm_promo(_promo(origin="admin")).issuance_source is None


def test_promo_list_pages_each_kind_separately_and_names_the_owner():
    promo = _promo(user_id=77, code="OWNED")

    async def run():
        session = _FakeSession()
        request = _FakeRequest(
            {},
            app={
                "async_session_factory": lambda: session,
                "settings": _settings(),
                "bot_username": "shop_bot",
            },
            query={
                "kind": "personal",
                "page": "0",
                "page_size": "25",
                "sort": "code_desc",
                "search": "own",
                "status": "active",
                "scope": "subscription",
            },
        )
        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_all_promo_codes_with_details",
                AsyncMock(return_value=[promo]),
            ) as list_promos,
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_codes_count",
                AsyncMock(return_value=1),
            ) as count_promos,
            patch.object(
                promos_module.user_reads_dal,
                "get_user_labels",
                AsyncMock(return_value={77: ("neo", "Thomas Anderson")}),
            ) as labels,
        ):
            return (
                await promos_module.admin_promos_list_route(request),
                list_promos,
                count_promos,
                labels,
            )

    response, list_promos, count_promos, labels = asyncio.run(run())

    # The tab is a server-side filter, so its paging and total never mix kinds.
    assert list_promos.await_args.kwargs["personal"] is True
    assert list_promos.await_args.kwargs["sort"] == "code_desc"
    assert list_promos.await_args.kwargs["search"] == "own"
    assert list_promos.await_args.kwargs["status"] == "active"
    assert list_promos.await_args.kwargs["scope"] == "subscription"
    assert count_promos.await_args_list[0].kwargs == {
        "personal": True,
        "search": "own",
        "status": "active",
        "scope": "subscription",
    }
    assert labels.await_args.args[1] == [77]
    row = _json_body(response)["promos"][0]
    assert (row["user_id"], row["user_username"], row["user_name"]) == (
        77,
        "neo",
        "Thomas Anderson",
    )


def test_promo_list_without_a_kind_lists_every_code():
    async def run():
        session = _FakeSession()
        request = _FakeRequest(
            {},
            app={
                "async_session_factory": lambda: session,
                "settings": _settings(),
                "bot_username": "shop_bot",
            },
            query={},
        )
        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_all_promo_codes_with_details",
                AsyncMock(return_value=[]),
            ) as list_promos,
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_codes_count",
                AsyncMock(return_value=0),
            ),
        ):
            await promos_module.admin_promos_list_route(request)
            return list_promos

    assert asyncio.run(run()).await_args.kwargs["personal"] is None


def test_promo_options_reserve_space_for_shared_codes_before_personal_codes():
    shared = _promo(code="SHARED", user_id=None)
    personal = _promo(code="PERSONAL", user_id=77)

    async def run():
        session = _FakeSession()
        request = _FakeRequest(
            {},
            app={"async_session_factory": lambda: session},
            query={},
        )
        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_usable_promo_codes_for_picker",
                AsyncMock(side_effect=[[shared], [personal]]),
            ) as list_promos,
        ):
            response = await promos_module.admin_promo_options_route(request)
            return response, list_promos

    response, list_promos = asyncio.run(run())

    assert [call.kwargs["personal"] for call in list_promos.await_args_list] == [False, True]
    assert [call.kwargs["limit"] for call in list_promos.await_args_list] == [50, 50]
    assert [item["code"] for item in _json_body(response)["promos"]] == ["SHARED", "PERSONAL"]
    assert _json_body(response)["promos"] == [
        PromoOptionOut.from_orm_promo(shared).model_dump(mode="json"),
        PromoOptionOut.from_orm_promo(personal).model_dump(mode="json"),
    ]


def test_promo_options_searches_all_ownership_kinds_with_a_bounded_query():
    promo = _promo(code="PERSONAL", user_id=77)

    async def run():
        session = _FakeSession()
        request = _FakeRequest(
            {},
            app={"async_session_factory": lambda: session},
            query={"query": "  person  "},
        )
        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_usable_promo_codes_for_picker",
                AsyncMock(return_value=[promo]),
            ) as list_promos,
        ):
            await promos_module.admin_promo_options_route(request)
            return list_promos

    call = asyncio.run(run()).await_args

    assert call.kwargs == {"search": "person", "personal": None, "limit": 100}


def test_promo_owner_is_read_only_for_the_admin_api():
    # Core stores and shows the owner; nothing in the admin API assigns or
    # clears one, so a personal code can only be minted by whoever issues it.
    assert "user_id" not in PromoCreateBody.model_fields
    assert "user_id" not in PromoUpdateBody.model_fields
    assert "user_id" in PromoOut.model_fields


def test_promo_create_rejects_malformed_json():
    async def run():
        request = _FakeRequest(ValueError("bad json"))

        with patch.object(promos_module, "_require_admin_user_id", return_value=100):
            return await promos_module.admin_promo_create_route(request)

    response = _run_direct_bad_request(run())

    assert response.status == 400
    assert _json_body(response)["error"] == "invalid_payload"


def test_promo_create_uses_typed_body_and_response_model():
    async def run():
        session = _FakeSession()
        promo = _promo(valid_until=None)
        request = _FakeRequest(
            {
                "code": " gift ",
                "bonus_days": "7",
                "max_activations": "3",
                "valid_days": "",
                "ignored": "compatible",
            },
            app={"async_session_factory": lambda: session, "settings": _settings()},
        )

        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_code",
                AsyncMock(return_value=None),
            ) as get_existing,
            patch.object(
                promos_module.promo_code_dal,
                "create_promo_code",
                AsyncMock(return_value=promo),
            ) as create_promo,
        ):
            response = await promos_module.admin_promo_create_route(request)
        return response, session, promo, get_existing, create_promo

    response, session, promo, get_existing, create_promo = asyncio.run(run())

    assert response.status == 200
    get_existing.assert_awaited_once_with(session, "GIFT")
    created_payload = create_promo.await_args.args[1]
    assert created_payload == {
        "code": "GIFT",
        "bonus_days": 7,
        "regular_traffic_gb": None,
        "premium_traffic_gb": None,
        "balance_amount_minor": None,
        "balance_currency": None,
        "discount_percent": None,
        "duration_multiplier": None,
        "traffic_multiplier": None,
        "bonus_requires_payment": False,
        "new_customers_only": False,
        "applies_to": "all",
        "min_subscription_months": None,
        "min_subscription_days": None,
        "target_tariff_key": None,
        "subscription_tariff_key": None,
        "exact_subscription_days": None,
        "min_traffic_gb": None,
        "origin": "admin",
        "max_activations": 3,
        "max_uses_per_user": 1,
        "valid_until": None,
        "created_by_admin_id": 100,
        # No owner was named, so the code stays shared.
        "owner_plugin_id": None,
        "issuer_plugin_id": None,
        "issuance_reason": None,
        "user_id": None,
        "is_active": True,
    }
    session.commit.assert_awaited_once()
    assert _json_body(response)["promo"] == PromoOut.from_orm_promo(promo).model_dump(mode="json")


def test_promo_create_accepts_multiple_effects():
    body = PromoCreateBody.model_validate(
        {
            "code": "gift",
            "bonus_days": 7,
            "regular_traffic_gb": 50,
            "premium_traffic_gb": 20,
            "discount_percent": 10,
            "applies_to": "subscription",
            "max_activations": 3,
        }
    )

    effects = body.to_effects()
    assert effects.active_effect_count == 4
    assert effects.regular_traffic_gb == 50
    assert effects.premium_traffic_gb == 20


def test_promo_create_keeps_invalid_valid_days_error_code():
    async def run():
        request = _FakeRequest(
            {"code": "gift", "bonus_days": 7, "max_activations": 3, "valid_days": "abc"}
        )

        with patch.object(promos_module, "_require_admin_user_id", return_value=100):
            return await promos_module.admin_promo_create_route(request)

    response = asyncio.run(run())

    assert response.status == 400
    assert _json_body(response)["error"] == "invalid_valid_days"


def test_promo_update_cannot_turn_repeat_purchases_into_unlimited_free_grants():
    async def run():
        session = _FakeSession()
        promo = _promo(discount_percent=10, max_uses_per_user=None)
        request = _FakeRequest(
            {"discount_percent": None},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )
        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(promos_module.promo_code_dal, "update_promo_code", AsyncMock()) as update,
        ):
            response = await promos_module.admin_promo_update_route(request)
        update.assert_not_awaited()
        session.commit.assert_not_awaited()
        return response

    response = asyncio.run(run())
    assert response.status == 400
    assert "repeat_requires_paid_purchase" in response.text


def test_promo_update_cannot_enable_new_customers_only_with_repeat_uses():
    async def run():
        session = _FakeSession()
        promo = _promo(discount_percent=10, max_uses_per_user=3)
        request = _FakeRequest(
            {"new_customers_only": True},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )
        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(promos_module.promo_code_dal, "update_promo_code", AsyncMock()) as update,
        ):
            response = await promos_module.admin_promo_update_route(request)
        update.assert_not_awaited()
        session.commit.assert_not_awaited()
        return response

    response = asyncio.run(run())
    assert response.status == 400
    assert "new_customers_only_single_use" in response.text


def test_promo_update_persists_new_customers_only_flag():
    async def run():
        session = _FakeSession()
        promo = _promo(discount_percent=15, new_customers_only=False)
        updated = _promo(discount_percent=15, new_customers_only=True)
        request = _FakeRequest(
            {"new_customers_only": True},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )
        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "update_promo_code",
                AsyncMock(return_value=updated),
            ) as update,
        ):
            response = await promos_module.admin_promo_update_route(request)
        return response, update

    response, update = asyncio.run(run())
    assert response.status == 200
    assert update.await_args.args[2] == {"new_customers_only": True}
    assert _json_body(response)["promo"]["new_customers_only"] is True


def test_promo_update_uses_typed_body_and_preserves_bool_coercion():
    async def run():
        session = _FakeSession()
        promo = _promo(is_active=True, bonus_days=9)
        request = _FakeRequest(
            {"is_active": "false", "bonus_days": "9"},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )

        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "update_promo_code",
                AsyncMock(return_value=promo),
            ) as update_promo,
        ):
            response = await promos_module.admin_promo_update_route(request)
        return response, session, promo, update_promo

    response, session, promo, update_promo = asyncio.run(run())

    assert response.status == 200
    update_promo.assert_awaited_once_with(
        session,
        5,
        {"is_active": True, "bonus_days": 9},
    )
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(promo)
    assert _json_body(response)["promo"] == PromoOut.from_orm_promo(promo).model_dump(mode="json")


def test_promo_update_can_disable_existing_multiple_effects():
    async def run():
        session = _FakeSession()
        promo = _promo(is_active=True, bonus_days=7, discount_percent=10)
        request = _FakeRequest(
            {"is_active": False},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )

        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "update_promo_code",
                AsyncMock(return_value=promo),
            ) as update_promo,
        ):
            response = await promos_module.admin_promo_update_route(request)
        return response, session, update_promo

    response, session, update_promo = asyncio.run(run())

    assert response.status == 200
    update_promo.assert_awaited_once_with(session, 5, {"is_active": False})
    session.commit.assert_awaited_once()


def test_promo_update_allows_enabling_existing_multiple_effects():
    async def run():
        session = _FakeSession()
        promo = _promo(is_active=False, bonus_days=7, discount_percent=10)
        request = _FakeRequest(
            {"is_active": True},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )

        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "update_promo_code",
                AsyncMock(return_value=promo),
            ) as update_promo,
        ):
            response = await promos_module.admin_promo_update_route(request)
        return response, session, update_promo

    response, session, update_promo = asyncio.run(run())

    assert response.status == 200
    update_promo.assert_awaited_once_with(session, 5, {"is_active": True})
    session.commit.assert_awaited_once()


def test_promo_update_returns_no_changes_for_empty_typed_body():
    async def run():
        request = _FakeRequest({}, match_info={"promo_id": "5"})

        with patch.object(promos_module, "_require_admin_user_id", return_value=100):
            return await promos_module.admin_promo_update_route(request)

    response = asyncio.run(run())

    assert response.status == 400
    assert _json_body(response)["error"] == "no_changes"


def test_promo_update_rejects_max_activations_below_current_count():
    async def run():
        session = _FakeSession()
        promo = _promo(current_activations=2, max_activations=5)
        request = _FakeRequest(
            {"max_activations": 1},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )

        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "update_promo_code",
                AsyncMock(),
            ) as update_promo,
        ):
            response = await promos_module.admin_promo_update_route(request)
        return response, session, update_promo

    response, session, update_promo = asyncio.run(run())

    assert response.status == 400
    assert _json_body(response)["error"] == "max_activations_below_current"
    update_promo.assert_not_awaited()
    session.commit.assert_not_awaited()


def test_promo_update_can_clear_valid_until():
    async def run():
        session = _FakeSession()
        promo = _promo()
        request = _FakeRequest(
            {"clear_valid_until": True},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )

        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "update_promo_code",
                AsyncMock(return_value=promo),
            ) as update_promo,
        ):
            response = await promos_module.admin_promo_update_route(request)
        return response, session, update_promo

    response, session, update_promo = asyncio.run(run())

    assert response.status == 200
    update_promo.assert_awaited_once_with(session, 5, {"valid_until": None})
    session.commit.assert_awaited_once()


def test_promo_update_accepts_explicit_valid_until():
    expires_at = datetime(2026, 2, 1, 12, 0, tzinfo=UTC)

    async def run():
        session = _FakeSession()
        promo = _promo()
        request = _FakeRequest(
            {"valid_until": expires_at.isoformat()},
            app={"async_session_factory": lambda: session, "settings": _settings()},
            match_info={"promo_id": "5"},
        )

        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "update_promo_code",
                AsyncMock(return_value=promo),
            ) as update_promo,
        ):
            response = await promos_module.admin_promo_update_route(request)
        return response, session, update_promo

    response, session, update_promo = asyncio.run(run())

    assert response.status == 200
    update_promo.assert_awaited_once_with(session, 5, {"valid_until": expires_at})
    session.commit.assert_awaited_once()


def test_promo_activations_route_returns_user_and_payment_context():
    async def run():
        session = _FakeSession()
        promo = _promo()
        user = SimpleNamespace(
            user_id=42,
            telegram_id=4242,
            first_name="Ada",
            last_name="Lovelace",
            username="ada",
            email=None,
        )
        payment = SimpleNamespace(
            payment_id=77,
            amount=80.0,
            currency="RUB",
            status="succeeded",
            provider="yookassa",
            sale_mode="subscription@standard",
            description="Subscription",
            created_at=datetime(2026, 1, 2, tzinfo=UTC),
            checkout_base_amount=100.0,
            checkout_discount_amount=20.0,
            checkout_charged_months=3,
            checkout_charged_gb=None,
        )
        activation = SimpleNamespace(
            activation_id=9,
            promo_code_id=5,
            user_id=42,
            activated_at=datetime(2026, 1, 3, tzinfo=UTC),
            payment_id=77,
            user=user,
            payment=payment,
            effect_summary="-20%",
            bonus_days=0,
            discount_percent=20,
            duration_multiplier=None,
            traffic_multiplier=None,
            applies_to="subscription",
            base_amount=None,
            discount_amount=0.0,
            charged_months=None,
            charged_gb=None,
            granted_days=14,
            granted_gb=None,
        )
        request = _FakeRequest(
            {},
            app={"async_session_factory": lambda: session},
            match_info={"promo_id": "5"},
            query={"page": "0", "page_size": "25", "sort": "provider_asc"},
        )

        with (
            patch.object(promos_module, "_require_admin_user_id", return_value=100),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_code_by_id",
                AsyncMock(return_value=promo),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_activations_by_code_id",
                AsyncMock(return_value=[activation]),
            ) as get_activations,
            patch.object(
                promos_module.promo_code_dal,
                "count_promo_activations_by_code_id",
                AsyncMock(return_value=1),
            ),
            patch.object(
                promos_module.promo_code_dal,
                "get_promo_revenue_summary",
                AsyncMock(
                    return_value=promos_module.promo_code_dal.PromoRevenueSummary(
                        payments_total=3,
                        revenue_payments=2,
                        currencies=[
                            promos_module.promo_code_dal.PromoRevenueCurrency(
                                currency="RUB",
                                amount=160.0,
                                payments=2,
                            )
                        ],
                    )
                ),
            ),
            patch.object(promos_module, "load_user_briefs", AsyncMock(return_value={})),
        ):
            response = await promos_module.admin_promo_activations_route(request)
        return response, session, activation, get_activations

    response, session, activation, get_activations = asyncio.run(run())

    assert response.status == 200
    get_activations.assert_awaited_once_with(session, 5, limit=25, offset=0, sort="provider_asc")
    body = _json_body(response)
    assert body["total"] == 1
    serialized = PromoActivationOut.from_orm_activation(activation).model_dump(mode="json")
    assert serialized["base_amount"] == 100.0
    assert serialized["discount_amount"] == 0.0
    assert serialized["charged_months"] == 3
    assert serialized["granted_days"] == 14
    assert body["activations"] == [serialized]
    assert body["revenue_summary"] == {
        "payments_total": 3,
        "revenue_payments": 2,
        "currencies": [{"currency": "RUB", "amount": 160.0, "payments": 2}],
    }
