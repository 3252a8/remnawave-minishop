"""Wire models of the theme compatibility check (``compat.py``)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Level = Literal["contract2", "legacy-ok", "legacy-risk", "broken"]
# missing: the core had it and has it no more; absent: the core never had it.
Verdict = Literal["contract", "protected", "unprotected", "missing", "absent"]
Origin = Literal["own", "foreign"]
WarningKind = Literal[
    "important",
    "style_injection",
    "unknown_role",
    "script_core_classes",
    "node_moves",
    "mutation_observer",
    "structure",
]
LEVEL_RANK: dict[str, int] = {"contract2": 0, "legacy-ok": 1, "legacy-risk": 2, "broken": 3}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompatCounts(StrictModel):
    """Selectors (rules) by verdict; ``other`` rely on no class of the core."""

    contract: int = 0
    protected: int = 0
    unprotected: int = 0
    missing: int = 0
    absent: int = 0
    other: int = 0


class CompatSummary(StrictModel):
    level: Level
    theme_api: int = 1
    counts: CompatCounts = Field(default_factory=CompatCounts)
    warnings: int = 0
    core: str = ""
    core_version: str = ""
    # The version the list of the core's classes was made for.
    classes_version: str = ""


class CompatItem(StrictModel):
    """A class or part the package relies on, with the selectors that use it."""

    name: str
    verdict: Verdict
    rules: int = 0
    selectors: list[str] = Field(default_factory=list)
    replacement: str = ""
    since: str = ""
    reason: str = ""


class CompatOther(StrictModel):
    name: str
    origin: Origin
    rules: int = 0


class CompatWarning(StrictModel):
    kind: WarningKind
    count: int
    samples: list[str] = Field(default_factory=list)


class CompatFile(StrictModel):
    path: str
    kind: Literal["css", "js"]
    selectors: int = 0


class CompatReport(StrictModel):
    summary: CompatSummary
    files: list[CompatFile] = Field(default_factory=list)
    items: list[CompatItem] = Field(default_factory=list)
    others: list[CompatOther] = Field(default_factory=list)
    warnings: list[CompatWarning] = Field(default_factory=list)
    queries: int = 0
    # The lists stop at their first entries (``compat.MAX_LISTED``).
    truncated: bool = False
    # The package goes over the limits of the reading (``compat_scan.MAX_SELECTORS``): the
    # rest of it was not checked.
    partial: bool = False


class CompatChange(StrictModel):
    """What an update of the core does to a package."""

    level_before: Level
    level_after: Level
    lost: list[CompatItem] = Field(default_factory=list)

    @property
    def worse(self) -> bool:
        return bool(self.lost) or LEVEL_RANK[self.level_after] > LEVEL_RANK[self.level_before]
