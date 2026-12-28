"""Check a theme package against the theme contract and the class freeze.

Every selector of a package (the rules of its style sheets and the selector
strings of its effect scripts) gets a verdict by what it relies on:

- ``contract`` — parts, states and documented synonyms of the theme contract:
  reliable across updates;
- ``protected`` — classes of the freeze (``theme-legacy-classes.json``): the
  core keeps them, renames them only with a synonym and removes them only with
  a removal record;
- ``unprotected`` — classes the core renders today but has not promised to keep;
- ``missing`` — what the core had and has no more: the rule stopped working;
- ``absent`` — what the core never had, by a list that follows its releases (a class of
  another theme, a mistyped part): the rule never did anything, so an update took nothing
  from the theme and its level does not change.

A selector takes its weakest verdict. Classes the theme creates itself, or
that belong to plugins and libraries, are reported apart and do not make a
selector weaker. The package level follows: ``broken`` when a rule stopped
working, ``contract2`` for packages of theme_api 2 (and packages without CSS or
scripts), otherwise ``legacy-risk`` or ``legacy-ok``.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .builder import BUILDER_FILENAME, compiled_fields, package_theme_api, read_builder
from .compat_models import (
    CompatChange,
    CompatCounts,
    CompatFile,
    CompatItem,
    CompatOther,
    CompatReport,
    CompatSummary,
    CompatWarning,
    Level,
    Origin,
    Verdict,
    WarningKind,
)
from .compat_scan import (
    MAX_SELECTORS,
    Selector,
    SelectorItems,
    scan_script,
    scan_sheet,
    selector_items,
)
from .compat_values import (
    LIBRARY_STATES,
    BlockAttribute,
    closest_value,
    contract_attributes,
    contract_block_attributes,
    contract_roles,
    contract_settings,
    mistyped_roles,
)
from .models import LEGACY_THEME_API, PackageMetadata

# Bump when a change of the check alters results for unchanged inputs: stored
# reports of the previous algorithm are then recomputed.
ANALYZER_VERSION = 5
CONTRACT_DIR = Path(__file__).resolve().parent / "contract"
CONTRACT_FILE = "theme-contract.json"
LEGACY_FILE = "theme-legacy-classes.json"
CORE_CLASSES_FILE = "theme-core-classes.json"
CONTRACT_FILES = (CONTRACT_FILE, LEGACY_FILE, CORE_CLASSES_FILE)
# The shell carries the theme key and variant as classes (part ``shell``).
CONTRACT_PREFIXES = ("theme-key-", "theme-variant-")
# The shell's own class: the documented place for a theme's variables.
CONTRACT_CLASSES = frozenset({"app-shell"})
MAX_LISTED = 300
_CODE_SUFFIXES = frozenset({".css", ".js", ".mjs"})
MAX_SAMPLES = 4

# A rule that never worked is not one an update took away, whatever else it names.
_VERDICT_RANK: dict[str, int] = {
    "contract": 0,
    "protected": 1,
    "unprotected": 2,
    "missing": 3,
    "absent": 4,
}


@dataclass(frozen=True)
class CoreContract:
    """What one revision of the core promises and renders."""

    stamp: str
    theme_api: int
    parts: frozenset[str]
    states: frozenset[str]
    contract_classes: frozenset[str]
    frozen: frozenset[str]
    aliases: Mapping[str, str]
    removed: Mapping[str, Mapping[str, str]]
    classes: frozenset[str] | None
    # The version the class index was made for: the index follows releases, not commits.
    classes_version: str
    prefixes: tuple[str, ...]
    families: frozenset[str]
    # The classes outside the freeze that left the core, with the version (``gone``).
    gone: Mapping[str, str] = field(default_factory=dict)
    # The attributes of the shell and their values (data-sub, data-screen, data-look-…).
    attributes: Mapping[str, frozenset[str]] = field(default_factory=dict)
    # Those below the shell: of the cells and the cards (data-block, data-outline, …).
    block_attributes: Mapping[str, BlockAttribute] = field(default_factory=dict)
    # The icons builder.json may name; empty for a revision without the list.
    icons: frozenset[str] = frozenset()
    # The attribute of each setting of a theme (``looks`` of its entry).
    settings: Mapping[str, str] = field(default_factory=dict)
    roles: frozenset[str] = frozenset()
    # The parts a theme's JavaScript may lay a layer over (lib/theme/effectTargets.ts).
    effect_parts: frozenset[str] = frozenset()
    # What the core this one is compared with has (``after``): an attribute, a value or a
    # role known there and not here does nothing in this revision.
    known: CoreContract | None = None

    @classmethod
    def from_texts(cls, texts: Mapping[str, str]) -> CoreContract:
        """Build from the three files by name; the class index may be absent."""
        contract = json.loads(texts[CONTRACT_FILE])
        legacy = json.loads(texts[LEGACY_FILE])
        index = json.loads(texts[CORE_CLASSES_FILE]) if texts.get(CORE_CLASSES_FILE) else None
        digest = hashlib.sha256(f"compat-{ANALYZER_VERSION}".encode())
        for name in CONTRACT_FILES:
            digest.update(b"\0" + texts.get(name, "").replace("\r\n", "\n").encode())
        parts = frozenset(part["name"] for part in contract.get("parts", []))
        states = set(contract.get("states", []))
        synonyms: set[str] = set()
        for part in contract.get("parts", []):
            states.update(part.get("own_states", []))
            for synonym in part.get("synonyms", []):
                # `.checkout[data-window]`: the class of it is promised too.
                if named := re.fullmatch(r"\.([A-Za-z_][\w-]*)(?:\[[^\]]*\])?", synonym):
                    synonyms.add(named.group(1))
        kept = {str(item["name"]) for item in contract.get("classes", [])}
        frozen = {
            name for source in legacy.get("sources", {}).values() for name in source["classes"]
        }
        classes = frozenset(index["classes"]) if index else None
        prefixes = tuple(index["prefixes"]) if index else ()
        families = {_family(name) for name in classes or ()} | {
            _family(prefix) for prefix in prefixes
        }
        return cls(
            stamp=digest.hexdigest()[:16],
            theme_api=int(contract.get("theme_api", 1)),
            parts=parts,
            states=frozenset(states),
            contract_classes=frozenset(synonyms | kept) | CONTRACT_CLASSES,
            frozen=frozenset(frozen),
            aliases=dict(legacy.get("aliases", {})),
            removed=dict(legacy.get("removed", {})),
            classes=classes,
            classes_version=str(index.get("version", "")) if index else "",
            prefixes=prefixes,
            families=frozenset(families),
            gone=dict(index.get("gone", {})) if index else {},
            attributes=contract_attributes(contract),
            block_attributes=contract_block_attributes(contract),
            icons=frozenset(contract.get("icons", [])),
            settings=contract_settings(contract),
            roles=contract_roles(contract),
            effect_parts=frozenset(contract.get("effect_parts", [])),
        )

    @classmethod
    def from_directory(cls, folder: Path) -> CoreContract:
        texts = {
            name: (folder / name).read_text(encoding="utf-8")
            for name in CONTRACT_FILES
            if (folder / name).is_file()
        }
        return cls.from_texts(texts)

    def after(self, previous: CoreContract) -> CoreContract:
        """This revision as the update of ``previous``.

        A class whose whole family left the core would otherwise look like a
        plugin class: the families of the previous revision still count as the
        core's, so such a class is reported as gone.
        """
        return dataclasses.replace(self, families=self.families | previous.families, known=previous)

    def has_class(self, name: str) -> bool:
        if self.classes is None:
            return True  # Unknown: an old revision without the class index.
        return name in self.classes or any(name.startswith(prefix) for prefix in self.prefixes)


@functools.cache
def current_core() -> CoreContract:
    """The contract of this build of the core."""
    return CoreContract.from_directory(CONTRACT_DIR)


def _family(name: str) -> str:
    return re.split(r"[-_]", name.lstrip("-"), maxsplit=1)[0]


@dataclass(frozen=True)
class _Judgement:
    verdict: Verdict | None
    origin: Origin | None = None
    replacement: str = ""
    since: str = ""
    reason: str = ""


def judge_class(name: str, core: CoreContract, own: frozenset[str]) -> _Judgement:
    if name in core.contract_classes or name.startswith(CONTRACT_PREFIXES):
        return _Judgement("contract")
    if name in core.removed:
        record = core.removed[name]
        new = str(record.get("replacement", ""))
        return _Judgement(
            "missing",
            replacement=f".{new}" if new else "",
            since=str(record.get("since", "")),
            reason=str(record.get("reason", "")),
        )
    if name in core.aliases:
        return _Judgement("protected", replacement=core.aliases[name])
    if name in core.frozen:
        return _Judgement("protected")
    if core.has_class(name):
        return _Judgement("unprotected")
    if name in own:
        return _Judgement(None, "own")
    if name in core.gone:
        return _Judgement("missing", since=core.gone[name])
    if core.known is not None and core.known.has_class(name) and core.known.classes is not None:
        return _Judgement("missing")
    if _family(name) in core.families:
        return _Judgement("absent")
    return _Judgement(None, "foreign")


# The wrapper of a plugin's block: ``plugin.<plugin>.<view>`` (lib/webapp/pluginParts.ts).
PLUGIN_PART = re.compile(r"plugin\.[a-z][a-z0-9_-]{0,63}\.[a-z][a-z0-9-]{1,63}")


def judge_part(operator: str, value: str, core: CoreContract) -> _Judgement:
    if not operator:
        return _Judgement("contract")
    if value.startswith("plugin.") and (operator != "=" or PLUGIN_PART.fullmatch(value)):
        return _Judgement("contract")
    if operator == "=" and value in core.parts:
        return _Judgement("contract")
    if operator in {"^=", "*=", "~=", "|="} and any(
        value in part if operator == "*=" else part.startswith(value) for part in core.parts
    ):
        return _Judgement("contract")
    if core.known is not None and value in core.known.parts:
        return _Judgement("missing")
    close = closest_value("data-part", value, core.parts) if operator == "=" else ""
    return _Judgement("absent", replacement=f'[data-part="{close}"]' if close else "")


def judge_attribute(
    name: str, operator: str, value: str, core: CoreContract, of_part: bool
) -> _Judgement | None:
    """An attribute of the shell or the state of a part; ``None`` for any other."""
    if name == "data-state":
        if operator != "=":
            return None
        if value in core.states:
            return _Judgement("contract")
        if not of_part or value in LIBRARY_STATES:
            return None
        return _unknown(name, value, core.states, core.known.states if core.known else ())
    values = core.attributes.get(name)
    newer = core.known.attributes.get(name) if core.known else None
    if values is None:
        if newer is not None:
            return _Judgement("missing")
        return _Judgement("absent") if name.startswith("data-look-") else None
    if not operator or (operator == "=" and value in values):
        return _Judgement("contract")
    return _unknown(name, value, values, newer or ()) if operator == "=" else None


def judge_block_attribute(
    name: str, operator: str, value: str, core: CoreContract, classes: frozenset[str]
) -> _Judgement | None:
    """An attribute of a cell or a card; ``None`` when it may be another's of that name.

    ``classes`` are those of the whole selector. A value that is not of the contract is a
    mistake where the attribute can only be the core's: beside a class it stands on, by a
    name nothing else has, or one letter away from a value of it.
    """
    spec = core.block_attributes.get(name)
    if spec is None:
        newer = core.known.block_attributes.get(name) if core.known else None
        ours = newer is not None and (not newer.on or bool(newer.on & classes))
        return _Judgement("missing") if ours else None
    if name in core.attributes and not spec.on & classes:
        return None  # The shell's own attribute of this name.
    if not operator or not spec.values:
        return _Judgement("contract")
    if operator != "=":
        return None
    if value in spec.values or (name == "data-block" and PLUGIN_PART.fullmatch(value)):
        return _Judgement("contract")
    judged = _unknown(name, value, spec.values)
    if spec.on and not spec.on & classes and not judged.replacement:
        return None
    return judged


def _unknown(name: str, value: str, values: Iterable[str], newer: Iterable[str] = ()) -> _Judgement:
    close = closest_value(name, value, values)
    return _Judgement(
        "missing" if value in newer else "absent",
        replacement=f'[{name}="{close}"]' if close else "",
        reason=", ".join(sorted(values)),
    )


def missing_settings(folder: Path, core: CoreContract) -> list[CompatItem]:
    """The settings of ``builder.json`` that the revision ``core`` does not know yet."""
    if core.known is None:
        return []
    try:
        builder = read_builder(folder)
    except (OSError, ValueError):
        return []
    items = []
    for name, value in (compiled_fields(builder)["looks"] if builder else {}).items():
        attribute = core.known.settings.get(name, "")
        if str(value) not in core.known.attributes.get(attribute, ()):
            continue
        if str(value) not in core.attributes.get(attribute, ()):
            label = f'[{attribute}="{value}"]'
            items.append(
                CompatItem(name=label, verdict="missing", rules=1, selectors=[BUILDER_FILENAME])
            )
    return items


def unknown_icons(folder: Path, core: CoreContract) -> list[CompatItem]:
    """The icons ``builder.json`` names that the core has not: it draws its own instead."""
    try:
        builder = read_builder(folder)
    except (OSError, ValueError):
        return []
    if builder is None or not core.icons:
        return []
    newer = core.known.icons if core.known else frozenset()
    names: dict[str, int] = {}

    def walk(value: object) -> None:
        if isinstance(value, dict):
            icon = value.get("icon")
            if isinstance(icon, str):
                names[icon] = names.get(icon, 0) + 1
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(builder.model_dump(mode="json", exclude_none=True))
    return [
        CompatItem(
            name=f"icon {name}",
            verdict="missing" if name in newer else "absent",
            rules=rules,
            selectors=[BUILDER_FILENAME],
            replacement=closest_value("icon", name, core.icons),
        )
        for name, rules in names.items()
        if name not in core.icons
    ]


@dataclass
class _Entry:
    name: str
    judgement: _Judgement
    selectors: list[str]
    rules: int = 0


def package_files(folder: Path) -> list[Path]:
    """Style sheets and scripts of a package folder, in a stable order."""
    drawn = _look_source(folder)
    return [
        path
        for path in sorted(folder.rglob("*"))
        if path.is_file()
        and not path.is_symlink()
        and path.suffix.lower() in _CODE_SUFFIXES
        and path != drawn
    ]


def _look_source(folder: Path) -> Path | None:
    """The sheet of a built-in theme the core draws as a look: not CSS of the theme's own."""
    # The store reads folders through this package.
    from config.webapp_themes_store import DEFAULT_THEMES_SOURCE_DIR

    if folder.resolve().parent == DEFAULT_THEMES_SOURCE_DIR and (
        (folder / BUILDER_FILENAME).is_file()
    ):
        return folder / "style.css"
    return None


def read_metadata(folder: Path) -> PackageMetadata:
    path = folder / "theme-package.json"
    if not path.is_file():
        return PackageMetadata()
    try:
        return PackageMetadata.model_validate_json(path.read_bytes())
    except ValueError:
        return PackageMetadata()


def check_folder(
    folder: Path,
    core: CoreContract | None = None,
    *,
    theme_api: int | None = None,
    core_version: str = "",
) -> CompatReport:
    """Check one theme folder (a package or a theme placed on the server)."""
    metadata = read_metadata(folder)
    texts = []
    for path in package_files(folder):
        relative = path.relative_to(folder).as_posix()
        texts.append((relative, path.read_text(encoding="utf-8", errors="replace")))
    api = (
        theme_api
        if theme_api is not None
        else package_theme_api(folder, metadata.compatibility.theme_api)
    )
    core = core or current_core()
    return check_texts(
        texts,
        core,
        theme_api=api,
        core_version=core_version,
        settings=[*missing_settings(folder, core), *unknown_icons(folder, core)],
    )


def _judged(
    items: SelectorItems, core: CoreContract, own: frozenset[str]
) -> list[tuple[str, _Judgement]]:
    """Every class and attribute of a selector with what the contract says of it."""
    found: list[tuple[str, _Judgement]] = [
        ("." + name, judge_class(name, core, own)) for name in items.classes
    ]
    of_part = any(name == "data-part" for name, _operator, _value in items.attributes)
    classes = frozenset(items.classes)
    # Beside a class of the theme's or a plugin's an attribute is theirs too.
    alien = any(judged.verdict is None for _label, judged in found)
    for name, operator, value in items.attributes:
        if name == "data-part":
            label = f'[data-part{operator}"{value}"]' if operator else "[data-part]"
            found.append((label, judge_part(operator, value, core)))
            continue
        judgement = None if alien else judge_block_attribute(name, operator, value, core, classes)
        shell = judge_attribute(name, operator, value, core, of_part)
        # The same name on the shell (data-screen) has values of its own.
        if judgement is None or (shell is not None and shell.verdict == "contract"):
            judgement = shell
        if judgement:
            label = f'[{name}{operator}"{value}"]' if operator else f"[{name}]"
            found.append((label, judgement))
    return found


def check_texts(
    files: Iterable[tuple[str, str]],
    core: CoreContract,
    *,
    theme_api: int = LEGACY_THEME_API,
    core_version: str = "",
    settings: Iterable[CompatItem] = (),
) -> CompatReport:
    selectors: list[Selector] = []
    defined: set[str] = set()
    read: set[str] = set()
    report_files: list[CompatFile] = []
    own: set[str] = set()
    important: list[str] = []
    injections: list[str] = []
    moves: list[str] = []
    observers: list[str] = []
    queries = 0
    partial = False
    for path, text in files:
        if path.lower().endswith(".css"):
            sheet = scan_sheet(text, path, max(0, MAX_SELECTORS - len(selectors)))
            partial = partial or sheet.partial
            selectors.extend(sheet.selectors)
            defined |= sheet.defined_variables
            read |= sheet.variables
            important.extend(f"{path}:{line} {selector}" for line, selector in sheet.important)
            report_files.append(CompatFile(path=path, kind="css", selectors=len(sheet.selectors)))
        else:
            script = scan_script(text, path)
            room = max(0, MAX_SELECTORS - len(selectors))
            partial = partial or len(script.selectors) > room
            selectors.extend(script.selectors[:room])
            own |= script.strings
            queries += script.queries
            injections.extend(f"{path}:{line} {kind}" for line, kind in script.injections)
            moves.extend(f"{path}:{line}" for line in script.moves)
            observers.extend(f"{path}:{line}" for line in script.observers)
            report_files.append(CompatFile(path=path, kind="js", selectors=len(script.selectors)))
    entries: dict[str, _Entry] = {}
    others: dict[str, CompatOther] = {}
    counts = CompatCounts()
    structure: list[str] = []
    in_scripts: dict[str, str] = {}
    seen: set[tuple[str, str]] = set()
    own_names = frozenset(own)
    for selector in selectors:
        if (selector.text, selector.source) in seen:
            continue
        seen.add((selector.text, selector.source))
        items = selector_items(selector.text)
        if items.structure:
            structure.append(f"{selector.file}:{selector.line} {selector.text}")
        found = _judged(items, core, own_names)
        if selector.source == "js":
            for label, judged in found:
                if label.startswith(".") and judged.verdict not in {None, "contract"}:
                    part = f" -> {judged.replacement}" if judged.replacement else ""
                    in_scripts.setdefault(label, f"{selector.file}:{selector.line} {label}{part}")
        worst: Verdict | None = None
        for label, judgement in found:
            if judgement.verdict is None:
                other = others.setdefault(
                    label, CompatOther(name=label, origin=judgement.origin or "foreign")
                )
                other.rules += 1
                continue
            entry = entries.setdefault(label, _Entry(label, judgement, []))
            entry.rules += 1
            if len(entry.selectors) < MAX_SAMPLES and selector.text not in entry.selectors:
                entry.selectors.append(selector.text)
            if worst is None or _VERDICT_RANK[judgement.verdict] > _VERDICT_RANK[worst]:
                worst = judgement.verdict
        if worst is None:
            counts.other += 1
        else:
            setattr(counts, worst, getattr(counts, worst) + 1)
    findings: tuple[tuple[WarningKind, list[str]], ...] = (
        ("style_injection", injections),
        ("important", important),
        (
            "unknown_role",
            [f"{name} -> {role}" for name, role in _role_problems(defined, read, core)],
        ),
        ("script_core_classes", list(in_scripts.values())),
        ("node_moves", moves),
        ("mutation_observer", observers),
        ("structure", structure),
    )
    warnings = [
        CompatWarning(kind=kind, count=len(found), samples=found[:MAX_SAMPLES])
        for kind, found in findings
        if found
    ]
    unsettled = list(settings)
    counts.missing += sum(item.verdict == "missing" for item in unsettled)
    counts.absent += sum(item.verdict == "absent" for item in unsettled)
    has_code = bool(report_files)
    if counts.missing:
        level: Level = "broken"
    elif theme_api >= 2 or not has_code:
        level = "contract2"
    elif counts.unprotected:
        level = "legacy-risk"
    else:
        level = "legacy-ok"
    ordered = sorted(
        entries.values(),
        key=lambda entry: (
            -_VERDICT_RANK[entry.judgement.verdict or "contract"],
            -entry.rules,
            entry.name,
        ),
    )
    items_out = unsettled + [
        CompatItem(
            name=entry.name,
            verdict=entry.judgement.verdict or "contract",
            rules=entry.rules,
            selectors=entry.selectors,
            replacement=entry.judgement.replacement,
            since=entry.judgement.since,
            reason=entry.judgement.reason,
        )
        for entry in ordered
    ]
    return CompatReport(
        summary=CompatSummary(
            level=level,
            theme_api=theme_api,
            counts=counts,
            warnings=sum(1 for warning in warnings if warning.kind in WARNING_KINDS),
            core=core.stamp,
            core_version=core_version,
            classes_version=core.classes_version,
        ),
        files=report_files,
        items=items_out[:MAX_LISTED],
        others=sorted(others.values(), key=lambda other: (-other.rules, other.name))[:MAX_LISTED],
        warnings=warnings,
        queries=queries,
        truncated=len(items_out) > MAX_LISTED or len(others) > MAX_LISTED,
        partial=partial,
    )


# Warnings an owner should act on; the others (moves, observers, structural selectors)
# are for information.
WARNING_KINDS = frozenset({"style_injection", "important", "unknown_role", "script_core_classes"})


def _role_problems(defined: set[str], read: set[str], core: CoreContract) -> list[tuple[str, str]]:
    known = core.known.roles if core.known is not None else frozenset()
    newer = (defined | read) & (known - core.roles)
    return [
        *mistyped_roles(defined, read, core.roles | known),
        *((name, "not in this version") for name in sorted(newer)),
    ]


def compare_reports(before: CompatReport, after: CompatReport) -> CompatChange:
    """Rules that stop working at the target revision, and the level there."""
    missing_before = {item.name for item in before.items if item.verdict == "missing"}
    return CompatChange(
        level_before=before.summary.level,
        level_after=after.summary.level,
        lost=[
            item
            for item in after.items
            if item.verdict == "missing" and item.name not in missing_before
        ],
    )
