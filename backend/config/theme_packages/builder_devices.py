"""The parameters of the blocks of «Devices» in ``builder.json`` (``params`` of a block).

``summary``: the status of the places, the line «3 of 5» and the figure of «Stage»; ``list``:
what a device shows, its icon, the actions a card keeps and the free places of the shelf.
Compiled into ``layout.devices.params`` (``config/webapp_theme_devices.py``).

Mirrors ``frontend/src/lib/theme/devicesParams.ts``.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from config.webapp_theme_devices import (
    LIST_PARAMS,
    STAGE_FIGURES,
    STATUS_COLOR,
    STATUS_ICON,
    STATUS_TEXT,
    STATUS_TEXT_LIMIT,
    SUMMARY_PARAMS,
    DeviceAction,
    DeviceField,
    FreePlaces,
    StatusForm,
    StatusPlace,
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BuilderStatusState(_Strict):
    """The status in one state; unset, the core's localised text, its icon and colour. The
    text takes ``{free}``, ``{used}`` and ``{limit}``."""

    text: str | None = Field(default=None, max_length=STATUS_TEXT_LIMIT)
    icon: str | None = Field(default=None, pattern=STATUS_ICON.pattern)
    # A colour role or ``#rrggbb``.
    color: str | None = Field(default=None, pattern=STATUS_COLOR.pattern)

    @field_validator("text")
    @classmethod
    def _plain(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip()
        if not STATUS_TEXT.fullmatch(text):
            raise ValueError("a status is one line of plain text, without < and >")
        return text or None


class BuilderStatusStates(_Strict):
    available: BuilderStatusState | None = None
    reached: BuilderStatusState | None = None
    unlimited: BuilderStatusState | None = None


class BuilderDevicesStatus(_Strict):
    form: StatusForm | None = None
    # Beside the heading only the badge and the dot stand; the others are under the numbers.
    place: StatusPlace | None = None
    states: BuilderStatusStates | None = None


class BuilderDeviceField(_Strict):
    type: DeviceField
    hidden: bool = False


class BuilderDevicesParams(_Strict):
    # «Places».
    status: BuilderDevicesStatus | None = None
    # «3 of 5»; unset, shown.
    count: bool | None = None
    # The glass figure of «Stage», ``builtin:<name>``; unset, the phones.
    figure: str | None = None
    # «Devices»: one tile for the free places of the shelf (unset), none or one for each.
    free: FreePlaces | None = None
    # What a device shows, in order; unset, what the view shows in the core.
    fields: list[BuilderDeviceField] | None = Field(default=None, max_length=16)
    icon: bool | None = None
    # The actions on a card itself; the rest are in the device's window.
    actions: list[DeviceAction] | None = Field(default=None, max_length=4)

    @field_validator("figure")
    @classmethod
    def _known_figure(cls, value: str | None) -> str | None:
        """One this version does not have is the phones, as in the background."""
        return value if value in STAGE_FIGURES else None

    @field_validator("fields", "actions")
    @classmethod
    def _each_once(cls, value: list[Any] | None) -> list[Any] | None:
        names = [getattr(item, "type", item) for item in value or []]
        if len(names) != len(set(names)):
            raise ValueError("every field and action is listed once")
        return value


def check_devices_params(block: Any) -> None:
    """A block takes its own parameters only."""
    if block.params is None:
        return
    own = {"summary": SUMMARY_PARAMS, "list": LIST_PARAMS}.get(block.type, frozenset())
    if wrong := sorted(set(block.params.model_dump(exclude_none=True)) - own):
        raise ValueError(f"{block.type} has no {', '.join(wrong)}")


def devices_params_layout(blocks: list[Any]) -> dict[str, Any]:
    """``params`` of the entry: the parameters of the blocks that have some, the shown fields
    by their names."""
    out: dict[str, Any] = {}
    for block in blocks:
        if block.params is None:
            continue
        params = block.params.model_dump(exclude_none=True)
        if "fields" in params:
            params["fields"] = [item["type"] for item in params["fields"] if not item["hidden"]]
        if params.get("icon") is True:
            del params["icon"]
        if "status" in params:
            _drop_empty(params["status"])
        if params := {name: value for name, value in params.items() if value != {}}:
            out[block.type] = params
    return out


def _drop_empty(status: dict[str, Any]) -> None:
    """A state (and the list of them) without values of its own is no field."""
    if "states" not in status:
        return
    status["states"] = {state: own for state, own in status["states"].items() if own}
    if not status["states"]:
        del status["states"]
