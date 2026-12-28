import asyncio
from typing import Any

import pytest
from pydantic import BaseModel, Field, ValidationError

from bot.services.builder_common.active_cache import ActiveCache
from bot.services.builder_common.diff import merge_fields, without_identity
from bot.services.builder_common.errors import BuilderError, validation_place
from bot.services.builder_common.keys import slugify_key, transliterate, unique_key
from bot.services.builder_common.lenient import drop_invalid, existing_path


class _Look(BaseModel):
    key: str
    name: str = ""
    shape: dict[str, int] | None = None
    tags: list[str] = Field(default_factory=list, max_length=2)


def test_merge_fields_merges_named_objects_and_replaces_the_rest() -> None:
    base = {"shape": {"card": 12, "tile": 8}, "tags": ["a"], "name": "base"}
    draft = {"shape": {"tile": 4}, "tags": ["b"], "name": None}
    merged = merge_fields(base, draft, ("shape",))
    assert merged == {"shape": {"card": 12, "tile": 4}, "tags": ["b"], "name": "base"}
    assert base["shape"] == {"card": 12, "tile": 8}


def test_without_identity_keeps_only_what_the_draft_says() -> None:
    look = _Look(key="mine", name="Mine", tags=["x"])
    assert without_identity(look, ("key", "name")) == {"tags": ["x"]}


def test_validation_place_drops_pydantic_tags() -> None:
    with pytest.raises(ValidationError) as caught:
        _Look.model_validate({"key": "k", "shape": {"card": "round"}})
    path, message = validation_place(caught.value, "style")
    assert path == "style.shape.card"
    assert message
    error = BuilderError(path, message)
    assert (error.path, str(error)) == (path, message)


def test_unique_key_numbers_taken_and_reserved_keys() -> None:
    taken = {"winter", "winter-2"}
    assert slugify_key("  My Shop: Winter!  ", 40) == "my-shop-winter"
    common: dict[str, Any] = {"reserved": {"new"}, "limit": 10, "fallback": "theme"}
    assert unique_key(["Winter"], taken.__contains__, **common) == "winter-3"
    assert unique_key(["New"], taken.__contains__, **common) == "new-2"
    assert unique_key(["Зима"], taken.__contains__, **common) == "theme"
    assert unique_key(["x" * 20], lambda _key: False, **common) == "x" * 10
    assert unique_key(["a"], lambda _key: True, **common) is None


def test_a_name_in_cyrillic_gives_a_key_one_can_read() -> None:
    assert slugify_key(transliterate("Вечерний тариф"), 64) == "vecherniy-tarif"
    assert slugify_key(transliterate("Щедрый объём, съёмка"), 64) == "shchedryy-obem-semka"
    assert transliterate("My Theme 2") == "my theme 2"


def test_drop_invalid_keeps_what_is_understood() -> None:
    data: dict[str, Any] = {"key": "k", "shape": {"card": "round", "tile": 4}, "tags": list("abc")}
    with pytest.raises(ValidationError) as caught:
        _Look.model_validate(data)
    assert existing_path(data, ("shape", "card", "int")) == ("shape", "card")
    seen: list[tuple[Any, ...]] = []

    def refine(_value: Any, _error: Any, path: tuple[Any, ...]) -> tuple[Any, ...]:
        seen.append(path)
        return path

    assert drop_invalid(data, caught.value, refine)
    assert data == {"key": "k", "shape": {"tile": 4}, "tags": ["a", "b"]}
    assert seen == [("shape", "card")]
    assert _Look.model_validate(data).shape == {"tile": 4}


def test_active_cache_refreshes_after_ttl_and_drops_a_raced_answer() -> None:
    async def run() -> None:
        cache = ActiveCache("theme", ttl=60, retry_after_failure=60)
        calls = 0

        async def fetch() -> dict[str, Any] | None:
            nonlocal calls
            calls += 1
            if calls == 2:
                cache.invalidate()  # a write while this refresh runs
            return {"call": calls}

        assert await cache.load(fetch) == {"call": 1}
        assert await cache.load(fetch) == {"call": 1}
        cache.invalidate()
        assert await cache.load(fetch) is None
        assert await cache.load(fetch) == {"call": 3}

        async def broken() -> dict[str, Any] | None:
            raise RuntimeError("database is away")

        cache.invalidate()
        assert await cache.load(broken) is None
        assert await cache.load(fetch) is None
        assert calls == 3

    asyncio.run(run())
