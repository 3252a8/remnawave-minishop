"""Export the resolved built-in checkout layouts for the frontend demo.

The docs demo and the admin preview run without a backend. They read the
built-in templates from ``frontend/src/lib/checkout/builtinLayouts.generated.json``,
written here from :data:`bot.services.checkout_layouts.RESOLVED_BUILTINS` — the
same resolved layouts the Mini App config and the admin API serve — so the
demo can never drift from the server's built-ins.

Usage::

    python scripts/export_checkout_builtins.py
    cd frontend && npx prettier --write src/lib/checkout/builtinLayouts.generated.json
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

from bot.services.checkout_layout_builtins import BUILTIN_LAYOUT_ORDER  # noqa: E402
from bot.services.checkout_layouts import RESOLVED_BUILTINS, layout_payload  # noqa: E402

OUTPUT_PATH = ROOT / "frontend" / "src" / "lib" / "checkout" / "builtinLayouts.generated.json"


def build_builtin_layouts() -> dict[str, dict[str, Any]]:
    """Resolved built-ins in server order, exactly as clients receive them."""
    return {key: layout_payload(RESOLVED_BUILTINS[key]) for key in BUILTIN_LAYOUT_ORDER}


def main() -> None:
    OUTPUT_PATH.write_text(
        json.dumps(build_builtin_layouts(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
