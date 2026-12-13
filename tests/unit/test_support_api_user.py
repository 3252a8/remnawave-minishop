import pytest
from pydantic import ValidationError

from bot.app.web.admin_api_impl.support import AdminTicketPatchPayload
from bot.app.web.support_schemas import SupportCategoryOut, SupportTypingIn
from bot.app.web.webapp.payloads import CreateTicketPayload, TicketReplyPayload
from bot.plugins.extensions import ExtensionContributions, SupportTicketCategory
from bot.plugins.extensions.registry import ExtensionRegistry


def test_support_category_is_namespaced_and_available_to_both_ticket_forms(monkeypatch):
    registry = ExtensionRegistry()
    category = SupportTicketCategory(id="connection", label="Connection diagnostics")
    for owner in ("assistant", "network"):
        registry.register(owner, "1", ExtensionContributions(support_categories=(category,)))
    monkeypatch.setattr("bot.plugins.extensions.registry._registry", registry)

    assert [item["id"] for item in SupportCategoryOut.plugin_options()] == [
        "assistant:connection",
        "network:connection",
    ]
    valid = {"subject": "Help", "category": "assistant:connection", "body": "Text"}
    assert CreateTicketPayload.model_validate(valid).category == "assistant:connection"
    assert AdminTicketPatchPayload(category="network:connection").category == "network:connection"
    for invalid in ("connection", "inactive:connection", "assistant:unknown"):
        with pytest.raises(ValidationError, match="unknown_support_category"):
            CreateTicketPayload.model_validate({**valid, "category": invalid})
        with pytest.raises(ValidationError, match="unknown_support_category"):
            AdminTicketPatchPayload(category=invalid)


def test_user_ticket_payload_accepts_only_public_priorities():
    payload = CreateTicketPayload.model_validate(
        {"subject": "Help", "category": "technical", "priority": "high", "body": "Text"}
    )

    assert payload.priority == "high"


def test_user_ticket_payload_rejects_admin_only_priority():
    with pytest.raises(ValidationError):
        CreateTicketPayload.model_validate(
            {"subject": "Help", "category": "technical", "priority": "urgent", "body": "Text"}
        )


def test_ticket_reply_trims_body():
    payload = TicketReplyPayload.model_validate({"body": "  hello  "})

    assert payload.body == "hello"


def test_ticket_typing_payload_is_boolean():
    payload = SupportTypingIn.model_validate({"typing": True})

    assert payload.typing is True
