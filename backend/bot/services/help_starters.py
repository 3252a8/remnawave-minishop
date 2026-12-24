"""Ready help articles; their words live in the locales like every other text."""

from __future__ import annotations

from dataclasses import dataclass

from bot.middlewares.i18n import JsonI18n
from config.document_help import HelpStarter
from config.document_help_file import HelpAction, HelpTopic


@dataclass(frozen=True)
class _Starter:
    key: str
    slug: str
    topic: str
    action: HelpAction = "none"


# Topic id, which is also the end of its title's locale key, and its icon.
_TOPICS = {
    "connect": "Plug",
    "payment": "CreditCard",
    "devices": "Smartphone",
    "traffic": "Gauge",
}
_STARTERS = (
    _Starter("install", "how-to-connect", "connect", "install"),
    _Starter("nosites", "sites-do-not-open", "connect"),
    _Starter("move", "move-to-another-device", "connect", "devices"),
    _Starter("renew", "renew-subscription", "payment", "renew"),
    _Starter("failed", "payment-not-credited", "payment", "payments"),
    _Starter("limit", "disconnect-a-device", "devices", "devices"),
    _Starter("count", "what-counts-as-traffic", "traffic", "traffic"),
    _Starter("slow", "slow-connection", "traffic"),
)


def help_starters(i18n: JsonI18n, language: str) -> tuple[HelpStarter, ...]:
    topics = {
        topic_id: HelpTopic(
            id=topic_id,
            title=i18n.gettext(language, f"admin_help_starter_topic_{topic_id}"),
            icon=icon,
        )
        for topic_id, icon in _TOPICS.items()
    }
    return tuple(
        HelpStarter(
            topic=topics[starter.topic],
            slug=starter.slug,
            title=i18n.gettext(language, f"admin_help_starter_{starter.key}_title"),
            markdown=i18n.gettext(language, f"admin_help_starter_{starter.key}_text"),
            action=starter.action,
        )
        for starter in _STARTERS
    )
