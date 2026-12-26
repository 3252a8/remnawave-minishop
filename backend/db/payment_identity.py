"""Public hashed transaction identifier derived from payment_id and user minishop_id."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import InstanceState

_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_MIN_TRANSACTION_SEARCH_PREFIX = 8
_TRANSACTION_ID_LENGTH = 64


def compute_payment_transaction_id(payment_id: int, minishop_id: str) -> str:
    """Compute HMAC-SHA-256 hex digest with payment_id as key and minishop_id as input."""
    key = str(int(payment_id)).encode("utf-8")
    message = str(minishop_id).strip().encode("utf-8")
    if not message:
        raise ValueError("minishop_id must be a non-empty string")
    return hmac.digest(key, message, hashlib.sha256).hex()


def is_transaction_id_query(value: str) -> bool:
    """Return True when ``value`` looks like a full or prefix hex transaction ID."""
    normalized = value.strip()
    return _MIN_TRANSACTION_SEARCH_PREFIX <= len(normalized) <= _TRANSACTION_ID_LENGTH and all(
        char in _HEX_DIGITS for char in normalized
    )


def _loaded_attr(obj: Any, name: str) -> Any:
    if obj is None:
        return None
    state = inspect(obj, raiseerr=False)
    if isinstance(state, InstanceState):
        return state.dict.get(name)
    return getattr(obj, name, None)


def payment_transaction_id(
    payment: Any,
    *,
    user: Any = None,
    minishop_id: str | None = None,
) -> str | None:
    """Return stored ``transaction_id`` or derive it from already-loaded attributes."""
    stored = _loaded_attr(payment, "transaction_id")
    if isinstance(stored, str) and stored.strip():
        return stored.strip()

    raw_payment_id = _loaded_attr(payment, "payment_id")
    if raw_payment_id is None:
        return None
    try:
        payment_id = int(raw_payment_id)
    except (TypeError, ValueError):
        return None

    resolved_minishop_id = str(minishop_id or "").strip()
    if not resolved_minishop_id:
        loaded_user = user if user is not None else _loaded_attr(payment, "user")
        raw_ms = _loaded_attr(loaded_user, "minishop_id")
        resolved_minishop_id = str(raw_ms or "").strip()
    if not resolved_minishop_id:
        return None
    return compute_payment_transaction_id(payment_id, resolved_minishop_id)


def payment_transaction_short(transaction_id: str, *, length: int = 12) -> str:
    """Shorten a hex transaction ID for constrained button labels."""
    normalized = transaction_id.strip()
    if len(normalized) <= length:
        return normalized
    return f"{normalized[:length]}..."
