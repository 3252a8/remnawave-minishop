"""«Check» of «Own CSS» in the editor: what to mend, by its line."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

from config.theme_packages.compat import check_texts, current_core
from config.theme_packages.css_check import CssCheckOut, _is_shell, check_css
from tests.unit.test_theme_builder_api import ADMIN, client_context

SETTINGS = frozenset({"--accent", "--bg"})
SHEET = """/* .ticket-gone { } */
.app-shell {
  --accent: #ff0000;
  --own-line: 2px;
  --radius-crad: 4px;
}
[data-part="home.subscription"] {
  border-width: 2px !important;
}
[data-part="home.subscripton"],
.never-was-here .addon-expanded {
  color: red;
}
@media (min-width: 900px) {
  .app-shell { --bg: #000000 !important; }
}
"""


def _check(text: str, folder: Path) -> CssCheckOut:
    return check_css(text, current_core(), folder, settings=SETTINGS)


def test_every_message_stands_at_its_line(tmp_path: Path) -> None:
    result = _check(SHEET, tmp_path)
    found = {(issue.line, issue.kind, issue.name) for issue in result.issues}
    assert (3, "setting", "--accent") in found
    # What beats the shell's own style is written on purpose.
    assert not any(name == "--bg" for _line, _kind, name in found)
    assert (5, "unknown_role", "--radius-crad") in found
    assert (8, "important", '[data-part="home.subscription"]') in found
    part = next(issue for issue in result.issues if "subscripton" in issue.name)
    assert (part.line, part.kind, part.error) == (10, "absent", True)
    assert "home.subscription" in part.replacement
    assert any(kind == "missing" and name == ".addon-expanded" for _line, kind, name in found)
    # A class of a comment is no rule; what stops the theme goes first.
    assert not any("ticket-gone" in name for _line, _kind, name in found)
    errors = [issue.error for issue in result.issues]
    assert errors == sorted(errors, reverse=True)


def test_nothing_to_mend_in_a_sheet_of_the_contract(tmp_path: Path) -> None:
    (tmp_path / "sky.webp").write_bytes(b"x")
    text = '[data-part="nav.item"][data-state="current"] {\n  background: url("sky.webp");\n}\n'
    assert _check(text, tmp_path) == CssCheckOut(rules=1)
    assert _check("", tmp_path) == CssCheckOut()


@pytest.mark.parametrize(
    ("text", "line", "code"),
    [
        ("a {}\nb {\n  background: url(https://example.com/x.png);\n}", 3, "external_css_url"),
        ("a {\n  background: url(none.png);\n}", 2, "missing_css_asset"),
        ('@import "x.css";', 1, "css_import_not_allowed"),
        ("a {\n  color red;\n}", 2, "invalid_css"),
        ("a {}\n}\nb {}", 2, "invalid_css"),
    ],
)
def test_what_saving_refuses_is_named_with_its_line(
    tmp_path: Path, text: str, line: int, code: str
) -> None:
    first = _check(text, tmp_path).issues[0]
    assert (first.line, first.kind, first.name) == (line, "refused", code)


def test_a_rule_left_open_is_told_where_it_opens(tmp_path: Path) -> None:
    issues = _check('.app-shell {\n  color: red;\n\nh1 { content: "}"; }\n', tmp_path).issues
    assert [(issue.line, issue.kind) for issue in issues if issue.error] == [(1, "unclosed")]


def test_the_editor_checks_a_text_that_is_not_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as (client, _refreshes):
            path = "/api/admin/themes/builder/dark/css-check"
            body = {"css": ".app-shell { --accent: red }"}
            assert (await client.post(path, json=body)).status == 401
            response = await client.post(path, json=body, headers=ADMIN)
            answer = await response.json()
            assert response.status == 200, answer
            assert [(i["kind"], i["name"]) for i in answer["issues"]] == [("setting", "--accent")]
            # Windows 95 has no accent of its own and takes none of the shop's: a sheet may set it.
            response = await client.post(
                path.replace("dark", "windows95"), json=body, headers=ADMIN
            )
            assert (await response.json())["issues"] == []
            response = await client.post(path.replace("dark", "none"), json=body, headers=ADMIN)
            assert response.status == 404

    asyncio.run(scenario())


# Far over what any of these takes, far under what reading them in vain took.
SECONDS = 15


@pytest.mark.parametrize(
    ("text", "partial"),
    [
        # A selector that is almost the shell's: every repeat doubled the reading.
        (".theme-abody" * 5000 + "> { --accent: red }", False),
        # Nested lists multiply: 100 bytes are a million selectors.
        ("a,b{" * 20 + "}" * 20, True),
        # `&` twice in a nested rule doubles its length with every level.
        ("&&{" * 40 + "}" * 40, True),
        # Every `!important` was looked for from the beginning of the rule.
        ("a{" + "b:c!important;" * 20000 + "}", False),
        ("a{" * 1200 + "}" * 1200, True),
        ("a{" * 60 + "b:c!important;" * 20000 + "}" * 60, False),
        # After a string without an end every quote read the rest of the sheet again.
        ('a::before { content: "' + '\\"' * 100_000, False),
    ],
)
def test_a_short_sheet_cannot_stop_the_server(tmp_path: Path, text: str, partial: bool) -> None:
    start = time.monotonic()
    result = _check(text, tmp_path)
    report = check_texts([("style.css", text)], current_core())
    assert time.monotonic() - start < SECONDS
    # What was not read is said, in the check and in the report of a package.
    assert (result.partial, report.partial) == (partial, partial)


def test_the_shell_is_known_part_by_part() -> None:
    shells = ("html body", ".theme-key-x.app-shell", ':root[data-look-nav="bar"]', "body .theme-a")
    others = (".theme-a .card", ".theme-abody>", '[data-part="nav"]', ".app-shell-x", "")
    assert [_is_shell(item) for item in (*shells, *others)] == [True] * 4 + [False] * 5


@pytest.mark.parametrize(
    ("text", "line"),
    [
        ('a::before { content: "\\\\"; }\nb { color: red }', 0),
        ('a::before { content: "\\\\\\""; }\nb { color: red }', 0),
        ("a::before { content: '\\\\'; }\nb { color: red", 2),
        ('a::before { content: "}"; }\nb { color: red', 2),
    ],
)
def test_a_backslash_in_a_string_leaves_no_brace_open(tmp_path: Path, text: str, line: int) -> None:
    result = _check(text, tmp_path)
    assert [issue.line for issue in result.issues if issue.kind == "unclosed"] == [line][: line > 0]
    assert not result.partial
