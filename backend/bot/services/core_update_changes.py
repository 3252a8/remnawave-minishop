"""Compare the public release history at two immutable image revisions."""

from __future__ import annotations

import asyncio
import re
from typing import Literal

import aiohttp
from pydantic import BaseModel

from bot.middlewares.i18n import get_i18n_instance
from bot.utils.ttl_cache import AsyncTTLCache

_PROJECT = "3252a8/remnawave-minishop"
_API = f"https://api.github.com/repos/{_PROJECT}"
_RAW = f"https://raw.githubusercontent.com/{_PROJECT}"
_SHA = re.compile("[0-9a-f]{40}")
_COMMIT = re.compile(
    rf"https://(?:gitlab\.com/{_PROJECT}/-|github\.com/{_PROJECT})/commit/([0-9a-f]{{40}})\b"
)
_PULL = re.compile(rf"https://github\.com/{_PROJECT}/pull/([1-9]\d*)\b")
_PR_MESSAGE = re.compile(r"\b(?:pull request|PR) #([1-9]\d*)\b", re.IGNORECASE)
_SQUASH = re.compile(r" \(#([1-9]\d*)\)$")
_CATEGORIES = ("upgrade", "added", "changed", "fixed", "performance", "docs")
_cache = AsyncTTLCache(ttl_seconds=1800, max_entries=16, load_timeout=15)


class UpdateCommit(BaseModel):
    revision: str
    title: str
    pull: int | None


class UpdateEntry(BaseModel):
    category: str
    text: str
    revisions: list[str]
    pulls: list[int]


class UpdateChanges(BaseModel):
    base: str
    target: str
    status: Literal["ahead", "behind", "identical", "diverged"]
    entries: list[UpdateEntry] | None
    commits: list[UpdateCommit]
    total: int


def _entries(markdown: str) -> list[UpdateEntry]:
    """Parse the maintained headings and bullets. Never forward markup or remote URLs."""
    # The canonical headings are Russian even when the administrator has
    # selected a different language or customized the UI translations.
    source = get_i18n_instance().base_locales_data["ru"]
    headings = {source[f"admin_core_update_changes_{key}"]: key for key in _CATEGORIES}
    category = ""
    result: list[UpdateEntry] = []
    for block in re.split(r"(?m)(?=^#{2,3} |^[-*] )", markdown):
        if block.startswith("## "):
            category = ""
        elif block.startswith("### "):
            category = block.splitlines()[0][4:].strip()
        elif block.startswith(("- ", "* ")):
            body = " ".join(block[2:].split())
            revisions = list(dict.fromkeys(_COMMIT.findall(body)))
            pulls = sorted({int(number) for number in _PULL.findall(body)})
            body = re.sub(r"\[([^\]]*)\]\(([^)]+)\)", _link_text, body)
            body = re.sub(r"https?://\S+", "", body)
            body = body.replace("**", "").replace("`", "")
            body = re.sub(r"\([\s,·]*\)", "", body)
            text = " ".join(body.strip(" ,·").split())
            if text:
                result.append(
                    UpdateEntry(
                        category=headings.get(category, "changed"),
                        text=text,
                        revisions=revisions,
                        pulls=pulls,
                    )
                )
    return result


def _link_text(match: re.Match[str]) -> str:
    if _COMMIT.fullmatch(match[2]) or _PULL.fullmatch(match[2]):
        return ""
    return match[1]


def compare_entries(
    before: str, after: str, commits: list[UpdateCommit], *, complete: bool
) -> list[UpdateEntry]:
    # Moving dev bullets into a release, rewrapping a paragraph or adding its
    # attribution in the next commit must not announce the same change again.
    seen = {entry.text for entry in _entries(before)}
    by_revision = {commit.revision: commit.pull for commit in commits}
    result = []
    for entry in _entries(after):
        if entry.text in seen:
            continue
        seen.add(entry.text)
        if complete:
            entry.revisions = [sha for sha in entry.revisions if sha in by_revision]
        entry.pulls = sorted(
            set(entry.pulls) | {pr for sha in entry.revisions if (pr := by_revision.get(sha))}
        )
        result.append(entry)
    return result


async def _snapshot(session: aiohttp.ClientSession, revision: str) -> str:
    async with session.get(f"{_RAW}/{revision}/CHANGELOG.md") as response:
        markdown = await response.text(encoding="utf-8")
    if not markdown.startswith("# ") or "\n## " not in markdown:
        raise ValueError("Missing release history")
    return markdown


async def _merged_pulls(session: aiohttp.ClientSession) -> dict[str, int]:
    # One bounded lookup for merges without a PR reference, never one call per commit.
    try:
        async with session.get(
            f"{_API}/pulls",
            params={"state": "closed", "sort": "updated", "direction": "desc", "per_page": 30},
        ) as response:
            return {
                item["merge_commit_sha"]: int(item["number"])
                for item in await response.json()
                if item["merged_at"]
            }
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError):
        return {}


async def _read_changes(base: str, target: str) -> UpdateChanges:
    async with aiohttp.ClientSession(
        raise_for_status=True, timeout=aiohttp.ClientTimeout(total=5)
    ) as session:
        async with session.get(f"{_API}/compare/{base}...{target}") as response:
            data = await response.json()
        resolved = data["base_commit"]["sha"]
        if not _SHA.fullmatch(resolved) or not resolved.startswith(base):
            raise ValueError("Unexpected base revision")
        changes = UpdateChanges(
            base=resolved,
            target=target,
            status=data["status"],
            entries=None,
            commits=[],
            total=data["total_commits"],
        )
        if changes.status != "ahead":
            return changes
        # Without pagination GitHub returns the most recent 250 commits, oldest first.
        history = data["commits"]
        if not history or history[-1]["sha"] != target:
            raise ValueError("Unexpected target revision")
        pending: dict[str, int] = {}
        mainline = {target}
        needs_pulls = False
        for item in reversed(history):
            revision = item["sha"]
            if not _SHA.fullmatch(revision):
                raise ValueError("Unexpected commit")
            message = item["commit"]["message"]
            title = message.partition("\n")[0]
            match = _PR_MESSAGE.search(message) or _PULL.search(message) or _SQUASH.search(title)
            parents = [parent["sha"] for parent in item["parents"]]
            if revision in mainline:
                mainline.update(parents[:1])
            pull = int(match[1]) if match else None
            if not pull and len(parents) > 1:
                needs_pulls = True
            changes.commits.append(UpdateCommit(revision=revision, title=title[:300], pull=pull))
        async with asyncio.TaskGroup() as group:
            versions = group.create_task(_snapshots(session, resolved, target))
            merges = group.create_task(_merged_pulls(session)) if needs_pulls else None
        merged = merges.result() if merges else {}
        for item, commit in zip(reversed(history), changes.commits, strict=True):
            commit.pull = merged.get(commit.revision) or commit.pull or pending.get(commit.revision)
            # Follow the topic branch back to its fork, without labelling the base.
            if commit.pull:
                for parent in item["parents"]:
                    if parent["sha"] not in mainline:
                        pending[parent["sha"]] = commit.pull
        if snapshots := versions.result():
            before, after = snapshots
            changes.entries = compare_entries(
                before, after, changes.commits, complete=changes.total == len(history)
            )
        return changes


async def _snapshots(
    session: aiohttp.ClientSession, base: str, target: str
) -> tuple[str, str] | None:
    try:
        before, after = await asyncio.gather(_snapshot(session, base), _snapshot(session, target))
        return before, after
    except (aiohttp.ClientError, TimeoutError, ValueError):
        # A missing historical file must not hide a verified commit range.
        return None


async def update_changes(base: str, target: str) -> UpdateChanges | None:
    if not re.fullmatch("[0-9a-f]{7,40}", base) or not _SHA.fullmatch(target):
        return None
    try:
        value = await _cache.get_or_load(f"{base}:{target}", lambda: _read_changes(base, target))
        return value if isinstance(value, UpdateChanges) else None
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError, AttributeError):
        return None
