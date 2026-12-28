"""The theme editor's demo answers as the server does.

The demo of the documentation has no backend: ``frontend/src/lib/webapp/mockApi`` answers
for it, and the e2e run on those answers. A field the server sends otherwise (``null``
where the demo has nothing) is a defect no e2e sees. So the look of the server's own
answers to one walk through the editor is written down here, and
``mockApi/themeAnswers.test.ts`` holds the demo's answers to the same walk against it.

Regenerate: ``THEME_ANSWERS_WRITE=1 python -m pytest tests/contracts/test_theme_demo_answers.py``.
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import zipfile
from pathlib import Path
from typing import Any

import pytest
from aiohttp import FormData

from tests.unit.test_theme_builder_api import ADMIN, client_context

OUTPUT = Path(__file__).parents[2] / "frontend/src/lib/webapp/mockApi/themeAnswers.generated.json"
# The walk: the same requests are in themeAnswers.test.ts.
SETTINGS = {"based_on": "dark", "name": "Night", "style": {"spacing": {"inner": 3}}}
PACKAGE = {
    "aurora/theme.json": {"key": "aurora", "names": {"en": "Aurora"}},
    "aurora/builder.json": {"based_on": "dark", "name": "Aurora"},
    "aurora/theme-package.json": {
        "schema_version": 1,
        "version": "1.0.0",
        "description": {"en": "Lights"},
        "compatibility": {"theme_api": 2},
    },
}
# Told by the theme and not by the answer: only that they are there.
OPEN = {"tokens", "variants", "names", "looks", "layout", "description", "catalog"}
OPEN |= {"metadata", "theme"}


def look(value: Any, name: str = "") -> Any:
    """The type of every field; the settings of a theme as they are."""
    if name == "builder":
        return value
    if isinstance(value, dict):
        if name in OPEN:
            return "object"
        return {key: look(item, key) for key, item in sorted(value.items())}
    if isinstance(value, list):
        return [look(value[0])] if value else []
    return {bool: "boolean", int: "number", float: "number", str: "string"}.get(type(value), "null")


async def _walk(client: Any) -> dict[str, Any]:
    async def ask(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        answer = await client.request(method, f"/api/admin/themes{path}", headers=ADMIN, **kwargs)
        body: dict[str, Any] = await answer.json()
        assert answer.status == 200, (path, body)
        return body

    said: dict[str, Any] = {}
    said["builtin"] = await ask("GET", "/builder/ascii")
    said["created"] = await ask(
        "POST", "/builder", json={"based_on": "dark", "name": "Night", "expected_generation": 0}
    )
    said["opened"] = await ask("GET", "/builder/night")
    said["draft"] = await ask("PUT", "/builder/night/draft", json={"builder": SETTINGS})
    said["opened with a draft"] = await ask("GET", "/builder/night")
    generation = said["opened"]["generation"]
    said["saved"] = await ask(
        "PUT",
        "/builder/night",
        json={"builder": SETTINGS, "custom_css": "p {}", "expected_generation": generation},
    )
    said["opened again"] = await ask("GET", "/builder/night")
    said["report"] = await ask("GET", "/library/ascii/compat")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        for name, content in PACKAGE.items():
            package.writestr(name, json.dumps(content))
    form = FormData()
    form.add_field("file", archive.getvalue(), filename="aurora.zip")
    said["imported"] = await ask("POST", "/imports", data=form)
    operation = said["imported"]["operation"]["id"]
    library = await ask("GET", "/library")
    said["installed"] = await ask(
        "POST",
        f"/imports/{operation}/install",
        json={
            "choices": [{"key": "aurora"}],
            "expected_generation": library["generation"],
            "idempotency_key": operation,
        },
    )
    library = await ask("GET", "/library")
    for item in library.pop("installations"):
        said[f"library: {item['key']}"] = item
    said["library"] = library
    said["themes"] = await ask("GET", "")
    return said


def test_the_servers_answers_are_written_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> dict[str, Any]:
        async with client_context(tmp_path, monkeypatch) as (client, _refreshes):
            return await _walk(client)

    said = {name: look(answer) for name, answer in asyncio.run(scenario()).items()}
    text = json.dumps(said, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if os.environ.get("THEME_ANSWERS_WRITE"):
        OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    assert json.loads(OUTPUT.read_text(encoding="utf-8")) == said, "Regenerate it (see above)"


def test_a_new_theme_says_only_what_differs_from_its_base() -> None:
    opened = json.loads(OUTPUT.read_text(encoding="utf-8"))["opened"]
    assert opened["builder"] == {
        "schema_version": 1,
        "theme_api": 2,
        "based_on": "dark",
        "name": "Night",
    }
