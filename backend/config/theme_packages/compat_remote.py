"""The theme contract of another revision of the core, read from the forges.

The updater checks installed themes against the contract of the version it is
about to install, and authors can check a package against any version
(``python -m config.theme_packages check --core <revision>``). The files are
read at the revision from GitHub, or from GitLab when GitHub does not answer,
the way the release history of the updater is read.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from urllib.parse import quote

import aiohttp

from .compat import CONTRACT_FILE, CORE_CLASSES_FILE, LEGACY_FILE, CoreContract

PROJECT = "3252a8/remnawave-minishop"
CONTRACT_PATH = "backend/config/theme_packages/contract"
_RAW = f"https://raw.githubusercontent.com/{PROJECT}"
_GITLAB = f"https://gitlab.com/api/v4/projects/{PROJECT.replace('/', '%2F')}/repository/files"
REVISION = re.compile(r"[0-9A-Za-z][0-9A-Za-z._/+-]{0,99}")
TIMEOUT = 5


class ContractUnavailable(Exception):
    """The forges did not answer; unlike a revision without the contract."""


def valid_revision(revision: str) -> bool:
    return bool(REVISION.fullmatch(revision)) and ".." not in revision


async def _read(session: aiohttp.ClientSession, url: str) -> str | None:
    async with session.get(url) as response:
        if response.status == 404:
            return None
        response.raise_for_status()
        return await response.text(encoding="utf-8")


async def _snapshot(
    session: aiohttp.ClientSession, revision: str, urls: Mapping[str, str]
) -> dict[str, str] | None:
    texts: dict[str, str] = {}
    for name, url in urls.items():
        text = await _read(session, url)
        if text is None:
            if name == CORE_CLASSES_FILE:
                continue  # Revisions between the contract and the class index.
            return None
        texts[name] = text
    return texts


def _urls(revision: str) -> tuple[dict[str, str], dict[str, str]]:
    names = (CONTRACT_FILE, LEGACY_FILE, CORE_CLASSES_FILE)
    github = {name: f"{_RAW}/{revision}/{CONTRACT_PATH}/{name}" for name in names}
    gitlab = {
        name: f"{_GITLAB}/{quote(f'{CONTRACT_PATH}/{name}', safe='')}/raw?ref={quote(revision)}"
        for name in names
    }
    return github, gitlab


async def fetch_contract_texts(revision: str) -> dict[str, str] | None:
    """The contract files at ``revision``; ``None`` when that revision has none."""
    if not valid_revision(revision):
        raise ValueError("invalid_revision")
    github, gitlab = _urls(revision)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=TIMEOUT)) as session:
        for urls in (github, gitlab):
            try:
                return await _snapshot(session, revision, urls)
            except (aiohttp.ClientError, TimeoutError):
                continue
    raise ContractUnavailable(revision)


async def revision_exists(revision: str) -> bool:
    """Whether MiniShop has such a version: every one has a README."""
    if not valid_revision(revision):
        return False
    urls = (
        f"{_RAW}/{revision}/README.md",
        f"{_GITLAB}/README.md/raw?ref={quote(revision)}",
    )
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=TIMEOUT)) as session:
        for url in urls:
            try:
                return await _read(session, url) is not None
            except (aiohttp.ClientError, TimeoutError):
                continue
    raise ContractUnavailable(revision)


async def fetch_contract(revision: str) -> CoreContract | None:
    texts = await fetch_contract_texts(revision)
    return CoreContract.from_texts(texts) if texts else None
