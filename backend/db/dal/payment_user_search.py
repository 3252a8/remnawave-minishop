from sqlalchemy import func, or_, true
from sqlalchemy.sql.elements import ColumnElement

from db.models import Payment, User
from db.payment_identity import is_transaction_id_query


def payment_user_search(search: str) -> ColumnElement[bool]:
    """Search the payment by transaction ID or owner, including web-only and deleted accounts."""
    value = search.strip().lstrip("@#")
    if not value:
        return true()
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    full_name = func.trim(
        func.coalesce(User.first_name, "") + " " + func.coalesce(User.last_name, "")
    )
    conditions = [
        User.username.ilike(pattern, escape="\\"),
        User.email.ilike(pattern, escape="\\"),
        full_name.ilike(pattern, escape="\\"),
    ]
    lower_value = value.lower()
    if lower_value.startswith("ms_"):
        conditions.append(User.minishop_id.ilike(pattern, escape="\\"))
    if is_transaction_id_query(lower_value):
        if len(lower_value) == 64:
            conditions.append(Payment.transaction_id == lower_value)
        else:
            conditions.append(Payment.transaction_id.like(f"{lower_value}%"))
    if value.removeprefix("-").isdecimal() and len(value) <= 20:
        user_id = int(value)
        if -(2**63) <= user_id < 2**63:
            conditions.extend((Payment.user_id == user_id, User.telegram_id == user_id))
    return or_(*conditions)
