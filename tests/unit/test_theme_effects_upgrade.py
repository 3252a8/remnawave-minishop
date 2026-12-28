"""A consent to a theme's JavaScript given before the theme editor outlives the update.

The values here were counted by the core without the editor (c04cfbb3): the consents of
the shops keep them, so they may not change with the models.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from config.theme_packages.effects import effects_allowed, trust_fingerprint, validate_effects
from config.theme_packages.models import InstalledVersion, PackageMetadata, ThemeSource
from config.theme_packages.registry import read_registry, write_registry
from config.webapp_themes_models import WebappTheme
from tests.unit.test_theme_effects import active, install_effect

BEFORE_EDITOR = Path(__file__).parents[1] / "fixtures/themes/registry-before-editor.json"
EFFECTS_DIGEST = "492dafd5ca3b80e1f86e8a56d7ba2780ccc23b1e82592bdd9078eecaf63fc36f"
METADATA = PackageMetadata.model_validate(
    {
        "schema_version": 2,
        "version": "1.0.0",
        "author": {"name": "Lain"},
        "effects": {
            "api_version": 1,
            "runtime": "trusted-dom",
            "entry": "effects/main.js",
            "styles": ["effects/main.css"],
            "targets": ["shell.background"],
            "description": {"ru": "Снег"},
        },
    }
)
GITHUB = {
    "kind": "github",
    "label": "x",
    "url": "https://github.com/a/b",
    "ref": "main",
    "commit": "abc",
    "subdir": "themes/snow",
}


def test_the_digest_of_the_effects_is_what_it_was(tmp_path: Path) -> None:
    (tmp_path / "effects").mkdir()
    (tmp_path / "effects/main.js").write_bytes(b"export const mount = () => ({ dispose() {} });\n")
    (tmp_path / "effects/main.css").write_bytes(b"canvas { opacity: 1; }\n")
    assert validate_effects(tmp_path, METADATA) == EFFECTS_DIGEST


@pytest.mark.parametrize(
    ("source", "fingerprint"),
    [
        (
            {"label": "snow.zip"},
            "63394f689a13746e079e31553cb29a0db67b4d0a68c45d3c9c859d9a6f1e1aba",
        ),
        (GITHUB, "f7b72872beb45caec4652701bb0edd4440fed718defb624d53ad2f20e9e46b8d"),
    ],
    ids=["archive", "github"],
)
def test_the_fingerprint_of_a_consent_is_what_it_was(
    source: dict[str, str], fingerprint: str
) -> None:
    entry = InstalledVersion(
        digest="a" * 64,
        metadata=METADATA,
        source=ThemeSource.model_validate(source),
        installed_at=1,
        original=WebappTheme.model_validate({"key": "snow", "names": {"ru": "Снег"}}),
        effects_digest=EFFECTS_DIGEST,
    )
    assert trust_fingerprint(entry) == fingerprint


def test_a_consent_of_the_shop_before_the_editor_still_runs_the_script(tmp_path: Path) -> None:
    install_effect(tmp_path)
    (tmp_path / "_registry/current.json").write_bytes(BEFORE_EDITOR.read_bytes())
    state = read_registry(tmp_path)
    assert effects_allowed(state, "ocean", state.entries["ocean"])
    assert active(tmp_path) is not None
    # So it does after the editor's core has written the registry itself.
    write_registry(tmp_path, state)
    assert active(tmp_path) is not None
