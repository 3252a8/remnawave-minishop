"""Export the moves of the demo's themes of the older format into the editor.

The docs demo runs without a backend. «Move into the editor» of its theme library
reads ``frontend/src/lib/webapp/mockApi/themeMigration.generated.json``, written here by
the same move the server makes (``config/theme_packages/migrate.py``): the settings, the
moved sheet and the report of each example of the older format the demo imports.

Usage::

    python scripts/export_theme_migration_demo.py
    cd frontend && npx prettier --write src/lib/webapp/mockApi/themeMigration.generated.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for _path in (str(BACKEND), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from config.theme_packages.archive import inspect_theme  # noqa: E402
from config.theme_packages.migrate import plan_folder  # noqa: E402

OUTPUT_PATH = (
    ROOT / "frontend" / "src" / "lib" / "webapp" / "mockApi" / "themeMigration.generated.json"
)
# The demo library's themes of the older format (scripts/export_theme_compat_demo.py).
SOURCES: dict[str, Path] = {
    "ocean": ROOT / "examples" / "themes" / "ocean",
    "paper": ROOT / "examples" / "themes" / "paper",
    "tilt": ROOT / "examples" / "theme-effects" / "tilt",
}


def build_demo_moves() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for key, folder in SOURCES.items():
        candidate = inspect_theme(folder, ".")
        if candidate.theme is None:
            raise SystemExit(f"{key}: {candidate.error} {candidate.detail}")
        plan = plan_folder(folder, candidate.theme, candidate.metadata)
        out[key] = {
            "name": plan.name,
            "builder": plan.builder.model_dump(mode="json", exclude_defaults=True),
            "migrated_css": plan.migrated_css,
            "report": plan.report.model_dump(mode="json"),
        }
    return out


def main() -> None:
    OUTPUT_PATH.write_text(
        json.dumps(build_demo_moves(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
