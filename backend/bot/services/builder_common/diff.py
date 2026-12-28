"""A draft is what differs from its base: laying it over the base gives the whole."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from pydantic import BaseModel


def merge_fields(
    base: Mapping[str, Any], draft: Mapping[str, Any], merged_fields: Collection[str]
) -> dict[str, Any]:
    """Overlay a draft on a full value: `merged_fields` merge by field, the rest replace."""

    merged = dict(base)
    for field, value in draft.items():
        if value is None:
            continue
        if field in merged_fields and isinstance(value, Mapping):
            merged[field] = {**dict(base.get(field) or {}), **value}
        else:
            merged[field] = value
    return merged


def without_identity(value: BaseModel, identity: Collection[str]) -> dict[str, Any]:
    """What a draft says about the look; its identity (key, name, base) lives elsewhere."""

    return value.model_dump(mode="json", exclude_none=True, exclude=set(identity))
