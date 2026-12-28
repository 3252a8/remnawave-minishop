"""The parameters of the blocks of «Devices» in the theme entry (``layout.devices.params``).

«Places» (``summary``) has a status — its form, where it stands and, for every state, a
text, an icon and a colour of the theme's own —, the line «3 of 5» and the glass figure of
the view «Stage».
«Devices» (``list``) has what a device shows, in order, its icon, the actions a card keeps
and how the shelf draws the free places. Unknown values are dropped, so a newer server
never breaks an older Mini App and the other way round.

Mirrors ``frontend/src/lib/theme/devicesParams.ts``.
"""

from __future__ import annotations

import re
from typing import Any, Literal, get_args

from config.checkout_art import CHECKOUT_FIGURES, CHECKOUT_OBJECTS

DeviceField = Literal["platform", "client", "model", "type", "last_active", "created", "hwid"]
DeviceAction = Literal["rename", "disconnect"]
FreePlaces = Literal["one", "none", "each"]
StatusForm = Literal["text", "badge", "strip", "dot", "none"]
StatusPlace = Literal["below", "heading"]
StatusState = Literal["available", "reached", "unlimited"]

DEVICE_FIELDS: tuple[str, ...] = get_args(DeviceField)
DEVICE_ACTIONS: tuple[str, ...] = get_args(DeviceAction)
FREE_PLACES: tuple[str, ...] = get_args(FreePlaces)
STATUS_FORMS: tuple[str, ...] = get_args(StatusForm)
STATUS_PLACES: tuple[str, ...] = get_args(StatusPlace)
STATUS_STATES: tuple[str, ...] = get_args(StatusState)
STATUS_COLORS: tuple[str, ...] = ("accent", "success", "warning", "danger", "muted")

# A text of the theme is one plain line: no markup and no control characters.
STATUS_TEXT_LIMIT = 120
STATUS_TEXT = re.compile(r"^[^<>\x00-\x1f\x7f\u2028\u2029]*$")
# An icon of the shop's set by its name (frontend/src/lib/components/ui/icons.ts); a name
# the Mini App does not know draws the core's own icon.
STATUS_ICON = re.compile(r"^[A-Z][A-Za-z0-9]{0,39}$")
STATUS_COLOR = re.compile(rf"^(?:{'|'.join(STATUS_COLORS)}|#[0-9a-f]{{6}})$")

# The glass of the media library «Stage» may stand on the card; none is the phones.
STAGE_FIGURES: frozenset[str] = frozenset(
    f"builtin:{name}" for name in (*CHECKOUT_FIGURES, *CHECKOUT_OBJECTS)
)

# Which parameters a block has.
SUMMARY_PARAMS = frozenset({"status", "count", "figure"})
LIST_PARAMS = frozenset({"free", "fields", "icon", "actions"})


def _known(value: Any, allowed: tuple[str, ...]) -> list[str] | None:
    """The known names of a list, each once; ``None`` for what is not a list."""
    if not isinstance(value, list):
        return None
    return [
        name for name in dict.fromkeys(v for v in value if isinstance(v, str)) if name in allowed
    ]


def _lenient_state(value: Any) -> dict[str, str]:
    raw = value if isinstance(value, dict) else {}
    out = {
        name: own
        for name, pattern in (("text", STATUS_TEXT), ("icon", STATUS_ICON), ("color", STATUS_COLOR))
        if isinstance(own := raw.get(name), str) and own and pattern.fullmatch(own)
    }
    if len(out.get("text", "")) > STATUS_TEXT_LIMIT:
        del out["text"]
    return out


def _lenient_status(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    out: dict[str, Any] = {}
    for name, allowed in (("form", STATUS_FORMS), ("place", STATUS_PLACES)):
        if isinstance(value.get(name), str) and value[name] in allowed:
            out[name] = value[name]
    raw = value.get("states")
    states = {
        state: read
        for state in STATUS_STATES
        if isinstance(raw, dict) and (read := _lenient_state(raw.get(state)))
    }
    if states:
        out["states"] = states
    return out


def lenient_devices_params(value: Any) -> dict[str, dict[str, Any]]:
    """``{"summary": …, "list": …}`` with only what is known."""
    source = value if isinstance(value, dict) else {}
    raw_summary, raw_list = (
        entry if isinstance(entry := source.get(block), dict) else {}
        for block in ("summary", "list")
    )
    summary: dict[str, Any] = {}
    if status := _lenient_status(raw_summary.get("status")):
        summary["status"] = status
    if isinstance(raw_summary.get("count"), bool):
        summary["count"] = raw_summary["count"]
    if (figure := raw_summary.get("figure")) in STAGE_FIGURES:
        summary["figure"] = figure
    devices: dict[str, Any] = {}
    if isinstance(raw_list.get("free"), str) and raw_list["free"] in FREE_PLACES:
        devices["free"] = raw_list["free"]
    for name, allowed in (("fields", DEVICE_FIELDS), ("actions", DEVICE_ACTIONS)):
        if (known := _known(raw_list.get(name), allowed)) is not None:
            devices[name] = known
    if raw_list.get("icon") is False:
        devices["icon"] = False
    return {block: params for block, params in (("summary", summary), ("list", devices)) if params}
