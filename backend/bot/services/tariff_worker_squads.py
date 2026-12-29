"""Read internal squad identifiers from list and individual panel responses."""

import logging
from typing import Any

from db.models import Subscription

logger = logging.getLogger(__name__)


def usable_fast_squads(row: dict | None, reference: str) -> bool:
    if not row or str(row.get("uuid") or "") != reference:
        return False
    _, raw = _panel_active_squads_raw(row)
    return (
        isinstance(raw, list)
        and all(isinstance(item, (dict, str)) for item in raw)
        and len(internal_squad_uuid_set(raw)) == len(raw)
    )


def panel_active_squad_uuid_set(
    panel_user_dict: dict | None,
) -> tuple[bool, set[str]]:
    current_known, current_raw = _panel_active_squads_raw(panel_user_dict)
    return current_known, internal_squad_uuid_set(current_raw)


def _panel_active_squads_raw(panel_user_dict: dict | None) -> tuple[bool, Any]:
    if not isinstance(panel_user_dict, dict):
        return False, None
    for key in (
        "activeInternalSquads",
        "active_internal_squads",
        "activeInternalSquadUuids",
        "active_internal_squad_uuids",
    ):
        if key in panel_user_dict:
            return True, panel_user_dict.get(key)
    return False, None


def internal_squad_uuid_set(raw: object) -> set[str]:
    if not isinstance(raw, (list, tuple, set)):
        return set()
    out: set[str] = set()
    for item in raw:
        if isinstance(item, dict):
            nested_squad = item.get("internalSquad") or item.get("squad")
            if not isinstance(nested_squad, dict):
                nested_squad = {}
            u = (
                item.get("uuid")
                or item.get("internalSquadUuid")
                or item.get("squadUuid")
                or nested_squad.get("uuid")
            )
            if u:
                out.add(str(u))
        elif item:
            out.add(str(item))
    return out


def log_premium_squad_panel_patch(
    *,
    sub: Subscription,
    panel_uuid: str,
    update_payload: dict[str, Any],
    current_panel_user: dict | None,
    reasons: list[str],
    panel_view: str,
    source: str = "premium_squad_limit",
) -> None:
    current_known, current_set = panel_active_squad_uuid_set(current_panel_user)
    desired_set = internal_squad_uuid_set(update_payload.get("activeInternalSquads"))
    fields = "none" if current_known and current_set == desired_set else "activeInternalSquads"
    logger.info(
        "Sync panel PATCH: source=%s user_id=%s telegram_id=%s panel_uuid=%s "
        "panel_view=%s reasons=%s fields=%s payload_fields=%s changes=%s",
        source,
        getattr(sub, "user_id", None),
        getattr(sub, "user_id", None),
        panel_uuid,
        panel_view,
        ",".join(reasons),
        fields,
        "activeInternalSquads",
        "activeInternalSquads:"
        f"{_format_squad_uuid_set(current_set if current_known else None)}"
        f"->{_format_squad_uuid_set(desired_set)}",
    )


def _format_squad_uuid_set(value: set[str] | None) -> str:
    if value is None:
        return "missing"
    values = sorted(str(item) for item in value)
    preview = ",".join(values[:4])
    suffix = ",..." if len(values) > 4 else ""
    text = f"[{len(values)}:{preview}{suffix}]"
    if len(text) > 96:
        return f"{text[:93]}..."
    return text
