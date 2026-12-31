"""The admin status labels and the server filter must sort payments into the same groups."""

import re
from pathlib import Path

from db.payment_history import AWAITING_PAYMENT_STATUSES, PROCESSING_PAYMENT_STATUSES

FORMAT_TS = Path(__file__).resolve().parents[2] / "frontend/src/lib/admin/format.ts"


def test_waiting_statuses_match_the_admin_labels() -> None:
    source = FORMAT_TS.read_text(encoding="utf-8")
    found = re.search(r"WAITING_PAYMENT_STATUSES = new Set\(\[(.*?)\]\)", source, re.DOTALL)
    assert found, "WAITING_PAYMENT_STATUSES is missing from format.ts"
    labels = set(re.findall(r'"([a-z_]+)"', found.group(1)))
    # The label also accepts every status that starts with "pending".
    assert labels | {"pending"} == AWAITING_PAYMENT_STATUSES | PROCESSING_PAYMENT_STATUSES
