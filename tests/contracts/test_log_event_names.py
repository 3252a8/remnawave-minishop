"""Every event the backend writes to the journal has a readable name in the admin panel.

The panel shows the code of an unnamed event. That is right for a plugin event, but a core
event without a name is only forgotten: this guard asks for it in both base locales.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from bot.app.web.webapp.action_audit import _AUDITED_MUTATIONS

REPO_ROOT = Path(__file__).resolve().parents[2]
_EVENT = re.compile(
    r"""(?:audit_)?event_type["']?\]?\s*[=:]\s*(?P<formatted>f?)"(?P<code>[a-z][a-z0-9_:.]+)"""
)
# Partner operations have their own table and screen.
_OTHER_JOURNALS = {"partner_dal.py", "partner_withdrawal_dal.py"}


def _written_events() -> set[str]:
    found = {f"webapp:{action}" for action in _AUDITED_MUTATIONS.values()}
    for path in (REPO_ROOT / "backend").rglob("*.py"):
        if "partner" in path.name or path.name in _OTHER_JOURNALS:
            continue
        for match in _EVENT.finditer(path.read_text(encoding="utf-8")):
            # ``f"command:{text}"`` is named as a family.
            found.add(match["code"].rstrip(":") if match["formatted"] else match["code"])
    return found


@pytest.mark.parametrize("language", ["ru", "en"])
def test_every_journal_event_has_a_name(language: str) -> None:
    events = _written_events()
    assert len(events) > 60, "the scan no longer finds journal events"
    names = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text(encoding="utf-8"))
    missing = [
        event
        for event in sorted(events)
        if not names.get("admin_log_event_" + re.sub(r"[^a-z0-9]+", "_", event))
    ]
    assert not missing
