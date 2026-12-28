"""Checkout templates that come in a theme's package go to the library, marked."""

import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase

from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.services import checkout_layout_store as store
from bot.services.checkout_layout_schema import CheckoutLayoutDraft
from bot.services.checkout_layout_theme import install_theme_layouts
from bot.services.checkout_layouts import stored_draft
from bot.services.checkout_theme_files import RefusedTemplateFile
from db.checkout_layout_models import (
    CheckoutLayoutAsset,
    CheckoutLayoutRecord,
    CheckoutLayoutState,
)

BACKEND = Path(__file__).resolve().parents[2] / "backend"


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


def _command(name: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    if name == "validate":
        arguments = arguments[:1]
    return subprocess.run(
        [sys.executable, "-m", "config.theme_packages", name, *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONPATH": str(BACKEND), "PYTHONUTF8": "1"},
        check=False,
    )


class ThemeLayoutTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine("sqlite+aiosqlite://")
        async with self.engine.begin() as connection:
            for model in (CheckoutLayoutRecord, CheckoutLayoutAsset, CheckoutLayoutState):
                await connection.run_sync(model.__table__.create)
        self.factory = async_sessionmaker(self.engine, expire_on_commit=False)
        self.folder = Path(tempfile.mkdtemp())
        self.refused: list[RefusedTemplateFile] = []
        (self.folder / "checkout").mkdir()
        (self.folder / "checkout" / "glow.png").write_bytes(_png())

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    def _template(self, file: str, **layout: object) -> None:
        (self.folder / "checkout" / f"{file}.json").write_text(json.dumps(layout), encoding="utf-8")

    async def _install(self) -> list[str]:
        async with self.factory() as session:
            installed = await install_theme_layouts(session, "neon", self.folder)
            await session.commit()
        self.refused = installed.refused
        keys: list[str] = installed.keys
        return keys

    async def test_templates_come_marked_and_none_is_activated(self) -> None:
        self._template(
            "Neon Sale",
            name={"en": "Neon"},
            based_on="poster",
            picture="checkout/glow.png",
            tariffs={"pro": {"image": "checkout/glow.png"}},
        )
        self._template("broken", based_on="nothing")
        (self.folder / "checkout" / "not-a-template.json").write_text("[1]", encoding="utf-8")
        assert await self._install() == ["neon-sale"]
        async with self.factory() as session:
            record = await store.get_record(session, "neon-sale")
            assert record is not None
            assert record.origin == "theme:neon/Neon Sale"
            assert await store.get_active_key(session) is None
            sha256 = await session.scalar(select(CheckoutLayoutAsset.sha256))
        assert sha256 is not None
        url = f"/api/checkout-layouts/assets/{sha256}.png"
        assert record.layout["picture"] == url
        assert record.layout["tariffs"] == {"pro": {"image": url}}

    async def test_a_new_version_of_the_theme_updates_what_it_brought(self) -> None:
        self._template("sale", name={"en": "Sale"}, based_on="poster", density="compact")
        async with self.factory() as session:
            session.add(CheckoutLayoutRecord(key="sale", name={"en": "Mine"}, layout={}))
            await session.commit()
        [key] = await self._install()
        assert key != "sale"
        self._template("sale", name={"en": "Sale"}, based_on="poster", density="relaxed")
        assert await self._install() == [key]
        async with self.factory() as session:
            mine = await store.get_record(session, "sale")
            brought = await store.get_record(session, key)
        assert mine is not None and mine.origin is None and mine.name == {"en": "Mine"}
        assert brought is not None and brought.origin == "theme:neon/sale"
        assert store.record_layout(brought).density == "relaxed"

    async def test_a_new_version_does_not_write_over_what_the_owner_changed(self) -> None:
        self._template("sale", name={"en": "Sale"}, based_on="poster", density="compact")
        [key] = await self._install()
        async with self.factory() as session:
            record = await store.get_record(session, key)
            assert record is not None
            draft = CheckoutLayoutDraft(name={"en": "Mine"}, based_on="poster", density="relaxed")
            await store.save_record(
                session, key=key, draft=draft, stored=stored_draft(draft), record=record
            )
            await session.commit()
        [new] = await self._install()
        assert new != key
        async with self.factory() as session:
            mine = await store.get_record(session, key)
            brought = await store.get_record(session, new)
        assert mine is not None and mine.origin is None and mine.name == {"en": "Mine"}
        assert store.record_layout(mine).density == "relaxed"
        assert brought is not None and brought.origin == "theme:neon/sale"

    async def test_the_mark_of_the_longest_names_fits_its_column(self) -> None:
        self._template("s" * 60, based_on="poster")
        async with self.factory() as session:
            [key] = (await install_theme_layouts(session, "k" * 64, self.folder)).keys
            record = await store.get_record(session, key)
        assert record is not None and record.origin is not None
        # SQLite does not mind; PostgreSQL refuses the row and with it all the templates.
        limit = CheckoutLayoutRecord.__table__.c.origin.type.length
        assert record.origin == f"theme:{'k' * 64}/{'s' * 60}"
        assert len(record.origin) <= limit

    async def test_updates_match_full_theme_keys_and_original_file_names(self) -> None:
        prefix = "theme-" + "x" * 50
        first, second = prefix + "-a", prefix + "-b"
        self._template("card.dark", name={"en": "First"}, based_on="poster")
        self._template("card-dark", name={"en": "Second"}, based_on="poster")
        async with self.factory() as session:
            original = (await install_theme_layouts(session, first, self.folder)).keys
            other = (await install_theme_layouts(session, second, self.folder)).keys
            assert len(set(original + other)) == 4
            self._template("card.dark", name={"en": "Updated"}, based_on="poster")
            assert (await install_theme_layouts(session, first, self.folder)).keys == original
            records = await store.list_records(session)
            assert len(records) == 4
            assert {row.origin: row.name["en"] for row in records} == {
                f"theme:{first}/card.dark": "Updated",
                f"theme:{first}/card-dark": "Second",
                f"theme:{second}/card.dark": "First",
                f"theme:{second}/card-dark": "Second",
            }

    async def test_a_theme_without_templates_brings_none(self) -> None:
        empty = Path(tempfile.mkdtemp())
        async with self.factory() as session:
            assert await install_theme_layouts(session, "plain", empty) == ([], [])

    async def test_a_file_that_is_not_taken_is_named_with_the_reason(self) -> None:
        checkout = self.folder / "checkout"
        self._template("good", based_on="poster", picture="checkout/lost.png")
        self._template("no-base", based_on="nothing")
        self._template("bad-value", based_on="poster", density="huge")
        (checkout / "bad-json.json").write_text('{"based_on": }', encoding="utf-8")
        (checkout / "list.json").write_text("[1]", encoding="utf-8")
        (checkout / "note.png").write_bytes(b"not a picture")
        self._template("painted", based_on="poster", picture="checkout/note.png")
        assert await self._install() == ["good", "painted"]
        refused = dict(self.refused)
        assert refused == {
            "checkout/bad-json.json": "not valid JSON: line 1, column 14: Expecting value",
            "checkout/bad-value.json": refused["checkout/bad-value.json"],
            "checkout/list.json": "a template is a JSON object",
            "checkout/lost.png": "no such picture in the package",
            "checkout/no-base.json": "based_on: no such built-in template: nothing",
            "checkout/note.png": "use PNG, JPEG, WebP or SVG",
        }
        assert refused["checkout/bad-value.json"].startswith("density: Input should be")

    async def test_the_authors_command_names_the_same_files(self) -> None:
        (self.folder / "theme.json").write_text('{"key": "neon"}', encoding="utf-8")
        self._template("no-base", based_on="nothing")
        for command in ("validate", "pack"):
            done = _command(
                command, str(self.folder), "--output", str(self.folder.parent / "x.zip")
            )
            assert done.returncode == 1
            assert "checkout/no-base.json: based_on: no such built-in" in done.stdout + done.stderr
        (self.folder / "checkout" / "no-base.json").unlink()
        self._template("good", based_on="poster")
        assert _command("validate", str(self.folder)).returncode == 0
