"""The reference of theme.json names every token the shop reads."""

from __future__ import annotations

import re
from pathlib import Path

from config.webapp_themes_models import ThemeTokens

REFERENCE = Path(__file__).resolve().parents[2] / "docs" / "features" / "theme-reference.md"


def _documented_tokens() -> list[str]:
    section = REFERENCE.read_text(encoding="utf-8").split("\n## Токены\n", 1)[1]
    section = re.split(r"^## ", section, maxsplit=1, flags=re.MULTILINE)[0]
    return re.findall(r"^\| `([a-z0-9_]+)`", section, flags=re.MULTILINE)


def test_theme_reference_lists_every_token_once() -> None:
    documented = _documented_tokens()

    assert sorted(documented) == sorted(ThemeTokens.model_fields), (
        "Describe the tokens of ThemeTokens in docs/features/theme-reference.md"
    )
