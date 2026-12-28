"""The words a theme takes from the contract besides parts and classes.

Values of the shell's attributes (``data-sub``, ``data-screen``, ``data-look-*``, …),
states of parts and roles of variables: a mistyped one is valid CSS that never does
anything, so the check names it together with what the contract has.
"""

from __future__ import annotations

import difflib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

# States the component library sets on elements that may be parts too.
LIBRARY_STATES = frozenset(
    {
        *("open", "closed", "checked", "unchecked", "indeterminate", "on", "off"),
        *("active", "inactive", "visible", "hidden", "delayed-open", "instant-open"),
        *("ascending", "descending"),
    }
)
# The screen has one name in the editor and builder.json and another in the address.
_SAME_THING = {("data-screen", "bonuses"): "invite"}
# How alike a variable must be to a role to be taken for a mistyped one.
_LIKENESS = 0.86


def contract_attributes(contract: Mapping[str, Any]) -> dict[str, frozenset[str]]:
    """Every attribute of the shell with a closed set of values, and the values."""
    return {
        str(item["attribute"]): frozenset(str(value["name"]) for value in item.get("values", []))
        for group in ("shell_states", "shell_settings", "looks")
        for item in contract.get(group, [])
    }


@dataclass(frozen=True)
class BlockAttribute:
    """An attribute below the shell: of a cell, a card, a layer (``block_attributes``)."""

    # The classes it stands on; elsewhere the name may be a plugin's or the theme's own.
    on: frozenset[str]
    # A closed list; empty for a number.
    values: frozenset[str]


def contract_block_attributes(contract: Mapping[str, Any]) -> dict[str, BlockAttribute]:
    return {
        str(item["attribute"]): BlockAttribute(
            on=frozenset(map(str, item.get("on", []))),
            values=frozenset(map(str, item.get("values", []))),
        )
        for item in contract.get("block_attributes", [])
    }


def contract_settings(contract: Mapping[str, Any]) -> dict[str, str]:
    """The settings of a theme (``looks`` of its entry) and the attribute of each."""
    return {
        str(item["name"]): str(item["attribute"])
        for group in ("shell_settings", "looks")
        for item in contract.get(group, [])
    }


def contract_roles(contract: Mapping[str, Any]) -> frozenset[str]:
    return frozenset(
        name
        for role in contract.get("variables", [])
        for name in (role["name"], *role.get("synonyms", []))
    )


def closest_value(attribute: str, value: str, known: Iterable[str]) -> str:
    if same := _SAME_THING.get((attribute, value)):
        return same
    return next(iter(difflib.get_close_matches(value, sorted(known), 1)), "")


def mistyped_roles(
    defined: Iterable[str], read: Iterable[str], roles: frozenset[str]
) -> list[tuple[str, str]]:
    """Variables that look like a role but are not one, with the role.

    A variable the theme both sets and reads is its own, whatever it looks like.
    """
    names = set(defined) ^ set(read)
    found = []
    for name in sorted(names - roles):
        if name.startswith("--co-"):
            continue
        if close := difflib.get_close_matches(name, sorted(roles), 1, _LIKENESS):
            found.append((name, close[0]))
    return found
