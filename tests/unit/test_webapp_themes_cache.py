"""The storefront reuses the resolved theme catalog while the theme directory is unchanged."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from config import webapp_themes_cache
from config.webapp_themes_cache import cached_webapp_themes_catalog


def _write_theme(themes_dir: Path, name: str) -> Path:
    (themes_dir / "neon").mkdir(parents=True, exist_ok=True)
    path = themes_dir / "neon" / "theme.json"
    path.write_text(
        json.dumps(
            {
                "names": {"en": name},
                "enabled": True,
                "default": True,
                "tokens": {"color_scheme": "dark"},
            }
        ),
        encoding="utf-8",
    )
    return path


def _catalog(themes_dir: Path):
    return cached_webapp_themes_catalog(
        theme_dir=themes_dir, primary_accent="#00fe7a", env_default_theme=None
    )


@pytest.fixture
def resolutions(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    calls: list[Path] = []
    resolve = webapp_themes_cache.resolved_webapp_themes_catalog

    def counting(**kwargs):
        calls.append(Path(kwargs["theme_dir"]))
        return resolve(**kwargs)

    monkeypatch.setattr(webapp_themes_cache, "resolved_webapp_themes_catalog", counting)
    return calls


def test_an_unchanged_directory_is_resolved_once(
    tmp_path: Path, resolutions: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(webapp_themes_cache, "_SETTLE_NS", -(10**18))
    _write_theme(tmp_path, "Neon")
    _catalog(tmp_path)  # seeds the default descriptors
    first = _catalog(tmp_path)
    second = _catalog(tmp_path)

    assert first.theme_by_key("neon").names["en"] == "Neon"
    assert second == first
    assert len(resolutions) == 2


def test_a_changed_descriptor_is_resolved_again(
    tmp_path: Path, resolutions: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(webapp_themes_cache, "_SETTLE_NS", -(10**18))
    _write_theme(tmp_path, "Neon")
    _catalog(tmp_path)
    _catalog(tmp_path)
    calls = len(resolutions)

    _write_theme(tmp_path, "Nova")

    assert _catalog(tmp_path).theme_by_key("neon").names["en"] == "Nova"
    assert len(resolutions) == calls + 1


def test_a_directory_written_just_now_is_not_cached(
    tmp_path: Path, resolutions: list[Path]
) -> None:
    _write_theme(tmp_path, "Neon")
    _catalog(tmp_path)
    _catalog(tmp_path)
    _catalog(tmp_path)

    assert len(resolutions) == 3


def test_each_caller_gets_its_own_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(webapp_themes_cache, "_SETTLE_NS", -(10**18))
    _write_theme(tmp_path, "Neon")
    _catalog(tmp_path)
    _catalog(tmp_path).theme_by_key("neon").names["en"] = "Changed by a caller"

    assert _catalog(tmp_path).theme_by_key("neon").names["en"] == "Neon"


def test_theme_under_linked_directory_remains_current(
    tmp_path: Path, resolutions: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(webapp_themes_cache, "_SETTLE_NS", -(10**18))
    target = tmp_path / "external"
    root = tmp_path / "themes"
    descriptor = _write_theme(target, "Neon")
    root.mkdir()
    try:
        (root / "neon").symlink_to(descriptor.parent, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Cannot create a directory link: {exc}")

    assert _catalog(root).theme_by_key("neon").names["en"] == "Neon"
    assert _catalog(root).theme_by_key("neon").names["en"] == "Neon"
    _write_theme(target, "Nova")
    assert _catalog(root).theme_by_key("neon").names["en"] == "Nova"
    assert len(resolutions) == 3


def test_a_draft_of_the_editor_leaves_the_catalog_as_it_is(
    tmp_path: Path, resolutions: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(webapp_themes_cache, "_SETTLE_NS", -(10**18))
    _write_theme(tmp_path, "Neon")
    _catalog(tmp_path)
    _catalog(tmp_path)
    before = len(resolutions)
    for name in ("_drafts", "_imports", "_compat"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "neon.json").write_text("{}", encoding="utf-8")
        _catalog(tmp_path)
    assert len(resolutions) == before
