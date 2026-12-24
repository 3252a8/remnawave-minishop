"""Guard that the demo copy of the built-in checkout layouts matches Python.

The docs demo and the admin preview read the built-in checkout templates from
``frontend/src/lib/checkout/builtinLayouts.generated.json``, written by
``scripts/export_checkout_builtins.py`` from the server's resolved built-ins.
Changing a built-in in Python without regenerating that file fails here.
"""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_GENERATOR_PATH = _REPO_ROOT / "scripts" / "export_checkout_builtins.py"

_spec = importlib.util.spec_from_file_location("export_checkout_builtins", _GENERATOR_PATH)
assert _spec is not None
assert _spec.loader is not None
export_checkout_builtins = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(export_checkout_builtins)


class CheckoutBuiltinsDemoSyncTests(unittest.TestCase):
    def test_committed_snapshot_matches_builtins(self) -> None:
        output_path: Path = export_checkout_builtins.OUTPUT_PATH
        self.assertTrue(
            output_path.exists(),
            "Generated checkout built-ins are missing; run "
            "`python scripts/export_checkout_builtins.py`.",
        )
        committed = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(
            committed,
            export_checkout_builtins.build_builtin_layouts(),
            "frontend/src/lib/checkout/builtinLayouts.generated.json is stale; run "
            "`python scripts/export_checkout_builtins.py` and prettier.",
        )


if __name__ == "__main__":
    unittest.main()
