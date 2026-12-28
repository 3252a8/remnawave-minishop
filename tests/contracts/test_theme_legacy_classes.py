"""Guard the internal classes that known themes style.

``backend/config/theme_packages/contract/theme-legacy-classes.json`` (written by
``scripts/export_theme_legacy_classes.py``) freezes the classes that built-in,
example and known external themes select and that the core renders. A frozen
class may leave the core sources only with a synonym (``aliases``) or a removal
record (``removed``); otherwise the themes that use it break silently.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_GENERATOR_PATH = _REPO_ROOT / "scripts" / "export_theme_legacy_classes.py"

_spec = importlib.util.spec_from_file_location("export_theme_legacy_classes", _GENERATOR_PATH)
assert _spec is not None
assert _spec.loader is not None
freeze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(freeze)

_REGENERATE = "run `python scripts/export_theme_legacy_classes.py`"


@pytest.fixture(scope="module")
def stored() -> dict[str, Any]:
    data: dict[str, Any] = freeze.load()
    return data


@pytest.fixture(scope="module")
def index() -> Any:
    return freeze.core_index()


def test_frozen_classes_stay_in_the_core(stored: dict[str, Any], index: Any) -> None:
    aliases: dict[str, str] = dict(stored["aliases"])
    removed: dict[str, Any] = dict(stored["removed"])
    gone = sorted(
        name
        for name in freeze.frozen_classes(stored)
        if name not in aliases and name not in removed and not index.has(name)
    )
    assert gone == [], (
        "Classes that themes style disappeared from the core. Keep them, add a synonym to "
        "`aliases` (old -> new class) or record the removal in `removed` of "
        f"backend/config/theme_packages/contract/theme-legacy-classes.json: {gone}"
    )
    stale_aliases = sorted(old for old, new in aliases.items() if not index.has(new))
    assert stale_aliases == [], f"Synonyms point to classes the core no longer has: {stale_aliases}"


def test_records_are_well_formed(stored: dict[str, Any]) -> None:
    aliases: dict[str, Any] = dict(stored["aliases"])
    removed: dict[str, Any] = dict(stored["removed"])
    assert not set(aliases) & set(removed), "A class is either renamed or removed, not both"
    for old, new in aliases.items():
        assert isinstance(new, str) and new and new != old, old
    for name, record in removed.items():
        assert isinstance(record, dict), name
        assert record.get("since") and record.get("reason"), f"{name}: needs since and reason"


def test_a_removed_class_names_one_the_core_has(stored: dict[str, Any], index: Any) -> None:
    named = {name: record.get("replacement", "") for name, record in stored["removed"].items()}
    assert not [name for name in named if index.has(name)], "A class is back: drop its record"
    assert not {name: new for name, new in named.items() if new and not index.has(new)}


def test_the_files_are_as_the_script_writes_them(stored: dict[str, Any]) -> None:
    # Current for a release, not for every commit: `npm run release:theme-classes`.
    def text(path: Path) -> str:
        return path.read_text(encoding="utf-8").replace("\r\n", "\n")

    assert text(freeze.OUTPUT_PATH) == freeze.serialize(stored)
    data = json.loads(text(freeze.CORE_CLASSES_PATH))
    assert text(freeze.CORE_CLASSES_PATH) == freeze.serialize_core(data)
    assert re.fullmatch(r"v\d+\.\d+\.\d+(\+dev)?", data["version"])


def test_the_index_is_of_the_newest_release_of_the_changelog() -> None:
    text = (
        "# Changes\n\n## В разработке · dev\n\n- v9.9.9\n\n## v3.10.0 — 2026-12-30\n\n## v3.9.0\n"
    )
    assert freeze.last_release(text) == "v3.10.0"
    index = freeze.CoreIndex(['<p class="kept"></p>'])
    assert freeze.core_classes(index, "v3.10.0")["version"] == "v3.10.0"


def test_the_index_does_not_read_the_frontends_build(monkeypatch: Any, tmp_path: Path) -> None:
    # The build lies next to the server's templates on some checkouts and not on others:
    # the index would keep a class only an old bundle has, and differ from CI's.
    for name in ("subscription_webapp.css", "subscription_webapp_admin.b8142a0e.css"):
        (tmp_path / name).write_text(".only-in-a-bundle {}", encoding="utf-8")
    (tmp_path / "subscription_webapp.html").write_text('<p class="own-page">', encoding="utf-8")
    monkeypatch.setattr(freeze, "CORE_ROOTS", (freeze.CORE_ROOTS[0], tmp_path))
    names = [file.name for file in freeze.core_files() if file.is_relative_to(tmp_path)]
    assert names == ["subscription_webapp.html"]


def test_core_class_index_covers_markup_and_frozen_classes(index: Any) -> None:
    data = json.loads(freeze.CORE_CLASSES_PATH.read_text(encoding="utf-8"))
    classes = set(data["classes"])
    assert {"app-shell", "bottom-nav", "lucide"} <= classes
    assert "lucide-" in data["prefixes"] and "theme-key-" in data["prefixes"]
    marked = freeze.markup_classes(
        '<div class="a-b {dynamic} c" class:d-e={x}></div>'
        " <p class={cn(\"f-g\", on && `h-${size}`)}></p> el.classList.add('i-j')"
    )
    assert {"a-b", "c", "d-e", "f-g", "i-j"} <= marked
    assert "dynamic" not in marked


def test_known_themes_are_frozen(stored: dict[str, Any]) -> None:
    sources = dict(stored["sources"])
    for name in ("builtin:windows95", "builtin:ascii", "example:ocean", "example:paper"):
        assert sources.get(name, {}).get("classes"), f"{name} is not frozen; {_REGENERATE}"


def test_stylesheet_classes_skip_strings_urls_and_comments() -> None:
    css = """
    /* .commented { } */
    .card > .btn-primary:hover, html.theme-key-x .app-shell { width: 1.5em; }
    .a[href$=".pdf"] { background: url(img/icon.png); content: ".quoted"; }
    """
    assert freeze.css_classes(css) == {"card", "btn-primary", "theme-key-x", "app-shell", "a"}


def test_script_classes_come_from_selector_strings() -> None:
    js = """
    document.querySelector(".home-layout > .card");
    el.closest('div.bottom-nav');
    import("./effects/main.js");
    const label = "Done. Next step";
    el.matches(`.phone-screen .screen-heading`);
    """
    assert freeze.script_classes(js) == {
        "home-layout",
        "card",
        "bottom-nav",
        "phone-screen",
        "screen-heading",
    }


def test_core_index_knows_words_and_built_prefixes() -> None:
    index = freeze.CoreIndex(
        [
            '<div class="status-tone-{status.status}"></div>',
            "const theme = `theme-key-${key}`;",
            "<!-- class=\"forgotten\" --> <p class='kept'></p>",
        ]
    )
    assert index.has("status-tone-operational")
    assert index.has("theme-key-ascii")
    assert index.has("kept")
    assert not index.has("forgotten")


def test_the_core_index_does_not_depend_on_a_build() -> None:
    """The hashes of scoped styles change with every build: no index or freeze has them."""

    source = ['<div class="card"></div>']
    built = ['<div class="card svelte-1abc2de"></div>', '<p class="svelte-x9y8z7w card"></p>']
    styles = [".card.svelte-1abc2de { color: red } .card {}"]
    alone = freeze.core_classes(freeze.CoreIndex(source))
    rebuilt = freeze.core_classes(freeze.CoreIndex([*source, *built], styles))
    assert alone["classes"] == rebuilt["classes"]
    assert not freeze.CoreIndex([*source, *built], styles).has("svelte-1abc2de")
    current = json.loads(freeze.CORE_CLASSES_PATH.read_text(encoding="utf-8"))
    assert not [name for name in current["classes"] if freeze.is_scoped_hash(name)]


def test_freeze_keeps_external_sources(tmp_path: Path) -> None:
    style = tmp_path / "style.css"
    style.write_text(".kept, .gone, .renamed {}", encoding="utf-8")
    current: dict[str, Any] = {
        "sources": {"external:old": {"from": ["x.zip"], "classes": ["x"], "missing_at_freeze": []}},
        "aliases": {"renamed": "kept"},
        "removed": {},
    }
    index = freeze.CoreIndex(["kept"])
    data = freeze.build(current, {"theme": [style]}, index=index)
    assert data["sources"]["external:old"] == current["sources"]["external:old"]
    assert data["sources"]["external:theme"]["classes"] == ["kept", "renamed"]
    assert data["sources"]["external:theme"]["missing_at_freeze"] == ["gone"]
    assert json.loads(freeze.serialize(data)) == data
