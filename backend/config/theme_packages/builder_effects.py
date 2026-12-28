"""``effects[]`` of ``builder.json``: effects of the core over the background.

One effect today, ``fall``: shapes falling over the screens (snow, hearts, stars,
gifts, bolts, or the shape a plugin's event names). Each effect has a time
(``when``): always, between two days of the year (UTC, by the day: ``MM-DD``, the
range may cross the new year), or while an event of a plugin runs
(``event:<plugin>.<event>``, the plugin signals it to the Mini App). The core draws
an effect with CSS only, from a style sheet loaded only while the effect is on
(``/webapp-looks/effect-fall.css``); no script of the theme runs.

Mirrors ``frontend/src/lib/theme/effects.ts``.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from config.webapp_theme_appearance import FallShape

EffectId = Literal["fall"]
FallAmount = Literal["few", "many"]
FallLayer = Literal["behind", "over"]
EFFECTS_LIMIT = 4
DAY = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$")
WHEN = re.compile(r"^(always|dates|event:[a-z0-9][a-z0-9_.-]{0,63}\.[a-z][a-z0-9_-]{0,31})$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, serialize_by_alias=True)


def _day(value: str) -> str:
    if not DAY.fullmatch(value):
        raise ValueError("a day of the year: MM-DD")
    month, day = (int(part) for part in value.split("-"))
    # 29 February is a day of the year; the check uses a leap one.
    date(2024, month, day)
    return value


class EffectDates(_Strict):
    start: str = Field(alias="from")
    end: str = Field(alias="to")

    _days = field_validator("start", "end")(_day)


class FallParams(_Strict):
    shape: FallShape | None = None
    amount: FallAmount | None = None
    layer: FallLayer | None = None


class BuilderEffect(_Strict):
    id: EffectId
    params: FallParams = Field(default_factory=FallParams)
    when: str = "always"
    dates: EffectDates | None = None

    @field_validator("when")
    @classmethod
    def _when(cls, value: str) -> str:
        if not WHEN.fullmatch(value):
            raise ValueError("always, dates or event:<plugin>.<event>")
        return value

    @model_validator(mode="after")
    def _dates_for_dates(self) -> BuilderEffect:
        if (self.when == "dates") != (self.dates is not None):
            raise ValueError("dates go with when «dates», and only with it")
        return self


def effects_entries(effects: list[BuilderEffect]) -> list[dict[str, Any]]:
    """``effects`` of the theme entry: what the first frame and the Mini App draw."""
    out: list[dict[str, Any]] = []
    for effect in effects:
        entry: dict[str, Any] = {"id": effect.id, "when": effect.when}
        entry.update(effect.params.model_dump(exclude_none=True))
        if effect.dates:
            entry["from"], entry["to"] = effect.dates.start, effect.dates.end
        out.append(entry)
    return out


def day_in(today: str, start: str, end: str) -> bool:
    """Whether ``MM-DD`` lies between two days of the year (both included), across new year too."""
    return start <= today <= end if start <= end else today >= start or today <= end
