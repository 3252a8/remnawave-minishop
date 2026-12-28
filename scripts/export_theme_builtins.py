"""Export the built-in themes drawn from settings for the frontend demo.

Windows 95 and ASCII are described by ``builder.json`` (theme contract 2): the
server compiles it into the theme entry (tokens, variants and ``looks``). The
docs demo has no server, so it reads the compiled entries from
``frontend/src/lib/webapp/previewMock/builtinThemes.generated.json``, written here
with the server's own compiler, so the demo cannot drift from the server.

Usage::

    python scripts/export_theme_builtins.py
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

from config.theme_packages.builder import BUILDER_FILENAME  # noqa: E402
from config.webapp_themes_store import (  # noqa: E402
    DEFAULT_THEMES_SOURCE_DIR,
    default_webapp_theme_descriptors,
)

OUTPUT_PATH = (
    ROOT / "frontend" / "src" / "lib" / "webapp" / "previewMock" / "builtinThemes.generated.json"
)
FIELDS = ("tokens", "variants", "looks")


def build_builtin_themes() -> dict[str, dict[str, Any]]:
    """The compiled fields of every built-in theme that has settings, by key."""
    descriptors = default_webapp_theme_descriptors()
    return {
        key: {field: descriptors[key][field] for field in FIELDS if field in descriptors[key]}
        for key in sorted(descriptors)
        if (DEFAULT_THEMES_SOURCE_DIR / key / BUILDER_FILENAME).is_file()
    }


def serialize() -> str:
    return json.dumps(build_builtin_themes(), ensure_ascii=False, indent=2) + "\n"


def main() -> None:
    OUTPUT_PATH.write_text(serialize(), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
