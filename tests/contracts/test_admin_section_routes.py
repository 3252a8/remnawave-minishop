"""Every core admin section opens by its address, also after a page reload."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_every_core_admin_section_has_a_page_route() -> None:
    registry = (ROOT / "frontend/src/admin/sections/registry.ts").read_text(encoding="utf-8")
    routes = (ROOT / "backend/bot/app/web/webapp/routes.py").read_text(encoding="utf-8")
    listed = re.search(r"/admin/\{section:([^}]+)\}", re.sub(r'"\s*"', "", routes))
    assert listed is not None
    known = set(listed.group(1).split("|"))
    sections = re.findall(r'\bid: "([a-z-]+)",\s+group: "', registry)
    assert len(sections) > 15
    assert sorted(set(sections) - known) == []
