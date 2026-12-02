from .contracts import SupportTicketCategory
from .registry import get_registry

BUILTIN_SUPPORT_CATEGORIES = frozenset({"billing", "technical", "account", "other"})


def plugin_support_categories() -> dict[str, SupportTicketCategory]:
    return {
        f"{owner}:{category.id}": category
        for owner, entry in get_registry().owners().items()
        for category in entry.contributions.support_categories
    }


def validate_support_category(value: str) -> str:
    if value not in BUILTIN_SUPPORT_CATEGORIES and value not in plugin_support_categories():
        raise ValueError("unknown_support_category")
    return value
