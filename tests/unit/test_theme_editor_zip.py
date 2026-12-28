"""A theme of the editor and its own ZIP: installed back over it, it stays in the editor."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from config.theme_packages.builder import ThemeBuilder
from config.theme_packages.builder_revisions import (
    BuilderDraft,
    read_builder_theme,
    read_draft,
    save_draft,
)
from config.theme_packages.effects import effects_allowed
from config.theme_packages.models import (
    Candidate,
    ExportRequest,
    InstallChoice,
    InstallRequest,
    PackageError,
    ThemeSource,
)
from config.theme_packages.operations import (
    create_import,
    export_themes,
    inspect_import,
    install_import,
    rollback_theme,
)
from config.theme_packages.registry import managed_themes, read_registry
from tests.unit.test_theme_builder_revisions import _create, _publish

Files = dict[str, bytes | None]


def _changed(body: bytes, key: str, changes: Files) -> bytes:
    """The downloaded ZIP with some files changed, added or (None) taken out."""
    with zipfile.ZipFile(io.BytesIO(body)) as source:
        files = {name: source.read(name) for name in source.namelist()}
    for name, content in changes.items():
        files.pop(f"{key}/{name}", None)
        if content is not None:
            files[f"{key}/{name}"] = content
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        for name, content in files.items():
            target.writestr(name, content)
    return out.getvalue()


def _install(
    root: Path, body: bytes, *, allow: bool = False, source: ThemeSource | None = None
) -> Candidate:
    record = create_import(root, 7, source or ThemeSource(label="mine.zip"))
    record = inspect_import(root, record, body)
    (candidate,) = record.candidates
    assert not candidate.error, candidate.detail
    choice = InstallChoice(
        key=candidate.key,
        action="update",
        effects="allow" if allow else "disabled",
        effects_digest=candidate.effects_digest,
        effects_policy=1,
    )
    request = InstallRequest(
        choices=[choice],
        expected_generation=read_registry(root).generation,
        idempotency_key=record.id,
    )
    install_import(root, record.id, 7, request)
    return candidate


@pytest.fixture
def mine(tmp_path: Path) -> tuple[Path, str, bytes]:
    key = _create(tmp_path, name="Neon", based_on="dark")
    settings = {"based_on": "dark", "name": "Neon", "style": {"tokens": {"bg": "#101820"}}}
    _publish(tmp_path, key, settings, css=".app-shell { --own: 1; }")
    return tmp_path, key, export_themes(tmp_path, ExportRequest(keys=[key]))


def _script(body: bytes, key: str) -> Files:
    with zipfile.ZipFile(io.BytesIO(body)) as source:
        metadata = json.loads(source.read(f"{key}/theme-package.json"))
    metadata["effects"] = {"entry": "effects/main.js", "targets": ["home.subscription"]}
    return {
        "theme-package.json": json.dumps(metadata).encode(),
        "effects/main.js": b"export const mount = () => ({ dispose() {} });\n",
    }


def test_its_own_zip_with_changed_css_is_opened_by_the_editor(
    mine: tuple[Path, str, bytes],
) -> None:
    root, key, body = mine
    css = b".app-shell { --own: 2; }\n"
    save_draft(root, key, BuilderDraft(builder=ThemeBuilder.model_validate({"name": "Old"})))
    candidate = _install(root, _changed(body, key, {"style.css": css}))
    assert candidate.warnings == []
    opened = read_builder_theme(root, key)
    assert opened.custom_css == css.decode() and opened.builder.style.tokens["bg"] == "#101820"
    # Changes that were not saved belonged to the replaced version.
    assert opened.draft is None and read_draft(root, key) is None
    assert len(opened.revisions) == 3
    # And it goes on as a theme of the editor: saved, and taken back step by step.
    _publish(root, key, {"based_on": "dark", "name": "Neon"}, css=opened.custom_css)
    rollback_theme(root, key, read_registry(root).generation)
    assert read_builder_theme(root, key).custom_css == css.decode()


@pytest.mark.parametrize("allow", [False, True])
def test_its_javascript_waits_for_the_consent(mine: tuple[Path, str, bytes], allow: bool) -> None:
    root, key, body = mine
    _install(root, _changed(body, key, _script(body, key)), allow=allow)
    state = read_registry(root)
    assert read_builder_theme(root, key).builder.name == "Neon"
    assert effects_allowed(state, key, state.entries[key]) is allow
    # The consent is for the script: a revision that only changes the settings keeps it.
    _publish(root, key, {"based_on": "dark", "name": "Neon", "style": {"spacing": {"inner": 3}}})
    state = read_registry(root)
    assert (root / "_packages" / state.entries[key].digest / "effects/main.js").is_file()
    assert effects_allowed(state, key, state.entries[key]) is allow


def test_a_sheet_of_another_name_becomes_the_themes_own_css(
    mine: tuple[Path, str, bytes],
) -> None:
    root, key, body = mine
    with zipfile.ZipFile(io.BytesIO(body)) as source:
        descriptor = json.loads(source.read(f"{key}/theme.json"))
    descriptor["css_file"] = "css/look.css"
    changes: Files = {
        "theme.json": json.dumps(descriptor).encode(),
        "style.css": None,
        "css/look.css": b".app-shell { background-image: url(../img/dot.svg); }",
        "img/dot.svg": b'<svg xmlns="http://www.w3.org/2000/svg"/>',
    }
    _install(root, _changed(body, key, changes))
    opened = read_builder_theme(root, key)
    assert "img/dot.svg" in opened.custom_css and "../" not in opened.custom_css
    _publish(root, key, {"based_on": "dark", "name": "Neon"}, css=opened.custom_css)
    (theme,) = managed_themes(root)
    assert theme.css_file and theme.css_file.endswith("/style.css")


def test_without_its_settings_the_theme_leaves_the_editor_and_a_step_back_returns_it(
    mine: tuple[Path, str, bytes],
) -> None:
    root, key, body = mine
    bare = _changed(body, key, {"builder.json": None})
    assert _install(root, bare).warnings == ["editor_theme_replaced"]
    with pytest.raises(PackageError) as caught:
        read_builder_theme(root, key)
    assert caught.value.code == "theme_not_editable"
    # The right ZIP after the wrong one is of the editor's theme all the same.
    _install(root, _changed(body, key, {"style.css": b".app-shell { --own: 3; }"}))
    assert "--own: 3" in read_builder_theme(root, key).custom_css


def test_a_step_back_from_such_a_zip_opens_the_editor(mine: tuple[Path, str, bytes]) -> None:
    root, key, body = mine
    _install(root, _changed(body, key, {"builder.json": None}))
    rollback_theme(root, key, read_registry(root).generation)
    assert "--own: 1" in read_builder_theme(root, key).custom_css


def test_a_repository_brings_its_own_updates(mine: tuple[Path, str, bytes]) -> None:
    root, key, body = mine
    source = ThemeSource(kind="github", url="https://github.com/a/b", label="a/b")
    assert _install(root, body, source=source).warnings == ["editor_theme_repository"]
    assert read_registry(root).entries[key].source.kind == "github"
