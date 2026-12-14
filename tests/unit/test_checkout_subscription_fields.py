from types import SimpleNamespace
from typing import cast

from bot.app.web.webapp.serializers_subscription import checkout_subscription_fields
from config.settings import Settings


def _settings(strategy: str = "start_from_payment") -> Settings:
    tariffs = SimpleNamespace(
        get=lambda key: SimpleNamespace(key="plus") if key in {"plus", "standard"} else None
    )
    return cast(Settings, SimpleNamespace(tariffs_config=tariffs, TRIAL_DAYS_STRATEGY=strategy))


def _sub(**values: object) -> SimpleNamespace:
    return SimpleNamespace(**{"tariff_key": "standard", "duration_days": None, **values})


def test_the_last_paid_period_names_the_current_tariff_key() -> None:
    assert checkout_subscription_fields(_settings(), _sub(duration_days=90)) == {
        "last_paid_tariff_key": "plus",
        "last_paid_duration_days": 90,
        "trial_days_strategy": None,
    }
    # Subscriptions bought before fixed days store months.
    legacy = checkout_subscription_fields(_settings(), _sub(duration_months=12))
    assert legacy["last_paid_duration_days"] == 365


def test_without_a_paid_period_there_is_nothing_to_preselect() -> None:
    nothing = {"last_paid_tariff_key": None, "last_paid_duration_days": None}
    for sub in (None, _sub(duration_months=0), _sub(duration_days=-1)):
        fields = checkout_subscription_fields(_settings(), sub)
        assert fields == {**nothing, "trial_days_strategy": None}


def test_a_trial_tells_whether_its_days_are_kept() -> None:
    trial = checkout_subscription_fields(_settings(), _sub(duration_days=3), is_trial=True)
    assert trial == {
        "last_paid_tariff_key": None,
        "last_paid_duration_days": None,
        "trial_days_strategy": "start_from_payment",
    }
