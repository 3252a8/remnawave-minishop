"""The demo's moves of its themes of the older format are what the server makes.

``frontend/src/lib/webapp/mockApi/themeMigration.generated.json`` is written by
``scripts/export_theme_migration_demo.py`` from ``config/theme_packages/migrate.py``: a
change of the move or of the demo themes without regenerating fails here.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_GENERATOR_PATH = _REPO_ROOT / "scripts" / "export_theme_migration_demo.py"

_spec = importlib.util.spec_from_file_location("export_theme_migration_demo", _GENERATOR_PATH)
assert _spec is not None
assert _spec.loader is not None
export_theme_migration_demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(export_theme_migration_demo)


def test_the_demo_moves_are_current() -> None:
    output_path: Path = export_theme_migration_demo.OUTPUT_PATH
    committed = json.loads(output_path.read_text(encoding="utf-8"))
    assert committed == export_theme_migration_demo.build_demo_moves(), (
        "frontend/src/lib/webapp/mockApi/themeMigration.generated.json is stale; run "
        "`python scripts/export_theme_migration_demo.py` and prettier."
    )
    # The example with a script: the script is listed, not moved.
    assert committed["tilt"]["report"]["left"][0]["code"] == "script"
