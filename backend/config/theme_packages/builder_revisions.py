"""Themes made in the theme editor: revisions of a package in the registry.

A theme of the editor is a package like an installed one: its folder
holds ``builder.json`` (what differs from the built-in theme it started from),
``theme.json`` compiled from the base and ``builder.json``, ``theme-package.json``
and, when the theme has its own CSS, ``style.css``. Saving makes a new revision:
the folder is stored under its digest and the registry entry keeps the previous
versions, so the existing rollback takes one step back.

A draft is what the editor keeps between visits without publishing it:
``_drafts/<key>.json``, one per theme, dropped when a revision is saved.

The name and the description are one string each in ``builder.json``; the package
writes the same string for every base language of the admin (ru, en).
"""

from __future__ import annotations

import json
import logging
import shutil
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import Field, JsonValue, ValidationError

from config.webapp_themes_models import WebappTheme

from .archive import allowed_file, content_digest, inspect_theme
from .builder import (
    BUILDER_FILENAME,
    BUILDER_NAME_LIMIT,
    BUILDER_THEME_API,
    BuilderBase,
    ThemeBuilder,
    read_builder,
    settings_problem,
)
from .builder_entry import MIGRATED_SHEET, NAME_LANGUAGES, STYLE_FILE, compiled_theme
from .css import fork_css
from .migrate_report import MigrationReport
from .models import (
    BUILTINS,
    Compatibility,
    InstalledTheme,
    InstalledVersion,
    MutationOut,
    PackageError,
    PackageMetadata,
    Registry,
    StrictModel,
    ThemeKey,
    ThemeSource,
)
from .paths import atomic_model, confined, read_json, registry_lock
from .placed import theme_source
from .registry import (
    check_generation,
    collect_garbage,
    read_registry,
    require_capacity,
    write_registry,
)

logger = logging.getLogger(__name__)

DRAFTS_DIR = "_drafts"
# The sheet of a theme of the older format moved into the editor (migrate.py).
MIGRATED_FILE = MIGRATED_SHEET
MAX_CUSTOM_CSS = 512 * 1024
MAX_MIGRATED_CSS = 1024 * 1024
# A draft holds both sheets, their letters up to six bytes each in JSON, and the settings.
MAX_DRAFT = 6 * (MAX_CUSTOM_CSS + MAX_MIGRATED_CSS) + 1024 * 1024
# What the editor owns in an entry: an owner's older edits of these would hide its changes.
EDITOR_FIELDS = frozenset({"tokens", "variants", "looks", "names"})
# «Open in …» and «Use in admin panel»: the library's menu sets them, not the editor.
_MENU_FIELDS = ("active_variant", "use_in_admin")
# Keys of themes: as ThemeKey allows.
KEY_LIMIT = 64


class BuilderDraft(StrictModel):
    builder: ThemeBuilder
    custom_css: str = Field(default="", max_length=MAX_CUSTOM_CSS)
    # The sheet a theme of the older format brought (builder.migrated_css).
    migrated_css: str = Field(default="", max_length=MAX_MIGRATED_CSS)


class BuilderSaved(BuilderDraft):
    saved_at: float


class BuilderPublishRequest(BuilderDraft):
    expected_generation: int = Field(ge=0)


class BuilderCreateRequest(StrictModel):
    # A built-in base, or an installed theme with the editor's settings to copy.
    based_on: BuilderBase | None = None
    copy_of: str | None = Field(default=None, min_length=1, max_length=KEY_LIMIT)
    name: str = Field(min_length=1, max_length=BUILDER_NAME_LIMIT)
    # What the owner made of a built-in theme before saving it: the first revision. A refusal
    # (a mistake in the CSS) leaves no theme behind.
    draft: BuilderDraft | None = None
    expected_generation: int = Field(ge=0)


class BuilderRevisionOut(StrictModel):
    digest: str
    version: str
    saved_at: float


class BuilderThemeOut(StrictModel):
    key: str
    # A built-in theme: it is not changed, saving it makes a theme of the shop's own.
    builtin: bool
    builder: ThemeBuilder
    custom_css: str = ""
    migrated_css: str = ""
    # The package's own description by language: a copy's settings may have none.
    package_description: dict[str, str] = Field(default_factory=dict)
    # A theme of the older format moved into the editor: where from and what stayed.
    migrated_from: str = ""
    migration: MigrationReport | None = None
    generation: int
    digest: str = ""
    # The current revision first.
    revisions: list[BuilderRevisionOut] = Field(default_factory=list)
    draft: BuilderSaved | None = None


def _draft_path(root: Path, key: str) -> Path:
    return confined(root, f"{DRAFTS_DIR}/{key}.json")


def _checked_key(key: str) -> str:
    from pydantic import TypeAdapter

    try:
        return TypeAdapter(ThemeKey).validate_python(key)
    except ValidationError as exc:
        raise PackageError("theme_not_found", key, 404) from exc


def read_draft(root: Path, key: str) -> BuilderSaved | None:
    path = _draft_path(root, _checked_key(key))
    if not path.is_file():
        return None
    try:
        return BuilderSaved.model_validate(read_json(path, MAX_DRAFT))
    except (ValidationError, PackageError, ValueError):
        # A draft of a newer editor or a broken file is not the theme: it is left out.
        return None


def save_draft(root: Path, key: str, draft: BuilderDraft) -> BuilderSaved:
    path = _draft_path(root, _checked_key(key))
    if key not in BUILTINS and key not in read_registry(root).entries:
        # A late autosave of a theme deleted meanwhile.
        raise PackageError("theme_not_found", key, 404)
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = BuilderSaved(**draft.model_dump(), saved_at=time.time())
    atomic_model(path, saved)
    return saved


def discard_draft(root: Path, key: str) -> None:
    _draft_path(root, _checked_key(key)).unlink(missing_ok=True)


def _package(root: Path, digest: str) -> Path:
    return confined(root, f"_packages/{digest}")


def _version(entry: InstalledVersion) -> BuilderRevisionOut:
    return BuilderRevisionOut(
        digest=entry.digest, version=entry.metadata.version, saved_at=entry.installed_at
    )


def _sheets(
    folder: Path, entry: InstalledVersion, builder: ThemeBuilder, original: str, key: str
) -> tuple[str, str]:
    """The own CSS of a package with builder.json and the one it brought from the older
    format, as the editor writes them: under its names and for the theme ``key``."""

    def sheet(path: str) -> str:
        file = confined(folder, path)
        if not file.is_file():
            return ""
        text = file.read_text(encoding="utf-8")
        if original == key and path in {STYLE_FILE, MIGRATED_FILE}:
            return text
        return fork_css(text, original.lower(), key, path, target=STYLE_FILE)

    # Its own style sheet: the one theme.json names, by any name; else style.css.
    own = entry.original.css_file or (STYLE_FILE if builder.custom_css else "")
    return sheet(own) if own else "", sheet(MIGRATED_FILE) if builder.migrated_css else ""


def read_builder_theme(root: Path, key: str) -> BuilderThemeOut:
    """What the editor opens: a built-in base or a theme made in the editor."""
    key = _checked_key(key)
    state = read_registry(root)
    if key in BUILTINS and key != "light":
        return BuilderThemeOut(
            key=key,
            builtin=True,
            builder=ThemeBuilder.model_validate({"based_on": key}),
            generation=state.generation,
            draft=read_draft(root, key),
        )
    entry = state.entries.get(key)
    if entry is None:
        raise PackageError("theme_not_found", key, 404)
    folder = _package(root, entry.digest)
    try:
        builder = read_builder(folder)
    except (ValidationError, ValueError) as exc:
        raise PackageError("invalid_theme_settings", settings_problem(exc), 409) from exc
    if builder is None or entry.source.kind != "builder":
        raise PackageError("theme_not_editable", key, 409)
    css, migrated = _sheets(folder, entry, builder, key, key)
    return BuilderThemeOut(
        key=key,
        builtin=False,
        builder=builder,
        custom_css=css,
        migrated_css=migrated,
        package_description=entry.metadata.description,
        migrated_from=entry.source.migrated_from,
        migration=entry.source.migration,
        generation=state.generation,
        digest=entry.digest,
        revisions=[_version(entry), *(_version(version) for version in entry.history)],
        draft=read_draft(root, key),
    )


# What the editor writes itself; everything else of a package a theme was copied from
# goes along from revision to revision.
_WRITTEN_FILES = frozenset(
    {"theme.json", "theme-package.json", BUILDER_FILENAME, STYLE_FILE, MIGRATED_FILE}
)


def _copy_assets(source: Path, target: Path, metadata: PackageMetadata) -> None:
    """Pictures, fonts, licences and purchase templates, and the files of the effects."""
    effects = metadata.effects
    declared = {effects.entry, *effects.styles} if effects else set()
    for path in sorted(source.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(source)
        name = relative.as_posix()
        if name in _WRITTEN_FILES or relative.parts[0].startswith((".", "_")):
            continue
        # The theme's own sheet is written as style.css: no other sheet is of use.
        if name not in declared and (path.suffix.lower() == ".css" or not allowed_file(path)):
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)


def _revision_metadata(
    builder: ThemeBuilder, version: str, origin: PackageMetadata | None
) -> PackageMetadata:
    """The author, the licence and the rest of the package stay; the version is the
    revision's. The editor has one field for the description, filled with the package's in
    the owner's language: left as it is, the package keeps its translations; changed, the
    new text is the description in every language; emptied, there is none."""
    metadata = origin.model_copy(deep=True) if origin else PackageMetadata()
    metadata.schema_version = 2
    metadata.version = version
    metadata.compatibility = Compatibility(theme_api=BUILDER_THEME_API)
    kept = {text.strip() for text in metadata.description.values()}
    if builder.description and builder.description not in kept:
        metadata.description = dict.fromkeys(NAME_LANGUAGES, builder.description)
    return metadata


def _write_folder(
    folder: Path,
    key: str,
    request: BuilderDraft,
    bases: dict[str, dict[str, Any]],
    version: str,
    assets_from: Path | None = None,
    origin: PackageMetadata | None = None,
) -> None:
    builder = request.builder.model_copy(
        update={
            "custom_css": bool(request.custom_css.strip()),
            "migrated_css": bool(request.migrated_css.strip()),
        }
    )
    folder.mkdir(parents=True)
    metadata = _revision_metadata(builder, version, origin)
    files: dict[str, str] = {
        "theme.json": json.dumps(compiled_theme(key, builder, bases), ensure_ascii=False, indent=2),
        BUILDER_FILENAME: builder.model_dump_json(indent=2, exclude_defaults=True),
        "theme-package.json": metadata.model_dump_json(
            indent=2, exclude_defaults=True, exclude_none=True
        ),
    }
    if builder.custom_css:
        files[STYLE_FILE] = request.custom_css
    if builder.migrated_css:
        files[MIGRATED_FILE] = request.migrated_css
    if assets_from is not None:
        _copy_assets(assets_from, folder, metadata)
    for name, text in files.items():
        (folder / name).write_text(text + ("" if text.endswith("\n") else "\n"), encoding="utf-8")


def _next_version(entry: InstalledTheme | None) -> str:
    """Revisions are numbered as versions of the package: 1.0.0, 2.0.0, ... After a step
    back the next one goes after the highest, so no two of the history share a number."""
    entries = [entry, *entry.history] if entry else []
    majors = [item.metadata.version.split(".")[0] for item in entries]
    return f"{max((int(major) for major in majors if major.isdigit()), default=0) + 1}.0.0"


def _store_revision(
    root: Path,
    key: str,
    request: BuilderDraft,
    bases: dict[str, dict[str, Any]],
    version: str,
    assets_from: Path | None = None,
    origin: PackageMetadata | None = None,
) -> InstalledTheme:
    """Writes the folder of a revision under its digest and returns its registry entry."""
    staging = confined(root, f"_packages/tmp-{uuid.uuid4().hex}")
    staging.parent.mkdir(exist_ok=True)
    try:
        _write_folder(staging, key, request, bases, version, assets_from, origin)
        candidate = inspect_theme(staging, ".")
        if candidate.error or candidate.theme is None:
            raise PackageError(candidate.error or "invalid_theme_settings", candidate.detail)
        require_capacity(root, candidate.size)
        target = _package(root, candidate.digest)
        if target.exists():
            shutil.rmtree(staging)
        else:
            staging.rename(target)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return InstalledTheme(
        digest=candidate.digest,
        effects_digest=candidate.effects_digest,
        metadata=candidate.metadata,
        source=ThemeSource(kind="builder"),
        installed_at=time.time(),
        original=WebappTheme.model_validate(candidate.theme.model_dump(mode="json")),
    )


def _is_same(
    root: Path, key: str, request: BuilderDraft, previous: InstalledTheme, **written: Any
) -> bool:
    """Whether the settings under the same version are the package the theme has already."""
    staging = confined(root, f"_packages/tmp-{uuid.uuid4().hex}")
    staging.parent.mkdir(exist_ok=True)
    try:
        _write_folder(staging, key, request, version=previous.metadata.version, **written)
        return content_digest(staging) == previous.digest
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def editor_overrides(overrides: dict[str, JsonValue]) -> dict[str, JsonValue]:
    """The owner's older edits without those that would hide a new revision."""
    return {name: value for name, value in overrides.items() if name not in EDITOR_FIELDS}


def create_builder_theme(
    root: Path,
    request: BuilderCreateRequest,
    bases: dict[str, dict[str, Any]],
    make_key: Callable[[Callable[[str], bool]], str | None],
    taken: frozenset[str] = frozenset(),
    builder: ThemeBuilder | None = None,
    overrides: dict[str, JsonValue] | None = None,
) -> MutationOut:
    """A new theme from a built-in one: its first revision, named by the owner.

    ``make_key`` picks a free key given what is used (the editors' shared rule,
    ``bot.services.builder_common.keys``). ``builder`` gives the first revision
    settings of its own and ``overrides`` what the package does not say (the move of a
    shop's settings, ``settings_move.py``).
    """
    with registry_lock(root):
        state = read_registry(root)
        check_generation(state, request.expected_generation)

        def used(key: str) -> bool:
            return key in state.entries or key in taken or (root / key).exists()

        key = make_key(used)
        if key is None or key in BUILTINS or key.startswith("_"):
            raise PackageError("theme_key_unavailable", status=409)
        assets: Path | None = None
        origin: PackageMetadata | None = None
        if request.copy_of:
            draft, assets = _copy_draft(root, state, request.copy_of, request.name.strip(), key)
            origin = theme_source(root, state, request.copy_of)[1].metadata
            # What the owner chose for the original in the library's menu is the copy's too.
            chosen = theme_source(root, state, request.copy_of)[1].overrides
            overrides = {name: chosen[name] for name in _MENU_FIELDS if name in chosen}
        else:
            draft = request.draft or BuilderDraft(builder=builder or ThemeBuilder())
            named = {"based_on": request.based_on, "name": request.name.strip()}
            draft = draft.model_copy(update={"builder": draft.builder.model_copy(update=named)})
        version = (origin.version if origin else "") or _next_version(None)
        entry = _store_revision(root, key, draft, bases, version, assets, origin)
        if request.copy_of:
            entry.source.copied_from = request.copy_of
        entry.overrides = {"default": False, "enabled": True, **(overrides or {})}
        state.removed = [item for item in state.removed if item != key]
        # JavaScript goes along with a copy, the consent to run it does not.
        state.effects.pop(key, None)
        state.entries[key] = entry
        write_registry(root, state)
        # Unsaved changes of a deleted theme of this key are not the new one's.
        discard_draft(root, key)
        if request.draft is not None and request.based_on:
            # What waited over the built-in theme is saved: it opens as it is again.
            discard_draft(root, request.based_on)
        return MutationOut(generation=state.generation, keys=[key])


def _copy_draft(
    root: Path, state: Registry, original: str, name: str, key: str
) -> tuple[BuilderDraft, Path]:
    """The settings and own CSS of an installed theme with builder.json, for a copy ``key``.

    The original package is not changed: the copy is a theme of the editor of its own.
    """
    folder, entry = theme_source(root, state, original)
    try:
        builder = read_builder(folder)
    except (ValidationError, ValueError) as exc:
        raise PackageError("invalid_theme_settings", settings_problem(exc), 409) from exc
    if builder is None:
        raise PackageError("theme_not_editable", original, 409)

    css, migrated = _sheets(folder, entry, builder, original, key)
    builder = builder.model_copy(
        update={
            "name": name,
            "custom_css": bool(css.strip()),
            "migrated_css": bool(migrated.strip()),
        }
    )
    return BuilderDraft(builder=builder, custom_css=css, migrated_css=migrated), folder


def publish_builder_theme(
    root: Path, key: str, request: BuilderPublishRequest, bases: dict[str, dict[str, Any]]
) -> MutationOut:
    """Saves the editor's settings as a new revision of a theme made in the editor."""
    key = _checked_key(key)
    if key in BUILTINS:
        raise PackageError("protected_theme", key)
    with registry_lock(root):
        state = read_registry(root)
        check_generation(state, request.expected_generation)
        previous = state.entries.get(key)
        if previous is None:
            raise PackageError("theme_not_found", key, 404)
        if previous.source.kind != "builder":
            raise PackageError("theme_not_editable", key, 409)
        # The same settings under the same version are the same package: no new revision.
        # The files and the author of a copied package go along with every revision.
        assets = _package(root, previous.digest)
        origin = previous.metadata.model_copy(deep=True)
        if not request.builder.description:
            # The owner emptied the description.
            origin.description = {}
        if _is_same(root, key, request, previous, bases=bases, assets_from=assets, origin=origin):
            discard_draft(root, key)
            return MutationOut(generation=state.generation, keys=[key])
        entry = _store_revision(root, key, request, bases, _next_version(previous), assets, origin)
        entry.source = previous.source
        entry.overrides = editor_overrides(previous.overrides)
        entry.history = [
            InstalledVersion.model_validate(
                previous.model_dump(
                    exclude={"overrides", "history", "adopted_digest", "preview_override"}
                )
            ),
            *previous.history,
        ][:5]
        entry.preview_override = previous.preview_override
        state.entries[key] = entry
        write_registry(root, state)
        discard_draft(root, key)
        saved = MutationOut(generation=state.generation, keys=[key])
    # A shop that installs no packages has no other moment to drop old revisions.
    try:
        collect_garbage(root)
    except (OSError, PackageError):
        logger.warning("Old revisions of themes were not deleted", exc_info=True)
    return saved
