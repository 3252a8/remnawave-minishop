from types import SimpleNamespace
from typing import Any, cast

from bot.app.web.webapp.referral_serializers import _serialize_tariff_referral_bonus_details
from config.settings import Settings
from config.tariffs_config import Tariff, TariffsConfig


def tariff(key: str, **changes: object) -> Tariff:
    value: dict[str, object] = {
        "key": key,
        "names": {"en": key.title()},
        "squad_uuids": [key],
        "billing_model": "period",
        "monthly_gb": 100,
        "prices_rub": {"1": 100, "3": 300},
        "enabled_periods": [1, 3],
        "referral_bonus_days_inviter": {"1": 3, "3": 7},
        "referral_bonus_days_referee": {"1": 1, "3": 2},
    }
    value.update(changes)
    return Tariff.model_validate(value)


def summaries(*tariffs: Tariff) -> list[dict[str, Any]]:
    catalog = TariffsConfig.model_validate(
        {"default_tariff": tariffs[0].key, "tariffs": [item.model_dump() for item in tariffs]}
    )
    settings = cast(Settings, SimpleNamespace(tariffs_config=catalog))
    return cast(list[dict[str, Any]], _serialize_tariff_referral_bonus_details(settings, "en"))


def test_identical_conditions_group_and_preserve_all_tariff_names() -> None:
    result = summaries(tariff("standard"), tariff("premium"), tariff("other"))
    assert len(result) == 1
    assert result[0]["tariff_keys"] == ["standard", "premium", "other"]
    assert result[0]["tariff_names"] == ["Standard", "Premium", "Other"]
    assert [item["inviter_days"] for item in result[0]["details"]] == [3, 7]


def test_same_min_max_different_period_rewards_stay_separate() -> None:
    result = summaries(
        tariff("standard"),
        tariff("premium", referral_bonus_days_inviter={"1": 7, "3": 3}),
    )
    assert len(result) == 2


def test_disabled_access_controlled_tariff_is_not_advertised() -> None:
    result = summaries(
        tariff("standard"),
        tariff("other"),
        tariff("premium", enabled=False, access_code="a" * 32),
    )
    assert result[0]["tariff_keys"] == ["standard", "other"]


def test_different_durations_stay_separate() -> None:
    assert (
        len(
            summaries(
                tariff("standard"),
                tariff("premium", period_unit="day"),
            )
        )
        == 2
    )


def test_additional_period_without_rewards_stays_separate() -> None:
    result = summaries(
        tariff("standard"),
        tariff("premium", enabled_periods=[1, 3, 6], prices_rub={"1": 100, "3": 300, "6": 600}),
    )
    assert len(result) == 2


def test_missing_and_explicit_zero_rewards_are_distinct() -> None:
    result = summaries(
        tariff("standard", referral_bonus_days_referee={}),
        tariff("premium", referral_bonus_days_referee={"1": 0, "3": 0}),
    )
    assert len(result) == 2


def test_no_rewards_return_no_summaries() -> None:
    assert (
        summaries(
            tariff("standard", referral_bonus_days_inviter={}, referral_bonus_days_referee={}),
            tariff("premium", referral_bonus_days_inviter={}, referral_bonus_days_referee={}),
        )
        == []
    )


def test_traffic_conditions_distinguish_roles_and_lifespan() -> None:
    from bot.services.referral_traffic import purchase_reward
    from bot.services.reward_service import GIB

    catalog_item = tariff(
        "premium",
        referral_traffic_inviter={"1": {"regular_gb": 1.5, "permanent": True}},
        referral_traffic_referee={"1": {"premium_gb": 2}},
    )
    inviter = purchase_reward(catalog_item, 30, 1, "inviter", 3)
    friend = purchase_reward(catalog_item, 30, 1, "referee", 1)
    assert (
        inviter and inviter.days == 3 and inviter.regular_bytes == 1.5 * GIB and inviter.permanent
    )
    assert friend and friend.days == 1 and friend.premium_bytes == 2 * GIB and not friend.permanent
    assert purchase_reward(catalog_item, 90, 3, "inviter", 7) is None
    groups = summaries(catalog_item, tariff("standard"))
    assert len(groups) == 2
    assert groups[0]["details"][0]["traffic"]["referee"]["premium_gb"] == 2


def test_balance_substitutes_days_and_retains_traffic_for_the_purchased_term() -> None:
    from bot.services.referral_traffic import inviter_balance_reward, purchase_reward

    selected = tariff(
        "premium",
        referral_inviter_balance_minor={"1": 1500},
        referral_traffic_inviter={"1": {"regular_gb": 2, "permanent": True}},
    )
    traffic = purchase_reward(selected, 30, 1, "inviter", 3)
    combined = inviter_balance_reward(selected, 30, 1, traffic)
    assert combined and traffic and combined.amount_minor == 1500 and combined.days == 0
    assert combined.regular_bytes == traffic.regular_bytes and combined.permanent
    assert inviter_balance_reward(selected, 90, 3, None) is None


def test_friend_balance_conditions_work_without_inviter_choice_in_webapp_and_bot() -> None:
    from bot.handlers.user.referral import _build_referral_bonus_details_text
    from bot.services.referral_traffic import balance_choice_available, referee_reward_currency
    from tests.support.settings_stub import settings_stub

    settings = settings_stub(
        USER_BALANCE_ENABLED=True,
        USER_BALANCE_CURRENCY="USD",
        REFERRAL_INVITER_BALANCE_ENABLED=False,
    )
    items = [
        tariff("basic", referral_referee_balance_minor={"1": 125}),
        tariff("plus", referral_referee_balance_minor={"1": 375}),
    ]
    settings.tariffs_config = TariffsConfig.model_validate(
        {"default_tariff": "basic", "tariffs": [item.model_dump() for item in items]}
    )
    assert not balance_choice_available(settings)
    assert referee_reward_currency(settings) == "USD"
    groups = _serialize_tariff_referral_bonus_details(settings, "en")
    assert [group["details"][0]["referee_balance_minor"] for group in groups] == [125, 375]

    from bot.middlewares.i18n import JsonI18n

    i18n = JsonI18n("locales", "en")
    text = _build_referral_bonus_details_text(
        settings, lambda key, **params: i18n.gettext("en", key, **params), "en"
    )
    assert "Friend: " in text and "1.25 USD" in text and "3.75 USD" in text
    settings.USER_BALANCE_ENABLED = False
    assert referee_reward_currency(settings) is None
    groups = _serialize_tariff_referral_bonus_details(settings, "en")
    assert len(groups) == 1
    assert "referee_balance_minor" not in groups[0]["details"][0]
