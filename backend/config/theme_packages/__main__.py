"""Author tooling: python -m config.theme_packages validate|inspect|pack|fork|check."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

from .archive import IGNORED, deterministic_zip, extract_archive, inspect_collection
from .compat import CONTRACT_FILES, CompatReport, CoreContract, check_folder, current_core
from .models import MAX_ARCHIVE, Candidate, ExportRequest, PackageError
from .operations import export_themes
from .paths import atomic_bytes


def migrate_package(arguments: argparse.Namespace, root: Path) -> int:
    from config.webapp_themes_store import default_webapp_theme_descriptors

    from .migrate import plan_folder, write_folder

    source = opened(arguments.source, root)
    candidates = inspect_collection(source)
    if len(candidates) != 1:
        keys = ", ".join(item.key or item.path for item in candidates)
        raise PackageError("one_theme_required", f"the package has several themes: {keys}")
    [candidate] = candidates
    if candidate.error or candidate.theme is None:
        raise PackageError(candidate.error or "invalid_theme_manifest", candidate.detail)
    folder = source / candidate.path
    plan = plan_folder(folder, candidate.theme, candidate.metadata)
    keys_of = (candidate.theme.key, arguments.new_key)
    write_folder(plan, folder, arguments.output, keys_of, default_webapp_theme_descriptors())
    if arguments.report:
        arguments.report.write_text(plan.report.model_dump_json(indent=2), encoding="utf-8")
    print(arguments.output)
    return 0


def opened(path: Path, root: Path) -> Path:
    """The package given as a folder or a ZIP, in ``root`` as the shop unpacks it: without
    the files of Git and of the archivers."""
    source = path.resolve()
    if not source.exists():
        raise PackageError("package_not_found", str(path))
    if not source.is_file():
        left_out = shutil.ignore_patterns(*IGNORED)
        shutil.copytree(source, root / "files", symlinks=True, ignore=left_out)
        return root / "files"
    if source.stat().st_size > MAX_ARCHIVE:
        raise PackageError("archive_too_large")
    extract_archive(source.read_bytes(), root / "files")
    return root / "files"


def template_problems(folder: Path) -> list[str]:
    """What the shop would leave out of ``checkout/`` of a theme: the file and the reason."""
    from bot.services.checkout_theme_files import read_theme_templates

    return [f"{file}: {reason}" for file, reason in read_theme_templates(folder).refused]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "inspect", "pack"):
        command = commands.add_parser(name)
        command.add_argument("source", type=Path)
        if name == "pack":
            command.add_argument("--output", type=Path, required=True)
        else:
            command.add_argument("--json", action="store_true")
    checker = commands.add_parser(
        "check", help="check a package against the theme contract and the class freeze"
    )
    checker.add_argument("source", type=Path)
    checker.add_argument(
        "--core",
        default="",
        help="revision or tag of MiniShop, or a folder (or file) of its theme contract",
    )
    checker.add_argument("--json", action="store_true")
    migrate = commands.add_parser(
        "migrate", help="move a theme of the older format into a package of the editor"
    )
    migrate.add_argument("source", type=Path, help="the folder or the ZIP of the theme")
    migrate.add_argument("--new-key", required=True)
    migrate.add_argument("--output", type=Path, required=True, help="a new folder")
    migrate.add_argument("--report", type=Path, help="where to write the report (JSON)")
    fork = commands.add_parser("fork")
    fork.add_argument("source", type=Path, help="Directory containing theme folders")
    fork.add_argument("key")
    fork.add_argument("--new-key", required=True)
    fork.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="minishop-themes-") as temp:
            root = Path(temp)
            if arguments.command == "migrate":
                return migrate_package(arguments, root)
            if arguments.command == "fork":
                source = arguments.source.resolve()
                source_theme = source / arguments.key
                if not source_theme.resolve().is_relative_to(source):
                    raise PackageError("unsafe_path")
                shutil.copytree(source_theme, root / arguments.key)
                result = export_themes(
                    root,
                    ExportRequest(
                        keys=[arguments.key],
                        new_key=arguments.new_key,
                    ),
                )
                check = root / "_check"
                extract_archive(result, check)
                candidates = inspect_collection(check)
                if any(item.error for item in candidates):
                    raise PackageError(
                        "invalid_fork", "; ".join(item.detail for item in candidates)
                    )
                atomic_bytes(arguments.output, result)
                print(arguments.output)
                return 0
            source = opened(arguments.source, root)
            candidates = inspect_collection(source)
            templates = {item.path: template_problems(source / item.path) for item in candidates}
            refused = [problem for problems in templates.values() for problem in problems]
            if arguments.command == "check":
                return check_candidates(source, candidates, arguments.core, arguments.json)
            if arguments.command == "pack":
                if any(item.error for item in candidates):
                    raise PackageError(
                        "invalid_package", "; ".join(item.detail for item in candidates)
                    )
                if refused:
                    raise PackageError("invalid_checkout_template", "; ".join(refused))
                output: dict[str, bytes] = {}
                for candidate in candidates:
                    folder = source / candidate.path
                    for file in folder.rglob("*"):
                        if file.is_file():
                            output[candidate.key + "/" + file.relative_to(folder).as_posix()] = (
                                file.read_bytes()
                            )
                output["minishop-themes.json"] = json.dumps(
                    {
                        "schema_version": 1,
                        "themes": [{"path": item.key} for item in candidates],
                    },
                    indent=2,
                ).encode()
                archive = deterministic_zip(output)
                if len(archive) > MAX_ARCHIVE:
                    raise PackageError("archive_too_large")
                atomic_bytes(arguments.output, archive)
                print(arguments.output)
            elif arguments.json:
                print(
                    json.dumps(
                        [
                            {**item.model_dump(mode="json"), "checkout": templates[item.path]}
                            for item in candidates
                        ],
                        ensure_ascii=False,
                        indent=2,
                    )
                )
            else:
                for candidate in candidates:
                    print(
                        f"{candidate.key or candidate.path}: {candidate.error or 'OK'} "
                        f"({candidate.files} files, {candidate.size} bytes) {candidate.detail}"
                    )
                    for problem in templates[candidate.path]:
                        print(f"  checkout template not taken: {problem}")
                    for warning in candidate.warnings:
                        print(f"  warning: {WARNINGS.get(warning, warning)}")
            return int(any(item.error for item in candidates) or bool(refused))
    except (PackageError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


WARNINGS = {
    "legacy_package": "no theme-package.json: add the version, the author and the license",
    "settings_overridden": (
        "theme.json sets these values too and wins over builder.json: remove them from theme.json"
    ),
}


def load_core(value: str, theme_api: int = 1) -> CoreContract:
    if not value:
        return current_core()
    path = Path(value)
    if path.exists():
        folder = path if path.is_dir() else path.parent
        if not (folder / CONTRACT_FILES[0]).is_file():
            raise PackageError("contract_not_found", str(folder))
        return CoreContract.from_directory(folder).after(current_core())
    from .compat_remote import (
        ContractUnavailable,
        fetch_contract,
        revision_exists,
        valid_revision,
    )

    if not valid_revision(value):
        raise PackageError("revision_not_found", f"{value} is not a version of MiniShop")
    try:
        core = asyncio.run(fetch_contract(value))
        if core is None and not asyncio.run(revision_exists(value)):
            raise PackageError(
                "revision_not_found",
                f"MiniShop has no version {value}: give a tag (v3.10.0), a branch or a commit",
            )
    except ContractUnavailable as exc:
        raise PackageError(
            "contract_unavailable", f"GitHub and GitLab do not answer about {value}"
        ) from exc
    if core is None:
        outcome = (
            "a shop of that version does not install a theme with theme_api 2"
            if theme_api >= 2
            else "a theme with theme_api 1 installs there, but its CSS cannot be checked"
        )
        raise PackageError(
            "contract_not_found", f"{value} has no theme contract, it is older: {outcome}"
        )
    return core.after(current_core())


def check_candidates(
    source: Path, candidates: list[Candidate], core_value: str, as_json: bool
) -> int:
    broken = [item for item in candidates if item.error]
    if broken:
        raise PackageError(broken[0].error, f"{broken[0].key}: {broken[0].detail}")
    apis = [item.metadata.compatibility.theme_api for item in candidates]
    core = load_core(core_value, max(apis))
    reports: list[tuple[str, CompatReport]] = []
    for candidate in candidates:
        folder = source if candidate.path == "." else source / candidate.path
        reports.append(
            (candidate.key or candidate.path, check_folder(folder, core, core_version=core_value))
        )
    if as_json:
        print(
            json.dumps(
                [{"key": key, **report.model_dump(mode="json")} for key, report in reports],
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for key, report in reports:
            print_report(key, report)
    return int(any(has_mistakes(report) for _key, report in reports))


def has_mistakes(report: CompatReport) -> bool:
    """Rules that stopped working, and words of the contract that are not in it. A class the
    core never had may be there for another shop: it is only listed."""
    return report.summary.level == "broken" or any(
        item.verdict == "absent" and not item.name.startswith(".") for item in report.items
    )


def print_report(key: str, report: CompatReport) -> None:
    summary = report.summary
    counts = summary.counts
    print(
        f"{key}: {summary.level} (theme_api {summary.theme_api}) - rules: "
        f"{counts.contract} contract, {counts.protected} protected, "
        f"{counts.unprotected} unprotected, {counts.missing} missing, "
        f"{counts.absent} never in the core, {counts.other} other"
    )
    if summary.classes_version and summary.classes_version != summary.core_version:
        print(f"  the core's classes are those of {summary.classes_version}")
    if report.partial:
        print("  only a part is checked: too many rules or nested blocks")
    titles = {"missing": "missing", "absent": "never in the core", "unprotected": "unprotected"}
    for verdict, title in titles.items():
        items = [item for item in report.items if item.verdict == verdict]
        if items:
            print(f"  {title}:")
            for item in items:
                note = f" -> {item.replacement}" if item.replacement else ""
                if item.since:
                    note += f" (removed in {item.since}{': ' + item.reason if item.reason else ''})"
                elif item.reason:
                    note += f" (the contract has: {item.reason})"
                print(f"    {item.name} [{item.rules}]{note}: {item.selectors[0]}")
    protected = [item.name for item in report.items if item.verdict == "protected"]
    if protected:
        print(f"  protected: {', '.join(protected)}")
    for warning in report.warnings:
        print(f"  {warning.kind}: {warning.count}" + "".join(f"\n    {s}" for s in warning.samples))


if __name__ == "__main__":
    raise SystemExit(main())
