"""Checkout bundle for a provider-driven renewal charge."""

from __future__ import annotations

import json
from typing import Any


def renewal_bundle_snapshot(value: str | None, active: Any | None) -> str | None:
    """Refresh only the concurrency guard while preserving authorized limits and prices."""

    if not value:
        return None
    payload = json.loads(value)
    if not isinstance(payload, dict):
        raise ValueError("invalid checkout bundle snapshot")
    items = payload.get("items") or []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("invalid checkout bundle item")
        item["amount"] = float(item.get("future_amount") or 0)
        item["stars_amount"] = int(item.get("future_stars_amount") or 0)
        item["immediate_amount"] = 0.0
        item["immediate_stars_amount"] = 0
        item["immediate_applies"] = False
    payload["addons_amount"] = round(
        sum(float(item.get("future_amount") or 0) for item in items), 8
    )
    payload["addons_stars"] = sum(int(item.get("future_stars_amount") or 0) for item in items)
    payload["active_context"] = (
        {
            "subscription_id": int(active.subscription_id),
            "tariff_key": str(active.tariff_key or ""),
            "end_at": active.end_date.isoformat(),
        }
        if active is not None and getattr(active, "end_date", None) is not None
        else None
    )
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
