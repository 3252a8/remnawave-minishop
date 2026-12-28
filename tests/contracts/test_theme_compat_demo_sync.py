"""Guard that the demo copy of the theme compatibility reports matches Python.

The docs demo shows the levels and reports of its themes from
``frontend/src/lib/webapp/mockApi/themeCompat.generated.json``, written by
``scripts/export_theme_compat_demo.py`` with the server's check. A change of
the check, the contract or the demo themes without regenerating fails here.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_GENERATOR_PATH = _REPO_ROOT / "scripts" / "export_theme_compat_demo.py"

_spec = importlib.util.spec_from_file_location("export_theme_compat_demo", _GENERATOR_PATH)
assert _spec is not None
assert _spec.loader is not None
export_theme_compat_demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(export_theme_compat_demo)


def test_committed_reports_match_the_check() -> None:
    output_path: Path = export_theme_compat_demo.OUTPUT_PATH
    committed = json.loads(output_path.read_text(encoding="utf-8"))
    assert committed == export_theme_compat_demo.build_demo_reports(), (
        "frontend/src/lib/webapp/mockApi/themeCompat.generated.json is stale; run "
        "`python scripts/export_theme_compat_demo.py` and prettier."
    )
    # Built from settings since theme contract 2: no CSS of their own.
    assert committed["windows95"]["summary"]["level"] == "contract2"
    assert committed["windows95"]["summary"]["theme_api"] == 2
    assert committed["retro"]["summary"]["level"] == "broken"
    assert committed["dark"]["summary"]["level"] == "contract2"


def test_the_committed_check_of_a_sheet_matches_the_check() -> None:
    path: Path = export_theme_compat_demo.CSS_CHECK_PATH
    committed = json.loads(path.read_text(encoding="utf-8"))
    assert committed == export_theme_compat_demo.build_css_check()
    assert [issue["kind"] for issue in committed["answer"]["issues"]] == [
        "absent",
        "missing",
        "setting",
        "important",
    ]
