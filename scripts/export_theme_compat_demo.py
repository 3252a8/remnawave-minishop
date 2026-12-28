"""Export compatibility reports of the demo themes for the frontend demo.

The docs demo runs without a backend. Its theme library shows the level of the
built-in and example themes and opens their reports from
``frontend/src/lib/webapp/mockApi/themeCompat.generated.json``, written here by
the same check the server runs (``config/theme_packages/compat.py``). Lists are
shortened for the demo bundle; the levels and counts are exact.

Usage::

    python scripts/export_theme_compat_demo.py
    cd frontend && npx prettier --write src/lib/webapp/mockApi/themeC*.generated.json
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for _path in (str(BACKEND), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from config.theme_packages.compat import check_folder, current_core  # noqa: E402
from config.theme_packages.compat_models import CompatReport  # noqa: E402
from config.theme_packages.css_check import check_css  # noqa: E402

OUTPUT_PATH = (
    ROOT / "frontend" / "src" / "lib" / "webapp" / "mockApi" / "themeCompat.generated.json"
)
BUILTINS = ROOT / "backend" / "bot" / "app" / "web" / "themes"
# Theme keys of the demo library: built-in themes and the examples it imports.
SOURCES: dict[str, tuple[Path, int | None]] = {
    "dark": (BUILTINS / "dark", 1),
    # Built from settings (builder.json): theme_api 2, read from the folder.
    "windows95": (BUILTINS / "windows95", None),
    "ascii": (BUILTINS / "ascii", None),
    "ocean": (ROOT / "examples" / "themes" / "ocean", None),
    "paper": (ROOT / "examples" / "themes" / "paper", None),
    "tilt": (ROOT / "examples" / "theme-effects" / "tilt", None),
    # A theme of the first contract with classes the core no longer has: the demo
    # shows its report when the fixture is imported (frontend/e2e/theme-compat.spec.ts).
    "retro": (ROOT / "tests" / "fixtures" / "themes" / "retro", None),
}
ITEMS_PER_VERDICT = 40
SAMPLES = 2


def shorten(report: CompatReport) -> dict[str, Any]:
    kept: dict[str, int] = {}
    items = []
    for item in report.items:
        kept[item.verdict] = kept.get(item.verdict, 0) + 1
        if kept[item.verdict] <= ITEMS_PER_VERDICT:
            items.append(item.model_copy(update={"selectors": item.selectors[:SAMPLES]}))
    data: dict[str, Any] = report.model_copy(
        update={
            "items": items,
            "others": report.others[:ITEMS_PER_VERDICT],
            "truncated": report.truncated
            or len(items) < len(report.items)
            or len(report.others) > ITEMS_PER_VERDICT,
        }
    ).model_dump(mode="json")
    data["summary"]["core_version"] = "demo"
    return data


def build_demo_reports() -> dict[str, dict[str, Any]]:
    return {
        key: shorten(check_folder(folder, theme_api=api)) for key, (folder, api) in SOURCES.items()
    }


# «Check» of «Own CSS» in the demo's editor: the server's answer to this sheet. Any other text
# is told to be checked in a shop.
CSS_CHECK_PATH = OUTPUT_PATH.with_name("themeCssCheck.generated.json")
CSS_CHECK_SAMPLE = """.app-shell {
  --accent: #ff5a36;
}

[data-part="home.subscripton"] {
  border-width: 2px;
}

[data-part="card"] {
  box-shadow: none !important;
}

.addon-expanded {
  opacity: 0.9;
}
"""


def build_css_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as folder:
        answer = check_css(
            CSS_CHECK_SAMPLE, current_core(), Path(folder), settings=frozenset({"--accent"})
        )
    return {"css": CSS_CHECK_SAMPLE, "answer": answer.model_dump(mode="json")}


def main() -> None:
    CSS_CHECK_PATH.write_text(
        json.dumps(build_css_check(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    OUTPUT_PATH.write_text(
        json.dumps(build_demo_reports(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
