"""Compare the public release history at two immutable image revisions."""

from __future__ import annotations

import asyncio
import re
from typing import Literal, NamedTuple

import aiohttp
from pydantic import BaseModel

from bot.middlewares.i18n import get_i18n_instance
from bot.services.core_update_themes import ThemeUpdateWarning
from bot.utils.ttl_cache import AsyncTTLCache

_PROJECT = "3252a8/remnawave-minishop"
_API = f"https://api.github.com/repos/{_PROJECT}"
_GITLAB = f"https://gitlab.com/api/v4/projects/{_PROJECT.replace('/', '%2F')}/repository"
_RAW = f"https://raw.githubusercontent.com/{_PROJECT}"
_SHA = re.compile("[0-9a-f]{40}")
_COMMIT = re.compile(
    rf"https://(?:gitlab\.com/{_PROJECT}/-|github\.com/{_PROJECT})/commit/([0-9a-f]{{40}})\b"
)
_PULL = re.compile(rf"https://github\.com/{_PROJECT}/pull/([1-9]\d*)\b")
_PR_MESSAGE = re.compile(r"\b(?:pull request|PR) #([1-9]\d*)\b", re.IGNORECASE)
_SQUASH = re.compile(r" \(#([1-9]\d*)\)$")
_CATEGORIES = ("upgrade", "added", "changed", "fixed", "performance", "docs")
# A bullet ends at a blank line before unindented text, such as the compare link of a release.
_BULLET_END = re.compile(r"\n[ \t]*\r?\n(?=\S)")
_SENTENCE_BREAK = re.compile(r"(?<=[.!?…])\s+")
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
    # Installed themes the target breaks; filled per shop, never cached here.
    themes: list[ThemeUpdateWarning] = []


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
            body = " ".join(_BULLET_END.split(block[2:], maxsplit=1)[0].split())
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


def _sentences(text: str) -> list[str]:
    sentences: list[str] = []
    start = 0
    for boundary in _SENTENCE_BREAK.finditer(text):
        first = text[boundary.end() : boundary.end() + 1]
        if first.isupper() or first.isdigit() or first in '«"([':
            sentences.append(text[start : boundary.start()])
            start = boundary.end()
    sentences.append(text[start:])
    return sentences


def _addition(entry: UpdateEntry, previous: list[tuple[set[str], set[str]]]) -> str:
    """Keep only the sentences a later commit appended to an existing bullet."""
    sentences = _sentences(entry.text)
    known: set[str] = set()
    current = set(sentences)
    for parts, revisions in previous:
        shared = len(parts & current)
        if shared == len(current):
            return ""  # A shortened bullet, even if most of it was removed.
        if shared and (not revisions.isdisjoint(entry.revisions) or 2 * shared >= len(parts)):
            known |= parts
    return " ".join(sentence for sentence in sentences if sentence not in known)


def compare_entries(
    before: str, after: str, commits: list[UpdateCommit], *, complete: bool
) -> list[UpdateEntry]:
    # Moving dev bullets into a release, rewrapping a paragraph or adding its
    # attribution in the next commit must not announce the same change again.
    original = _entries(before)
    seen = {entry.text for entry in original}
    previous = [(set(_sentences(old.text)), set(old.revisions)) for old in original]
    by_revision = {commit.revision: commit.pull for commit in commits}
    result = []
    for entry in _entries(after):
        if entry.text in seen:
            continue
        seen.add(entry.text)
        # A fix that extends the description of a merged feature announces the
        # extension, not the whole feature again.
        entry.text = _addition(entry, previous)
        if not entry.text:
            continue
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


class _Commit(NamedTuple):
    revision: str
    message: str
    parents: list[str]


async def _sequence(session: aiohttp.ClientSession, revision: str) -> int:
    async with session.get(f"{_GITLAB}/commits/{revision}/sequence") as response:
        return int((await response.json())["count"])


async def _gitlab_history(
    session: aiohttp.ClientSession, base: str, target: str
) -> tuple[UpdateChanges, list[_Commit]]:
    # Read the commit range without generating file diffs on either forge.
    async with session.get(f"{_GITLAB}/merge_base", params={"refs[]": [base, target]}) as response:
        ancestor = (await response.json())["id"]
    if not _SHA.fullmatch(ancestor):
        raise ValueError("Unexpected merge base")
    resolved = ancestor
    if not ancestor.startswith(base):
        async with session.get(f"{_GITLAB}/commits/{base}") as response:
            resolved = (await response.json())["id"]
    if not _SHA.fullmatch(resolved) or not resolved.startswith(base):
        raise ValueError("Unexpected base revision")
    changes = UpdateChanges(
        base=resolved, target=target, status="ahead", entries=None, commits=[], total=0
    )
    if target == resolved:
        changes.status = "identical"
    elif ancestor == target:
        changes.status = "behind"
    elif ancestor != resolved:
        changes.status = "diverged"
    if changes.status != "ahead":
        return changes, []

    history: list[_Commit] = []
    for page in range(1, 4):
        params: dict[str, str | int] = {
            "ref_name": f"{resolved}..{target}",
            "order": "topo",
            "per_page": 100,
            "page": page,
        }
        async with session.get(f"{_GITLAB}/commits", params=params) as response:
            items = await response.json()
        history.extend(_Commit(c["id"], c["message"], c["parent_ids"]) for c in items)
        if len(items) < 100:
            changes.total = len(history)
            break
    else:
        # GitLab omits the total on commit lists. Subtract reachable counts only
        # after verifying that the installed revision is an ancestor.
        start, end = await asyncio.gather(_sequence(session, resolved), _sequence(session, target))
        changes.total = end - start
        if changes.total < len(history):
            raise ValueError("Inconsistent commit count")
    return changes, history[:250]


async def _history(
    session: aiohttp.ClientSession, base: str, target: str
) -> tuple[UpdateChanges, list[_Commit]]:
    try:
        async with session.get(f"{_API}/compare/{base}...{target}") as response:
            data = await response.json()
    except (aiohttp.ClientError, TimeoutError):
        # GitHub can return 422 when computing a large diff takes too long.
        return await _gitlab_history(session, base, target)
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
    # Without pagination GitHub returns the most recent 250 commits, oldest first.
    return changes, [
        _Commit(c["sha"], c["commit"]["message"], [p["sha"] for p in c["parents"]])
        for c in reversed(data["commits"])
    ]


async def _read_changes(base: str, target: str) -> UpdateChanges:
    async with aiohttp.ClientSession(
        raise_for_status=True, timeout=aiohttp.ClientTimeout(total=5)
    ) as session:
        changes, history = await _history(session, base, target)
        if changes.status != "ahead":
            return changes
        if not history or history[0].revision != target:
            raise ValueError("Unexpected target revision")
        pending: dict[str, int] = {}
        mainline = {target}
        needs_pulls = False
        for revision, message, parents in history:
            if not _SHA.fullmatch(revision):
                raise ValueError("Unexpected commit")
            title = message.partition("\n")[0]
            match = _PR_MESSAGE.search(message) or _PULL.search(message) or _SQUASH.search(title)
            if revision in mainline:
                mainline.update(parents[:1])
            pull = int(match[1]) if match else None
            if not pull and len(parents) > 1:
                needs_pulls = True
            changes.commits.append(UpdateCommit(revision=revision, title=title[:300], pull=pull))
        async with asyncio.TaskGroup() as group:
            versions = group.create_task(_snapshots(session, changes.base, target))
            merges = group.create_task(_merged_pulls(session)) if needs_pulls else None
        merged = merges.result() if merges else {}
        for item, commit in zip(history, changes.commits, strict=True):
            commit.pull = merged.get(commit.revision) or commit.pull or pending.get(commit.revision)
            # Follow the topic branch back to its fork, without labelling the base.
            if commit.pull:
                for parent in item.parents:
                    if parent not in mainline:
                        pending[parent] = commit.pull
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
