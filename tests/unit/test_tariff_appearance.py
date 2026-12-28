"""A tariff's look in `tariffs.json`: what it keeps, and what the Mini App gets of it."""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from bot.app.web.webapp.serializers_plans import _serialize_plans
from config.settings import Settings
from config.tariff_appearance import TariffAppearance
from config.tariffs_config import Tariff


def _tariff(appearance: object) -> Tariff:
    return Tariff.model_validate(
        {
            "key": "pro",
            "billing_model": "period",
            "monthly_gb": 100,
            "prices_rub": {"1": 150},
            "enabled_periods": [1],
            "appearance": appearance,
        }
    )


def test_a_look_keeps_what_is_set() -> None:
    look = TariffAppearance.model_validate(
        {
            "accent": "#AABBCC",
            "picture": "builtin:wave",
            "figure": "crown",
            "label": {"ru": "Хит"},
            "corner": "A",
        }
    )
    assert look.model_dump(exclude_none=True) == {
        "accent": "#aabbcc",
        "picture": "builtin:wave",
        "figure": "crown",
        "label": {"ru": "Хит"},
        "corner": "A",
    }


def test_names_this_version_does_not_have_fall_back_to_the_automatic_ones() -> None:
    look = TariffAppearance.model_validate({"picture": "builtin:nothing", "figure": "nothing"})
    assert look.picture is None and look.figure is None


@pytest.mark.parametrize(
    "wrong",
    [
        {"accent": "green"},
        {"picture": "https://example.com/a.png"},
        {"corner": "long"},
        {"label": {"ru": "x" * 41}},
        {"glass": True},
    ],
)
def test_a_wrong_look_is_refused(wrong: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TariffAppearance.model_validate(wrong)


def test_an_empty_look_is_no_look() -> None:
    assert _tariff({}).appearance is None
    assert _tariff({"figure": "nothing"}).appearance is None
    assert _tariff(None).appearance is None


class TestPlans(unittest.TestCase):
    def _plans(self, appearance: object) -> list[dict[str, Any]]:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tariffs.json"
            tariff: dict[str, object] = {
                "key": "pro",
                "names": {"en": "Pro"},
                "squad_uuids": ["uuid"],
                "billing_model": "period",
                "monthly_gb": 100,
                "prices_rub": {"1": 150},
                "enabled_periods": [1],
            }
            if appearance is not None:
                tariff["appearance"] = appearance
            path.write_text(
                json.dumps({"default_tariff": "pro", "tariffs": [tariff]}), encoding="utf-8"
            )
            settings = Settings(
                _env_file=None,
                BOT_TOKEN="token",
                POSTGRES_USER="app_user",
                POSTGRES_PASSWORD="app_password",
                TARIFFS_CONFIG_PATH=str(path),
            )
            plans: list[dict[str, Any]] = _serialize_plans(settings, "en")
            return plans

    def test_the_mini_app_gets_the_look_of_each_plan(self) -> None:
        plans = self._plans({"accent": "#112233", "figure": "crown", "label": {"en": "Top"}})
        assert plans
        for plan in plans:
            assert plan["tariff_appearance"] == {
                "accent": "#112233",
                "figure": "crown",
                "label": {"en": "Top"},
            }

    def test_a_tariff_without_a_look_sends_none(self) -> None:
        assert all("tariff_appearance" not in plan for plan in self._plans(None))
