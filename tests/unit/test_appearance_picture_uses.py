"""Where an uploaded picture stands in themes and tariffs (the media library's warnings)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from bot.services.appearance_picture_uses import payment_uses, tariff_uses, theme_uses
from config.tariffs_config import TariffsConfig
from config.theme_packages.builder_revisions import BuilderDraft, save_draft
from config.theme_packages.models import PackageError
from tests.unit.test_theme_builder_revisions import _create, _publish

PICTURE = "/api/checkout-layouts/assets/{}.webp"


def _builder(picture: str) -> dict:
    return {
        "based_on": "dark",
        "name": "Ночь",
        "style": {"background": {"kind": "media", "media": {"dark": picture}}},
    }


def test_a_theme_names_a_picture_in_its_revision_its_draft_and_its_history(
    tmp_path: Path,
) -> None:
    old, new, drafted = PICTURE.format("a" * 64), PICTURE.format("b" * 64), "c" * 64
    key = _create(tmp_path, based_on="dark")
    _publish(tmp_path, key, _builder(old))
    _publish(tmp_path, key, _builder(new))
    draft = BuilderDraft.model_validate({"builder": _builder(PICTURE.format(drafted))})
    save_draft(tmp_path, key, draft)

    found = theme_uses(tmp_path)

    assert [(use.key, use.place) for use in found["b" * 64]] == [(key, "current")]
    assert [(use.key, use.place) for use in found["a" * 64]] == [(key, "revision")]
    assert [(use.key, use.place) for use in found[drafted]] == [(key, "draft")]
    assert found["b" * 64][0].names == {"ru": "Ночь", "en": "Ночь"}


def test_no_themes_folder_names_nothing(tmp_path: Path) -> None:
    assert theme_uses(tmp_path / "absent") == {}


def test_an_unreadable_registry_names_nothing_but_a_deletion_is_told(tmp_path: Path) -> None:
    (tmp_path / "_registry").mkdir()
    (tmp_path / "_registry" / "current.json").write_text("{not json", encoding="utf-8")
    assert theme_uses(tmp_path) == {}
    with pytest.raises(PackageError):
        theme_uses(tmp_path, strict=True)


def test_a_tariff_names_its_uploaded_picture_not_a_builtin_one() -> None:
    url = PICTURE.format("d" * 64)
    sold = {"monthly_gb": 100, "prices_rub": {"1": 150}, "enabled_periods": [1]}
    tariffs = TariffsConfig.model_validate(
        {
            "default_tariff": "pro",
            "tariffs": [
                {
                    "key": "pro",
                    "billing_model": "period",
                    **sold,
                    "names": {"ru": "Про"},
                    "appearance": {"picture": url},
                },
                {
                    "key": "lite",
                    "billing_model": "period",
                    **sold,
                    "appearance": {"picture": "builtin:wave"},
                },
            ],
        }
    )
    found = tariff_uses(tariffs)
    assert list(found) == ["d" * 64]
    assert [(use.key, use.names) for use in found["d" * 64]] == [("pro", {"ru": "Про"})]


def test_a_hero_takes_a_built_in_picture_or_figure_but_not_a_screen_object() -> None:
    from pydantic import ValidationError

    from config.theme_packages.builder_hero import BuilderHero

    hero = BuilderHero.model_validate(
        {"view": "own", "picture": "builtin:wave", "frames": {"active": "builtin:crystal"}}
    )
    assert hero.picture == "builtin:wave" and hero.frames.active == "builtin:crystal"
    for wrong in ("builtin:ring", "builtin:nothing", "https://example.com/a.png"):
        try:
            BuilderHero.model_validate({"view": "own", "picture": wrong})
        except ValidationError:
            continue
        raise AssertionError(wrong)


def test_a_draft_of_a_built_in_theme_is_named_as_it_will_be_saved(tmp_path: Path) -> None:
    url = PICTURE.format("e" * 64)
    drafts = tmp_path / "_drafts"
    drafts.mkdir()
    (drafts / "dark.json").write_text(
        json.dumps({"builder": {"name": "Моя версия", "style": {"x": url}}}), encoding="utf-8"
    )
    (use,) = theme_uses(tmp_path)["e" * 64]
    assert (use.key, use.place, use.names) == (
        "dark",
        "draft",
        {"ru": "Моя версия", "en": "Моя версия"},
    )


def test_a_payment_button_names_the_picture_it_shows() -> None:
    settings = SimpleNamespace(
        DEFAULT_LANGUAGE="ru",
        PAYMENT_STARS_WEBAPP_ICON=PICTURE.format("e" * 64),
        PAYMENT_STARS_WEBAPP_LABEL_RU="Звёзды",
        PAYMENT_STRIPE_WEBAPP_ICON=PICTURE.format("e" * 64),
        PAYMENT_CRYPTOPAY_WEBAPP_ICON="Bitcoin",
        PAYMENT_HELEKET_WEBAPP_ICON=f"/webapp-uploaded-logo/payments/icon-{'f' * 32}.png",
    )
    found = payment_uses(settings)
    assert set(found) == {"e" * 64}
    assert {use.key for use in found["e" * 64]} == {"stars", "stripe"}
    assert next(use for use in found["e" * 64] if use.key == "stars").names["ru"] == "Звёзды"
