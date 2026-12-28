"""The running Mini App of a shop gets every setting the demo and the editor's preview draw.

The preview compiles ``builder.json`` in the browser; a customer has only what the server
answers: ``builder.json`` compiled, read back leniently (``WebappTheme``) and sent as
``public_theme_payload``. A value lost on that way looks right in the demo and in the editor
and is missing in the shop. Every value ``visibleEffects.json`` tries goes that way here.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.webapp_themes_config import public_theme_payload
from config.webapp_themes_models import WebappTheme

REGISTRY = json.loads(
    (Path(__file__).resolve().parents[2] / "frontend/src/lib/theme/visibleEffects.json").read_text(
        encoding="utf-8"
    )
)["fields"]
# The demo keeps its uploads in the browser as `data:`; a shop has the media library.
MEDIA = "/api/checkout-layouts/assets/" + "a" * 64


def _shop_address(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _shop_address(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_shop_address(item) for item in value]
    if isinstance(value, str) and value.startswith("data:"):
        return MEDIA + (".woff2" if value.startswith("data:font/") else ".svg")
    return value


def _put(builder: dict[str, Any], path: str, value: Any) -> None:
    """``path`` as in the registry; ``name[]`` is the first item of a list."""
    node: Any = builder
    keys: list[str | int] = []
    for name in path.split("."):
        keys += [name.removesuffix("[]"), 0] if name.endswith("[]") else [name]
    for key, following in pairwise(keys):
        empty: Any = [] if following == 0 else {}
        if key == 0:
            node = node[0]
        else:
            node = node.setdefault(key, empty)
            if following == 0 and not node:
                node.append({})
    if keys[-1] == 0:
        node[:1] = [copy.deepcopy(value)]
    else:
        node[keys[-1]] = copy.deepcopy(value)


def _settings() -> Iterator[tuple[str, dict[str, Any]]]:
    for path, field in REGISTRY.items():
        records = [field, *({**field, **claim} for claim in field.get("claims", []))]
        for record in records:
            for value in record["values"]:
                builder: dict[str, Any] = {"schema_version": 1, "theme_api": 2}
                for around, given in (record.get("with") or {}).items():
                    _put(builder, around, given)
                _put(builder, path, value)
                yield path, _shop_address(builder)


def _missing(wanted: Any, got: Any, path: str = "") -> list[str]:
    """What of the compiled theme the cabinet's answer lacks or changes."""
    if isinstance(wanted, dict):
        if not isinstance(got, dict):
            return [path] if wanted else []
        return [
            place
            for key, value in wanted.items()
            for place in _missing(value, got.get(key), f"{path}.{key}")
        ]
    if isinstance(wanted, list) and isinstance(got, list) and len(wanted) == len(got):
        return [
            place
            for index, value in enumerate(wanted)
            for place in _missing(value, got[index], f"{path}[{index}]")
        ]
    # A default is left out of the answer: the Mini App reads its absence as the same.
    default = wanted in (False, []) or (path.endswith(".desktop.columns") and wanted == 1)
    if wanted == got or (got is None and default):
        return []
    return [f"{path}: {wanted!r} -> {got!r}"]


@pytest.mark.parametrize("path", sorted(REGISTRY))
def test_a_setting_reaches_the_running_cabinet_as_it_was_set(path: str) -> None:
    for name, builder in _settings():
        if name != path:
            continue
        compiled = compiled_fields(ThemeBuilder.model_validate(builder))
        theme = WebappTheme.model_validate({"key": "mine", **compiled})
        payload = json.loads(json.dumps(public_theme_payload(theme, "#00fe7a")))
        assert _missing(json.loads(json.dumps(compiled)), payload) == [], builder
