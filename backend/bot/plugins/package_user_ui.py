"""Validate the separately authorized customer UI surface of a signed package."""

import re
from typing import Any, get_args

from bot.services.device_detection import DeviceType

from .package_ui_composition import USER_SECTIONS, validate_placement

_ID = re.compile(r"[a-z][a-z0-9-]{1,63}\Z")
_EVENT_ID = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")
APPEARANCE_EVENTS_LIMIT = 16


def validate_appearance_events(value: Any) -> None:
    """Events a plugin signals to the cabinet's look (``host.appearance.signal``).

    A theme's effect may run while one goes on (``when: event:<plugin>.<id>``); the
    theme editor lists them by their label.
    """
    if not isinstance(value, list) or len(value) > APPEARANCE_EVENTS_LIMIT:
        raise ValueError("invalid_appearance_events")
    seen: set[str] = set()
    for event in value:
        if (
            not isinstance(event, dict)
            or set(event) - {"id", "label", "i18nKey"}
            or not isinstance(event.get("id"), str)
            or not _EVENT_ID.fullmatch(event["id"])
            or event["id"] in seen
            or not isinstance(event.get("label"), str)
            or not 1 <= len(event["label"]) <= 200
            or not isinstance(event.get("i18nKey", ""), str)
        ):
            raise ValueError("invalid_appearance_events")
        seen.add(event["id"])


def validate_user_frontend(value: Any, files: dict[str, Any]) -> None:
    if not isinstance(value, dict):
        raise ValueError("invalid_user_frontend")
    if set(value) - {"entry", "styles", "assets", "pages", "slots", "appearance_events"}:
        raise ValueError("invalid_user_frontend")
    validate_appearance_events(value.get("appearance_events", []))
    if not isinstance(value.get("entry"), str):
        raise ValueError("invalid_user_frontend")
    for key in ("styles", "assets", "pages", "slots"):
        if not isinstance(value.get(key, []), list) or len(value.get(key, [])) > 128:
            raise ValueError("invalid_user_frontend")
    for path in [value["entry"], *value.get("styles", []), *value.get("assets", [])]:
        if not isinstance(path, str) or f"frontend/{path}" not in files:
            raise ValueError("invalid_user_frontend_asset")
    ids: set[str] = set()
    for collection in ("pages", "slots"):
        for view in value.get(collection, []):
            if not isinstance(view, dict) or set(view) - {
                "id",
                "view",
                "label",
                "i18nKey",
                "order",
                "target",
                "icon",
                "navigation",
                "parent",
                "placement",
                "device_types",
            }:
                raise ValueError("invalid_user_view")
            for key in ("id", "view"):
                if not isinstance(view.get(key), str) or not _ID.fullmatch(view[key]):
                    raise ValueError("invalid_user_view")
            if view["id"] in ids:
                raise ValueError("duplicate_user_view")
            ids.add(view["id"])
            if "device_types" in view:
                device_types = view["device_types"]
                if (
                    collection != "slots"
                    or view.get("target")
                    not in {
                        "user.devices.card",
                        "user.devices.card.header",
                        "user.devices.card.details",
                        "user.devices.card.actions",
                    }
                    or not isinstance(device_types, list)
                    or not 1 <= len(device_types) <= len(get_args(DeviceType))
                    or any(
                        not isinstance(item, str) or item not in get_args(DeviceType)
                        for item in device_types
                    )
                    or len(set(device_types)) != len(device_types)
                ):
                    raise ValueError("invalid_user_view_device_types")
            if not isinstance(view.get("label"), str) or not 1 <= len(view["label"]) <= 200:
                raise ValueError("invalid_user_view_label")
            if not isinstance(view.get("i18nKey", ""), str):
                raise ValueError("invalid_user_view_label")
            if (
                type(view.get("order", 100)) is not int
                or not -10000 <= view.get("order", 100) <= 10000
            ):
                raise ValueError("invalid_user_view_order")
            if collection == "slots":
                validate_placement(view, user=True)
                if "parent" in view:
                    raise ValueError("invalid_user_view_navigation")
            if collection == "pages" and view.get("target", "page") != "page":
                raise ValueError("invalid_user_view_target")
            if collection == "pages":
                parent = view.get("parent", "")
                if (
                    "placement" in view
                    or not isinstance(parent, str)
                    or parent not in USER_SECTIONS | {""}
                ):
                    raise ValueError("invalid_user_view_parent")
                if view.get("navigation") == "section" and not view.get("parent"):
                    raise ValueError("invalid_user_view_parent")
            if not isinstance(view.get("icon", "star"), str) or view.get("icon", "star") not in {
                "star",
                "gift",
                "device",
                "home",
                "support",
                "settings",
                "shield",
            }:
                raise ValueError("invalid_user_view_icon")
            if not isinstance(view.get("navigation", "primary"), str) or view.get(
                "navigation", "primary"
            ) not in {"primary", "hidden", "section"}:
                raise ValueError("invalid_user_view_navigation")
