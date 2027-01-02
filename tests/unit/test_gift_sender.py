"""Who gave it: told to the recipient only when the buyer allowed it at the checkout."""

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from pydantic import ValidationError

from bot.app.web.webapp import billing_payments, gifts
from bot.app.web.webapp.payloads import WebAppPaymentCreatePayload
from bot.middlewares.i18n import JsonI18n
from bot.services import gift_delivery, gift_purchase
from bot.services.gift_email import render_gift_email
from bot.services.gift_sender import gift_sender_name, sender_display_name
from bot.services.subscription_order_terms import freeze_subscription_terms
from config.tariffs_config import TariffsConfig
from db.gift_models import SubscriptionGift
from db.models import Payment, User
from tests.support.settings_stub import settings_stub

REPO_ROOT = Path(__file__).resolve().parents[2]
BUYER = 10
LINK = "https://shop.test/?gift=" + "R" * 43


def _settings(**values: Any) -> Any:
    return settings_stub(
        DEFAULT_LANGUAGE="en",
        GIFTS_ENABLED=True,
        SUBSCRIPTION_MINI_APP_URL="https://shop.test",
        smtp_delivery_configured=True,
        MY_DEVICES_SECTION_ENABLED=True,
        tariffs_config=TariffsConfig.model_validate(
            {
                "schema_version": 2,
                "period_unit": "day",
                "default_tariff": "base",
                "tariffs": [
                    {
                        "key": "base",
                        "billing_model": "period",
                        "period_unit": "day",
                        "monthly_gb": 100,
                        "enabled_periods": [7],
                        "prices_rub": {"7": 100},
                        "prices_stars": {"7": 50},
                        "hwid_device_limit": 1,
                        "checkout_addons": {
                            "devices": {
                                "enabled": True,
                                "max_extra_devices": 1,
                                "price_per_device": 30,
                                "stars_price_per_device": 15,
                            }
                        },
                    }
                ],
            }
        ),
        **values,
    )


def _i18n() -> JsonI18n:
    return JsonI18n(str(REPO_ROOT / "locales"), default="en")


def _gift(**values: Any) -> SubscriptionGift:
    return SubscriptionGift(
        **{
            "gift_id": 8,
            "payment_id": 77,
            "purchaser_id": BUYER,
            "token": "R" * 43,
            "status": "ready",
            "delivery_attempts": 0,
            **values,
        }
    )


@pytest.mark.parametrize(
    ("first_name", "username", "expected"),
    (
        ("Anna", "anna_k", "Anna"),
        (None, "anna_k", "anna_k"),
        ("", "@anna_k", "anna_k"),
        # A name is one line of text, without a link of its own.
        ("Anna\r\nBcc:  https://example.com", None, "Anna Bcc: https example com"),
        ("Бонус на casino.com", None, "Бонус на casino com"),
        ("t.me/shop @shop \u202egnp", None, "t me/shop shop gnp"),
        # And nothing else is taken from it.
        ("Альберт Мещеряков", "night_wolf", "Альберт Мещеряков"),
        ("Марат Гареев", "night_wolf", "Марат Гареев"),
        ("J.R. Support", None, "J.R. Support"),
        ("Ж" * 100, None, "Ж" * 64),
        ("  ", None, ""),
        (None, None, ""),
    ),
)
def test_the_name_is_the_first_name_or_the_username(
    first_name: str | None, username: str | None, expected: str
) -> None:
    user = User(user_id=BUYER, first_name=first_name, username=username)
    assert sender_display_name(user) == expected


@pytest.mark.parametrize(
    ("values", "buyer", "expected"),
    (
        ({"show_sender": True}, User(user_id=BUYER, first_name="Anna"), "Anna"),
        ({"show_sender": False}, User(user_id=BUYER, first_name="Anna"), ""),
        ({}, User(user_id=BUYER, first_name="Anna"), ""),
        ({"show_sender": True}, User(user_id=BUYER), ""),
        ({"show_sender": True}, None, ""),
        # The account was deleted: the gift keeps working and is anonymous again.
        ({"show_sender": True, "purchaser_id": None}, User(user_id=BUYER, first_name="Anna"), ""),
    ),
)
def test_the_name_needs_permission_and_an_account(
    values: dict[str, Any], buyer: User | None, expected: str
) -> None:
    with patch("bot.services.gift_sender.user_dal.get_user_by_id", AsyncMock(return_value=buyer)):
        assert asyncio.run(gift_sender_name(AsyncMock(), _gift(**values))) == expected


def test_a_purchase_is_anonymous_unless_asked_and_takes_only_a_boolean() -> None:
    assert WebAppPaymentCreatePayload.model_validate({"gift": True}).gift_show_sender is False
    with pytest.raises(ValidationError):
        WebAppPaymentCreatePayload.model_validate({"gift": True, "gift_show_sender": "yes"})


def test_the_choice_is_off_in_the_database_too() -> None:
    column = SubscriptionGift.__table__.c.show_sender
    assert (column.nullable, column.default.arg, column.server_default.arg) == (
        False,
        False,
        "false",
    )


def _checkout(settings: Any, body: dict[str, Any]) -> dict[str, Any]:
    """What the checkout stores with the payment, whichever way it is paid."""
    buyer = User(user_id=BUYER, language_code="en", is_banned=False)
    session = MagicMock(return_value=AsyncMock())
    create = AsyncMock(return_value=web.json_response({"ok": True}))
    with (
        patch.multiple(
            billing_payments,
            _require_user_id=MagicMock(return_value=BUYER),
            _enforce_webapp_rate_limit=AsyncMock(return_value=None),
            _parse_model_payload=AsyncMock(
                return_value=WebAppPaymentCreatePayload.model_validate(body)
            ),
            get_settings=MagicMock(return_value=settings),
            get_subscription_service=MagicMock(),
            get_session_factory=MagicMock(return_value=session),
            _get_cached_webapp_settings=MagicMock(return_value={}),
            checkout_email_missing=AsyncMock(return_value=False),
            _resolve_checkout_pricing_context=AsyncMock(return_value=(None, None)),
            _create_subscription_payment=create,
        ),
        patch.object(billing_payments.user_dal, "get_user_by_id", AsyncMock(return_value=buyer)),
        patch("bot.services.account_roles.is_admin", AsyncMock(return_value=False)),
    ):
        response = asyncio.run(billing_payments.create_payment_route(SimpleNamespace()))
    assert response.status == 200, response.text
    assert create.await_args is not None
    return dict(create.await_args.kwargs)


@pytest.mark.parametrize(
    "paid_by",
    (
        {"method": "yookassa"},
        {"method": "stars"},
        {"method": "yookassa", "balance_source": "user"},
        {"method": "yookassa", "balance_source": "partner"},
        {"method": "yookassa", "checkout_addons": {"device_count": 1}},
    ),
    ids=("card", "stars", "own balance", "partner balance", "add-ons"),
)
@pytest.mark.parametrize(
    ("choice", "expected"),
    (({}, False), ({"gift_show_sender": False}, False), ({"gift_show_sender": True}, True)),
    ids=("not asked", "off", "on"),
)
def test_the_choice_reaches_the_gift_through_the_payment(
    paid_by: dict[str, Any], choice: dict[str, Any], expected: bool
) -> None:
    settings = _settings()
    body = {"gift": True, "tariff_key": "base", "duration_days": 7, **paid_by, **choice}
    stored = _checkout(settings, body)
    snapshot = json.loads(stored["checkout_bundle_snapshot"])
    assert ("gift_show_sender" in snapshot) is expected
    assert bool(snapshot["items"]) is ("checkout_addons" in paid_by)

    sale_mode = "subscription@base|d7|gift"
    payment = Payment(
        payment_id=77,
        user_id=BUYER,
        status="succeeded",
        sale_mode=sale_mode,
        tariff_key="base",
        amount=100,
        subscription_duration_days=7,
        subscription_terms_snapshot=freeze_subscription_terms(settings, sale_mode),
        checkout_bundle_snapshot=stored["checkout_bundle_snapshot"],
    )
    with (
        patch.object(gift_purchase.gift_dal, "issue", AsyncMock(return_value=_gift())),
        patch.object(gift_purchase.message_log_dal, "create_message_log_no_commit", AsyncMock()),
    ):
        gift = asyncio.run(gift_purchase.issue_paid_gift(AsyncMock(), payment))
    assert gift.show_sender is expected


@pytest.mark.parametrize(
    ("show_sender", "purchaser_id", "named"),
    ((False, BUYER, False), (True, BUYER, True), (True, None, False)),
)
def test_the_letter_names_the_buyer_only_with_permission(
    show_sender: bool, purchaser_id: int | None, named: bool
) -> None:
    gift = _gift(
        show_sender=show_sender,
        purchaser_id=purchaser_id,
        recipient_email="friend@example.com",
        delivery_status="pending",
    )
    payment = Payment(payment_id=77, user_id=BUYER, status="succeeded")
    buyer = User(user_id=BUYER, first_name="Anna & <b>Co", username="anna_k", language_code="en")
    send = AsyncMock()
    with (
        patch.object(
            gift_delivery.payment_dal,
            "get_payment_by_db_id_for_update",
            AsyncMock(return_value=payment),
        ),
        patch.object(gift_delivery.gift_dal, "by_payment", AsyncMock(return_value=gift)),
        patch.object(gift_delivery.user_dal, "get_user_by_id", AsyncMock(return_value=buyer)),
        patch.object(gift_delivery.message_log_dal, "create_message_log_no_commit", AsyncMock()),
        patch.object(gift_delivery.EmailAuthService, "send_rendered_email", send),
    ):
        sent = asyncio.run(
            gift_delivery.deliver_gift_email(
                AsyncMock(), payment_id=77, settings=_settings(), i18n=_i18n()
            )
        )
    assert sent
    assert send.await_args is not None
    letter = send.await_args.kwargs["content"]
    if named:
        assert letter.subject == "A gift from Anna & <b>Co"
        assert "A gift from Anna &amp; &lt;b&gt;Co" in letter.html
        assert "<b>Co" not in letter.html
        assert "Someone" not in letter.html + letter.text
    else:
        assert letter.subject == _i18n().gettext("en", "wa_gift_received_title")
        assert "Anna" not in letter.subject + letter.html + letter.text
    assert "anna_k" not in letter.subject + letter.html + letter.text


def test_a_letter_without_a_name_is_what_it_was() -> None:
    i18n = _i18n()
    for language in ("ru", "en"):
        letter = render_gift_email(_settings(), i18n, language=language, link=LINK)
        assert letter.subject == i18n.gettext(language, "wa_gift_received_title")
        assert i18n.gettext(language, "email_gift_intro") in letter.text


@pytest.mark.parametrize(
    ("user", "expected"),
    (
        (User(user_id=BUYER, first_name="Anna", is_banned=False), "Anna"),
        (User(user_id=BUYER, is_banned=False), None),
    ),
)
def test_the_checkout_learns_the_name_it_may_show(user: User, expected: str | None) -> None:
    with (
        patch.multiple(
            gifts,
            _require_user_id=MagicMock(return_value=BUYER),
            get_settings=MagicMock(return_value=_settings()),
            get_session_factory=MagicMock(return_value=MagicMock(return_value=AsyncMock())),
            _serialize_plans=MagicMock(return_value=[]),
        ),
        patch.object(gifts.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
    ):
        response = asyncio.run(gifts.gift_options_route(SimpleNamespace()))
    assert response.text is not None
    assert json.loads(response.text)["sender_name"] == expected


def test_the_buyers_own_list_does_not_carry_the_name() -> None:
    gift = _gift(show_sender=True, created_at=datetime(2026, 9, 1, tzinfo=UTC))
    payment = Payment(payment_id=77, user_id=BUYER, status="succeeded", tariff_key="base")
    view = gifts.GiftView.from_orm_gift(
        gift, payment, viewer_id=BUYER, base_url="https://shop.test"
    )
    assert view.sender_name is None
