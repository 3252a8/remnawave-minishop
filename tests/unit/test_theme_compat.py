"""The compatibility check of theme packages (``config/theme_packages/compat.py``)."""

from __future__ import annotations

import asyncio
import json
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from bot.app.web.webapp.assets_looks import look_style_sheet
from config.theme_packages import __main__ as cli
from config.theme_packages import compat_remote
from config.theme_packages.compat import (
    CONTRACT_DIR,
    CONTRACT_FILE,
    CORE_CLASSES_FILE,
    LEGACY_FILE,
    CoreContract,
    check_folder,
    check_texts,
    compare_reports,
    current_core,
)
from config.theme_packages.compat_models import CompatReport
from config.theme_packages.compat_scan import (
    MAX_SELECTORS,
    scan_script,
    scan_sheet,
    selector_items,
)
from config.theme_packages.compat_store import folder_report
from config.theme_packages.migrate_scope import is_page, scope_of

ROOT = Path(__file__).resolve().parents[2]
BUILTINS = ROOT / "backend" / "bot" / "app" / "web" / "themes"


def core_texts(**changes: Any) -> dict[str, str]:
    contract = {
        "theme_api": 2,
        "states": ["active"],
        "parts": [
            {"name": "home.subscription", "synonyms": [], "own_states": []},
            {"name": "tile", "synonyms": [".co-tile"], "own_states": ["reached"]},
        ],
    }
    legacy = {
        "sources": {"builtin:sample": {"classes": ["frozen-a", "old-name", "gone-b"]}},
        "aliases": {"old-name": "new-name"},
        "removed": changes.get("removed", {"gone-b": {"since": "3.9.0", "reason": "blocks"}}),
    }
    index = {
        "prefixes": ["lucide-"],
        "classes": changes.get("classes", ["frozen-a", "new-name", "inner-c", "home-x"]),
        "gone": changes.get("gone", {"home-old": "3.9.0"}),
    }
    return {
        CONTRACT_FILE: json.dumps(contract),
        LEGACY_FILE: json.dumps(legacy),
        CORE_CLASSES_FILE: json.dumps(index),
    }


SAMPLE_CSS = """
/* .commented-out { } */
[data-part="home.subscription"] { color: red; }
.co-tile[data-state="active"] { color: red; }
html.theme-key-sample { color: red; }
.frozen-a .co-tile { color: red; }
.old-name { color: red; }
.inner-c { color: red !important; }
.gone-b, .home-old, .home-zzz { color: red; }
.lbw-thing { color: red; }
.mine-x { color: red; }
[data-part="nope"] { color: red; }
div > p:nth-child(2) { color: red; }
@media (min-width: 1px) { .lucide-house { color: red; } }
@font-face { font-family: x; src: url(".not-a-class.woff2"); }
"""

SAMPLE_JS = """
const SEL = ".home-x";
const pattern = /\\.ignored-in-regex/g;
document.querySelector(".inner-c");
node.closest(".frozen-a");
node.matches(SEL);
node.classList.contains("frozen-a");
const style = document.createElement("style");
sheet.insertRule(".x{}");
document.adoptedStyleSheets = [new CSSStyleSheet()];
parent.append(node);
new MutationObserver(() => {});
el.className = "mine-x";
// document.querySelector(".commented-out");
"""


def sample_report(theme_api: int = 1, **changes: Any) -> CompatReport:
    core = CoreContract.from_texts(core_texts(**changes))
    return check_texts(
        [("style.css", SAMPLE_CSS), ("effects/main.js", SAMPLE_JS)], core, theme_api=theme_api
    )


def verdicts(report: CompatReport) -> dict[str, str]:
    return {item.name: item.verdict for item in report.items}


def test_every_verdict_of_classes_and_parts() -> None:
    report = sample_report()
    found = verdicts(report)
    assert found['[data-part="home.subscription"]'] == "contract"
    assert found[".co-tile"] == "contract"
    assert found['[data-state="active"]'] == "contract"
    assert found[".theme-key-sample"] == "contract"
    assert found[".frozen-a"] == "protected"
    assert found[".old-name"] == "protected"
    assert found[".inner-c"] == "unprotected"
    assert found[".lucide-house"] == "unprotected"
    assert found[".home-x"] == "unprotected"
    assert found[".gone-b"] == "missing"
    assert found[".home-old"] == "missing"
    # The core never had these: no update took them from the theme.
    assert found[".home-zzz"] == found['[data-part="nope"]'] == "absent"
    items = {item.name: item for item in report.items}
    assert items[".old-name"].replacement == "new-name"
    assert (items[".gone-b"].since, items[".gone-b"].reason) == ("3.9.0", "blocks")
    others = {other.name: other.origin for other in report.others}
    assert others == {".lbw-thing": "foreign", ".mine-x": "own"}
    assert ".commented-out" not in found
    assert ".not-a-class" not in found
    assert ".ignored-in-regex" not in found


def test_rules_take_their_weakest_verdict_and_the_level_follows() -> None:
    report = sample_report()
    counts = report.summary.counts
    # .gone-b and .home-old of a selector list: two rules that stopped working.
    assert counts.missing == 2
    assert counts.absent == 2  # .home-zzz of the same list, the part "nope"
    assert counts.contract == 3
    assert counts.protected == 3  # .frozen-a .co-tile, .old-name, closest/contains .frozen-a
    assert counts.unprotected == 4  # .inner-c twice (CSS, JS), .lucide-house, .home-x
    assert counts.other == 3  # .lbw-thing, .mine-x, div > p
    assert report.summary.level == "broken"
    kept = ["frozen-a", "new-name", "inner-c", "home-x", "gone-b", "home-zzz"]
    # Without the removal record the frozen class is protected again.
    assert verdicts(sample_report(removed={}, classes=kept))[".gone-b"] == "protected"


@pytest.mark.parametrize(
    ("css", "theme_api", "level"),
    [
        (".frozen-a { color: red }", 1, "legacy-ok"),
        (".frozen-a, .inner-c { color: red }", 1, "legacy-risk"),
        (".frozen-a, .inner-c { color: red }", 2, "contract2"),
        (".frozen-a, .home-old { color: red }", 2, "broken"),
        (".frozen-a, .home-old { color: red }", 1, "broken"),
        # A rule that never worked leaves the level to the others.
        (".frozen-a, .home-zzz { color: red }", 1, "legacy-ok"),
        (".frozen-a .home-zzz { color: red }", 2, "contract2"),
    ],
)
def test_package_levels(css: str, theme_api: int, level: str) -> None:
    core = CoreContract.from_texts(core_texts())
    assert check_texts([("style.css", css)], core, theme_api=theme_api).summary.level == level


def test_a_package_without_code_relies_only_on_tokens() -> None:
    core = CoreContract.from_texts(core_texts())
    report = check_texts([], core, theme_api=1)
    assert report.summary.level == "contract2"
    assert report.summary.counts.model_dump() == {
        "contract": 0,
        "protected": 0,
        "unprotected": 0,
        "missing": 0,
        "absent": 0,
        "other": 0,
    }


def test_every_warning_is_reported_with_where_it_is() -> None:
    report = sample_report()
    warnings = {warning.kind: warning for warning in report.warnings}
    assert set(warnings) == {
        "style_injection",
        "important",
        "script_core_classes",
        "node_moves",
        "mutation_observer",
        "structure",
    }
    assert warnings["style_injection"].count == 4
    kinds = " ".join(warnings["style_injection"].samples)
    for kind in ("style_element", "insert_rule", "adopted_style_sheets", "css_style_sheet"):
        assert kind in kinds
    assert warnings["important"].samples == ["style.css:8 .inner-c"]
    assert warnings["node_moves"].count == 1
    assert warnings["mutation_observer"].count == 1
    assert warnings["structure"].count == 1
    # Owners act on injected styles, !important and the Core's classes in scripts; the
    # others are for information.
    assert report.summary.warnings == 3
    assert report.queries == 3


def test_the_blocks_of_plugins_are_parts_of_the_contract() -> None:
    core = CoreContract.from_texts(core_texts())
    report = check_texts(
        [
            (
                "style.css",
                """
[data-part="plugin.bonus-wheel.status-banner"] { color: red; }
[data-part^="plugin."] [data-part-base="card"] { color: red; }
[data-part="plugin.bonus-wheel"] { color: red; }
""",
            )
        ],
        core,
        theme_api=2,
    )
    found = verdicts(report)
    assert found['[data-part="plugin.bonus-wheel.status-banner"]'] == "contract"
    assert found['[data-part^="plugin."]'] == "contract"
    # Without a view the name is no block's.
    assert found['[data-part="plugin.bonus-wheel"]'] == "absent"


def test_scripts_are_told_about_the_classes_of_the_core() -> None:
    """Each class once, with its place and the part to take instead; the level stays."""
    script = """
document.querySelector(".old-name");
document.querySelectorAll('[data-part="home.subscription"] .old-name');
document.querySelector(".gone-b");
document.querySelector(".co-tile");
document.querySelector(".lbw-thing");
"""
    core = CoreContract.from_texts(core_texts())
    alias = core.aliases["old-name"]
    for theme_api, css in ((2, ""), (1, ".old-name { color: red; }")):
        report = check_texts(
            [("style.css", css), ("effects/main.js", script)], core, theme_api=theme_api
        )
        [warning] = [item for item in report.warnings if item.kind == "script_core_classes"]
        assert warning.samples == [
            f"effects/main.js:2 .old-name -> {alias}",
            "effects/main.js:4 .gone-b",
        ]
    # A class only the style sheet uses is not a script's.
    report = check_texts([("style.css", ".old-name { color: red; }")], core, theme_api=2)
    assert not report.warnings


def test_style_markup_and_link_elements_from_scripts_are_injections() -> None:
    script = scan_script(
        'host.innerHTML = "<style>.a{}</style>"; document.createElement("link");'
        ' document.createElement("div");',
        "main.js",
    )
    assert sorted(kind for _line, kind in script.injections) == ["link_element", "style_markup"]


def test_sheet_reader_handles_nesting_strings_and_grouping_rules() -> None:
    sheet = scan_sheet(
        ".a { color: red; & .b { color: blue } .c & { color: green } }\n"
        '@supports (display: grid) { .d:has(.e), .f[title="x, .g"] { gap: 1px } }\n'
        "@keyframes spin { from { opacity: 0 } to { opacity: 1 } }\n",
        "style.css",
    )
    assert [selector.text for selector in sheet.selectors] == [
        ".a",
        ".a .b",
        ".c .a",
        ".d:has(.e)",
        '.f[title="x, .g"]',
    ]
    assert selector_items('.f[title="x, .g"]').classes == ("f",)
    assert selector_items(".d:has(.e)").structure == ("has",)


def test_the_selectors_of_a_package_have_one_limit() -> None:
    sheets = [
        (f"{part}.css", "".join(f".x{part}-{index}{{}}" for index in range(MAX_SELECTORS // 2 + 1)))
        for part in "ab"
    ]
    assert not check_texts(sheets[:1], current_core()).partial
    report = check_texts(sheets, current_core())
    assert report.partial and sum(file.selectors for file in report.files) == MAX_SELECTORS


def test_a_regular_expression_is_not_looked_for_without_end() -> None:
    # One line of divisions that open no expression, and templates one in another.
    start = time.monotonic()
    scan_script("a=/[" * 100_000, "main.js")
    scan_script("`${" * 3000, "main.js")
    assert time.monotonic() - start < 15
    assert scan_script('x = /["]/; root.closest(".card")', "main.js").selectors[0].text == ".card"


def test_built_in_themes_are_built_from_settings() -> None:
    # Since theme contract 2 Windows 95 and ASCII are builder.json and the core's
    # looks: their sheets are the looks' source, not CSS of their own, and theme_api 2.
    for key in ("windows95", "ascii"):
        report = check_folder(BUILTINS / key)
        assert report.summary.level == "contract2", key
        assert report.summary.theme_api == 2, key
        assert report.items == []
    assert check_folder(BUILTINS / "dark", theme_api=1).summary.level == "contract2"


@pytest.mark.parametrize("look", ["win95", "ascii"])
def test_look_sheets_select_classes_the_core_has(look: str) -> None:
    served = look_style_sheet(look)
    assert served is not None
    report = check_texts([(f"{look}.css", served[0])], current_core())
    assert report.summary.counts.protected > 400


@pytest.mark.parametrize(
    "folder", ["examples/themes/ocean", "examples/themes/paper", "examples/theme-effects/tilt"]
)
def test_example_themes_are_protected(folder: str) -> None:
    report = check_folder(ROOT / folder)
    assert report.summary.level == "legacy-ok"
    assert report.summary.counts.missing == report.summary.counts.unprotected == 0


def test_an_update_that_removes_a_class_is_worse() -> None:
    before = sample_report()
    after = sample_report(
        removed={
            "gone-b": {"since": "3.9.0", "reason": "blocks"},
            "frozen-a": {"since": "4.0.0", "reason": "home.subscription"},
        }
    )
    change = compare_reports(before, after)
    assert [item.name for item in change.lost] == [".frozen-a"]
    assert change.lost[0].since == "4.0.0"
    assert change.worse
    assert not compare_reports(before, sample_report()).worse
    current = CoreContract.from_texts(core_texts())
    target = CoreContract.from_texts(core_texts(classes=["frozen-a", "new-name", "home-x"]))
    files = [("style.css", SAMPLE_CSS), ("effects/main.js", SAMPLE_JS)]
    gone = check_texts(files, target.after(current))
    assert [item.name for item in compare_reports(before, gone).lost] == [".inner-c"]
    # Alone, the target takes a class of a family it no longer has for a plugin's.
    assert ".inner-c" in {other.name for other in check_texts(files, target).others}


def test_level_change_alone_is_worse() -> None:
    core = CoreContract.from_texts(core_texts())
    index_less = CoreContract.from_texts({**core_texts(), CORE_CLASSES_FILE: ""})
    css = [("style.css", ".inner-c { color: red }")]
    assert index_less.classes is None
    ok = check_texts(css, CoreContract.from_texts(core_texts(classes=["inner-c"])))
    assert ok.summary.level == "legacy-risk"
    assert check_texts(css, index_less).summary.level == "legacy-risk"
    assert check_texts(css, core).summary.level == "legacy-risk"


def test_the_core_contract_files_are_in_the_backend_package() -> None:
    core = current_core()
    assert {path.name for path in CONTRACT_DIR.glob("*.json")} >= {
        CONTRACT_FILE,
        LEGACY_FILE,
        CORE_CLASSES_FILE,
    }
    assert core.theme_api == 2
    assert "home.subscription" in core.parts
    assert "co-tile" in core.contract_classes
    assert core.classes and "app-shell" in core.classes
    assert core.has_class("lucide-anything")
    assert len(core.stamp) == 16


def test_stored_reports_are_reused_until_the_contract_changes(tmp_path: Path) -> None:
    folder = tmp_path / "theme"
    folder.mkdir()
    (folder / "style.css").write_text(".inner-c { color: red }", encoding="utf-8")
    core = CoreContract.from_texts(core_texts())
    digest = "a" * 64
    first = folder_report(tmp_path, folder, digest, core=core, core_version="v1")
    stored = tmp_path / "_compat" / f"{digest}.json"
    assert stored.is_file()
    assert first.summary.core_version == "v1"
    (folder / "style.css").write_text(".home-zzz { color: red }", encoding="utf-8")
    assert folder_report(tmp_path, folder, digest, core=core).summary.level == "legacy-risk"
    changed = CoreContract.from_texts(core_texts(classes=["inner-c"], gone={"home-zzz": "4.0.0"}))
    assert folder_report(tmp_path, folder, digest, core=changed).summary.level == "broken"


class _Response:
    def __init__(self, status: int, text: str = "") -> None:
        self.status = status
        self._text = text

    async def __aenter__(self) -> _Response:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise compat_remote.aiohttp.ClientError(f"HTTP {self.status}")

    async def text(self, encoding: str = "utf-8") -> str:
        return self._text


def fake_forges(monkeypatch: pytest.MonkeyPatch, answer: Callable[[str], _Response]) -> list[str]:
    requested: list[str] = []

    class Session:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> Session:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        def get(self, url: str) -> _Response:
            requested.append(url)
            return answer(url)

    monkeypatch.setattr(compat_remote.aiohttp, "ClientSession", Session)
    return requested


def test_target_contract_is_read_from_github_then_gitlab(monkeypatch: pytest.MonkeyPatch) -> None:
    texts = core_texts()

    def answer(url: str) -> _Response:
        if "raw.githubusercontent.com" in url:
            return _Response(502)
        name = next(name for name in texts if name in url)
        return _Response(200, texts[name])

    requested = fake_forges(monkeypatch, answer)
    result = asyncio.run(compat_remote.fetch_contract_texts("v3.9.0"))
    assert result == texts
    assert requested[0] == (
        "https://raw.githubusercontent.com/3252a8/remnawave-minishop/v3.9.0/"
        "backend/config/theme_packages/contract/theme-contract.json"
    )
    assert "gitlab.com/api/v4/projects/3252a8%2Fremnawave-minishop" in requested[-1]
    assert requested[-1].endswith("/raw?ref=v3.9.0")


def test_revisions_without_the_contract_or_the_class_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    texts = core_texts()
    fake_forges(
        monkeypatch,
        lambda url: (
            _Response(404)
            if CORE_CLASSES_FILE in url
            else _Response(200, next(texts[name] for name in texts if name in url))
        ),
    )
    partial = asyncio.run(compat_remote.fetch_contract_texts("a" * 40))
    assert partial is not None and CORE_CLASSES_FILE not in partial
    fake_forges(monkeypatch, lambda _url: _Response(404))
    assert asyncio.run(compat_remote.fetch_contract("a" * 40)) is None
    fake_forges(monkeypatch, lambda _url: _Response(503))
    with pytest.raises(compat_remote.ContractUnavailable):
        asyncio.run(compat_remote.fetch_contract_texts("dev"))
    with pytest.raises(ValueError):
        asyncio.run(compat_remote.fetch_contract_texts("../secrets"))


def run_cli(monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr("sys.argv", ["theme_packages", *args])
    return int(cli.main())


def test_cli_checks_folders_and_archives(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert run_cli(monkeypatch, "check", str(ROOT / "examples/themes/ocean")) == 0
    assert "ocean: legacy-ok (theme_api 1)" in capsys.readouterr().out
    archive = tmp_path / "old-win.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(
            "old-win/theme.json",
            json.dumps({"key": "old-win", "css_file": "style.css", "tokens": {}}),
        )
        output.writestr("old-win/style.css", ".theme-key-old-win .theme-card-title { color: red }")
    assert run_cli(monkeypatch, "check", str(archive), "--json", "--core", str(CONTRACT_DIR)) == 1
    [report] = json.loads(capsys.readouterr().out)
    assert report["key"] == "old-win"
    assert report["summary"]["level"] == "broken"
    assert report["summary"]["core_version"] == str(CONTRACT_DIR)
    # A theme built from settings is of the second contract.
    assert run_cli(monkeypatch, "check", str(ROOT / "examples/themes/starter")) == 0
    assert ": contract2 (theme_api 2)" in capsys.readouterr().out


def test_cli_reads_the_contract_of_a_revision(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fetch(revision: str) -> CoreContract | None:
        assert revision == "v3.10.0"
        return CoreContract.from_directory(CONTRACT_DIR)

    monkeypatch.setattr(compat_remote, "fetch_contract", fetch)
    assert (
        run_cli(monkeypatch, "check", str(ROOT / "examples/themes/ocean"), "--core", "v3.10.0") == 0
    )
    assert "missing" not in capsys.readouterr().out.split("rules:")[0]

    async def nothing(_revision: str) -> None:
        return None

    async def exists(_revision: str) -> bool:
        return True

    monkeypatch.setattr(compat_remote, "fetch_contract", nothing)
    monkeypatch.setattr(compat_remote, "revision_exists", exists)
    assert run_cli(monkeypatch, "check", str(ROOT / "examples/themes/ocean"), "--core", "old") == 1
    assert "has no theme contract" in capsys.readouterr().err


def test_the_state_attributes_of_the_shell_are_the_contract() -> None:
    texts = core_texts()
    contract = json.loads(texts[CONTRACT_FILE])
    contract["shell_states"] = [
        {"name": "sub", "attribute": "data-sub", "values": [{"name": "trial"}]},
        {"name": "screen", "attribute": "data-screen", "values": [{"name": "home"}]},
    ]
    texts[CONTRACT_FILE] = json.dumps(contract)
    core = CoreContract.from_texts(texts)
    css = """
    [data-sub="trial"] .x { color: red; }
    [data-screen] .y { color: red; }
    [data-sub="paid-forever"] .z { color: red; }
    """
    found = verdicts(check_texts([("style.css", css)], core, theme_api=2))
    assert found['[data-sub="trial"]'] == "contract"
    assert found["[data-screen]"] == "contract"
    assert found['[data-sub="paid-forever"]'] == "absent"


def test_the_real_contract_names_the_shell_states() -> None:
    contract = json.loads(
        (ROOT / "backend/config/theme_packages/contract/theme-contract.json").read_text(
            encoding="utf-8"
        )
    )
    states = {state["attribute"]: state for state in contract["shell_states"]}
    assert set(states) == {"data-sub", "data-traffic", "data-screen"}
    assert [value["name"] for value in states["data-sub"]["values"]] == [
        "active",
        "expiring",
        "inactive",
        "trial",
        "none",
    ]


def real_core() -> CoreContract:
    return CoreContract.from_directory(CONTRACT_DIR)


def test_values_the_contract_does_not_have_do_nothing() -> None:
    css = """
    [data-sub="expired"] [data-part="home.subscription"] { color: red; }
    [data-traffic="empty"] p { color: red; }
    [data-screen="bonuses"] p { color: red; }
    [data-part="nav.item"][data-state="selected"] { color: red; }
    [data-look-surface="crystal"] p { color: red; }
    [data-nav="seg"] .app-shell { color: red; }
    [data-part="dialog"][data-state="closed"] { color: red; }
    .mine[data-state="selected"] { color: red; }
    """
    report = check_texts([("style.css", css)], real_core(), theme_api=2)
    found = {item.name: item for item in report.items}
    assert {name for name, item in found.items() if item.verdict == "absent"} == {
        '[data-sub="expired"]',
        '[data-traffic="empty"]',
        '[data-screen="bonuses"]',
        '[data-state="selected"]',
        '[data-look-surface="crystal"]',
    }
    assert found['[data-screen="bonuses"]'].replacement == '[data-screen="invite"]'
    assert found['[data-traffic="empty"]'].reason == "depleted, low, ok"
    assert found[".app-shell"].verdict == found['[data-nav="seg"]'].verdict == "contract"
    # No update took them away: the owner has nothing to fear, the author's command fails.
    assert report.summary.level == "contract2" and report.summary.counts.absent == 5
    assert cli.has_mistakes(report)


def test_the_documented_attributes_of_blocks_are_checked() -> None:
    css = """
    .home-cell[data-block="traffic"][data-width="3"] { color: red; }
    .screen-grid[data-screen="bonuses"] .screen-cell[data-block="plugin.wheel.card"] { color: red; }
    [data-outline] [data-outline-tint] { color: red; }
    [data-block-picture="figure"] { color: red; }
    [data-status-form="badge"][data-state="reached"] { color: red; }
    .checkout[data-window="split"] [data-block="summary"] { color: red; }
    .btn[data-variant="webapp"] { color: red; }
    .mine[data-block="anything"] { color: red; }
    .effect-fall-layer[data-fall-index="1"] { color: red; }
    """
    report = check_texts([("style.css", css)], real_core(), theme_api=2)
    found = verdicts(report)
    assert not {name for name, verdict in found.items() if verdict in {"absent", "missing"}}
    for name in (".home-cell", ".screen-grid", ".screen-cell", ".effect-fall-layer"):
        assert found[name] == "contract", name
    assert found['[data-screen="bonuses"]'] == found["[data-outline-tint]"] == "contract"
    assert not cli.has_mistakes(report)

    mistyped = """
    .home-cell[data-block="trafic"] { color: red; }
    .screen-cell[data-width="5"] { color: red; }
    [data-block-picture="figur"] { color: red; }
    [data-status-form="bage"] { color: red; }
    [data-outline="on"] { color: red; }
    .screen-grid[data-screen="bonus"] p { color: red; }
    """
    report = check_texts([("style.css", mistyped)], real_core(), theme_api=2)
    absent = {item.name: item.replacement for item in report.items if item.verdict == "absent"}
    assert absent == {
        '[data-block="trafic"]': '[data-block="traffic"]',
        '[data-width="5"]': "",
        '[data-block-picture="figur"]': '[data-block-picture="figure"]',
        '[data-status-form="bage"]': '[data-status-form="badge"]',
        '[data-outline="on"]': "",
        '[data-screen="bonus"]': '[data-screen="bonuses"]',
    }
    assert cli.has_mistakes(report)


def test_an_icon_the_core_has_not_is_named(tmp_path: Path) -> None:
    states = {"available": {"icon": "Smartphon"}, "reached": {"icon": "Lock"}}
    blocks = [{"type": "summary", "params": {"status": {"states": states}}}]
    settings = {"based_on": "dark", "screens": {"cabinet": {"devices": {"blocks": blocks}}}}
    (tmp_path / "builder.json").write_text(json.dumps(settings), encoding="utf-8")
    report = check_folder(tmp_path, real_core())
    [icon] = report.items
    assert (icon.name, icon.verdict) == ("icon Smartphon", "absent")
    assert icon.replacement == "Smartphone"
    assert cli.has_mistakes(report)


def test_a_mistyped_role_is_named_with_the_role() -> None:
    css = """
    .app-shell {
      --radius-cards: 4px;
      --radius-card: 4px;
      --radius-tiles: 8px;
      --glow: red;
      border-radius: var(--radius-tiles);
      color: var(--accent);
    }
    """
    report = check_texts([("style.css", css)], real_core(), theme_api=2)
    [warning] = report.warnings
    # A variable the theme sets and reads itself is its own.
    assert (warning.kind, warning.samples) == ("unknown_role", ["--radius-cards -> --radius-card"])
    assert report.summary.level == "contract2" and report.summary.warnings == 1


def test_an_older_contract_does_not_promise_newer_states_and_settings(tmp_path: Path) -> None:
    texts = {name: (CONTRACT_DIR / name).read_text(encoding="utf-8") for name in core_texts()}
    contract = json.loads(texts[CONTRACT_FILE])
    del contract["shell_states"]
    contract["variables"] = [
        role for role in contract["variables"] if role["name"] != "--radius-tile"
    ]
    for setting in contract["shell_settings"]:
        if setting["name"] == "nav":
            setting["values"] = [{"name": "bar"}]
    texts[CONTRACT_FILE] = json.dumps(contract)
    older = CoreContract.from_texts(texts).after(real_core())
    (tmp_path / "theme.json").write_text('{"key": "mine"}', encoding="utf-8")
    (tmp_path / "builder.json").write_text(
        json.dumps({"screens": {"cabinet": {"nav": {"phone": {"format": "seg"}}}}}),
        encoding="utf-8",
    )
    (tmp_path / "style.css").write_text(
        '[data-sub="trial"] .app-shell { --radius-tile: 1px; }', encoding="utf-8"
    )
    report = check_folder(tmp_path, older)
    missing = {item.name for item in report.items if item.verdict == "missing"}
    assert missing == {'[data-sub="trial"]', '[data-nav="seg"]'}
    assert report.summary.level == "broken" and report.summary.counts.missing == 2
    assert report.warnings[0].samples == ["--radius-tile -> not in this version"]
    # The contract of this version has them all.
    assert check_folder(tmp_path, real_core().after(real_core())).summary.level == "contract2"


def test_cli_tells_an_older_version_from_a_mistyped_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ocean, starter = str(ROOT / "examples/themes/ocean"), str(ROOT / "examples/themes/starter")
    fake_forges(
        monkeypatch,
        lambda url: _Response(200, "#") if "v3.9.0/README" in url else _Response(404),
    )
    assert run_cli(monkeypatch, "check", starter, "--core", "v3.9.0") == 1
    assert "does not install a theme with theme_api 2" in capsys.readouterr().err
    assert run_cli(monkeypatch, "check", ocean, "--core", "v3.9.0") == 1
    assert "theme_api 1 installs there" in capsys.readouterr().err
    for mistyped in ("v3.99", "no such"):
        assert run_cli(monkeypatch, "check", ocean, "--core", mistyped) == 1
        assert "revision_not_found" in capsys.readouterr().err
    fake_forges(monkeypatch, lambda _url: _Response(503))
    assert run_cli(monkeypatch, "check", ocean, "--core", "dev") == 1
    assert "contract_unavailable" in capsys.readouterr().err


def test_cli_moves_a_theme_from_a_zip_and_says_what_is_wrong(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    archive, target = tmp_path / "paper.zip", tmp_path / "мой"
    assert (
        run_cli(monkeypatch, "pack", str(ROOT / "examples/themes/paper"), "--output", str(archive))
        == 0
    )
    move = ("--new-key", "my-paper", "--output", str(target))
    assert run_cli(monkeypatch, "migrate", str(archive), *move) == 0
    moved = json.loads((target / "theme-package.json").read_text(encoding="utf-8"))
    assert json.loads((target / "theme.json").read_text(encoding="utf-8"))["key"] == "my-paper"
    assert moved["author"] == {"name": "Minishop contributors"} and moved["license"] == "MIT"
    assert (target / "LICENSE").is_file() and not (target / "theme.css").exists()
    capsys.readouterr()
    assert run_cli(monkeypatch, "migrate", str(tmp_path / "нет.zip"), *move) == 1
    assert capsys.readouterr().err.startswith("package_not_found: ")
    assert run_cli(monkeypatch, "migrate", str(ROOT / "examples/themes"), *move) == 1
    assert "several themes: ocean, paper" in capsys.readouterr().err


def test_a_wrong_setting_is_named_by_its_place(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / "theme.json").write_text('{"key": "mine"}', encoding="utf-8")
    (tmp_path / "builder.json").write_text('{"style": {"glow": 1}}', encoding="utf-8")
    assert run_cli(monkeypatch, "validate", str(tmp_path)) == 1
    out = capsys.readouterr().out
    assert "builder.json: style.glow: Extra inputs are not permitted" in out
    assert "https://" not in out


def test_the_page_a_selector_is_about_is_read_in_a_line() -> None:
    start = time.monotonic()
    assert not is_page(scope_of(".theme-key-t " + "a " * 200_000 + "b", "t"))
    assert time.monotonic() - start < 15
