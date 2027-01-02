"""Customer destinations shared by message buttons and custom menus."""

SECTION_PATHS = {
    "home": "home",
    "plans": "plans",
    "install": "install",
    "trial": "trial",
    "invite": "invite",
    "partner": "partner",
    "devices": "devices",
    "family": "family",
    "support": "support",
    "settings": "settings",
    "notifications": "settings/notifications",
    "payment-history": "settings/payments",
    "gift-new": "invite/gifts/new",
    "gifts": "invite/gifts",
    "ref": "invite/referrals",
    "codes": "invite/codes",
    "support-new": "support/new",
    "security": "settings/security",
    "status": "status",
    "partner-links": "partner/links",
    "partner-balance": "partner/balance",
    "partner-clients": "partner/clients",
    "partner-commissions": "partner/commissions",
    "partner-withdrawals": "partner/withdrawals",
}


def section_start_parameter(section: str) -> str:
    """Keep existing button payloads and use the page namespace for the others."""
    if section in {"notifications", "payment-history"}:
        return section
    # A shop may already have an invitation or advertising code with the word "family".
    if section != "family" and "/" not in SECTION_PATHS[section]:
        return section
    return f"page_{section}"
