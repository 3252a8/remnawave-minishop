import json

import pytest

from config.menu_buttons import (
    MAX_MENU_BUTTONS,
    configured_menu_buttons,
    localized_menu_button_label,
    normalize_menu_buttons_json,
    parse_menu_buttons,
    public_menu_buttons,
    telegram_menu_button_text,
    valid_menu_buttons,
    validate_menu_button_languages,
)


def _payload() -> list[dict[str, object]]:
    return [
        {
            "id": "support",
            "kind": "telegram",
            "target": "@help_center",
            "webapp_icon": "LifeBuoy",
            "telegram_emoji": "🆘",
            "labels": {"ru": "Поддержка", "en": "Support"},
        },
        {
            "id": "devices",
            "kind": "webapp",
            "target": "/devices/",
            "webapp_icon": "Smartphone",
            "telegram_emoji": "📱",
            "labels": {"ru": "Устройства", "en": "Devices"},
        },
    ]


def test_menu_buttons_are_normalized_and_keep_order() -> None:
    normalized = normalize_menu_buttons_json(_payload())
    buttons = parse_menu_buttons(normalized)

    assert [button.id for button in buttons] == ["support", "devices"]
    assert buttons[0].target == "https://t.me/help_center"
    assert buttons[1].target == "devices"
    assert buttons[0].webapp_icon == "LifeBuoy"
    assert buttons[0].telegram_emoji == "🆘"
    assert buttons[0].show_in_bot is True
    assert buttons[0].show_in_telegram_webapp is True
    assert buttons[0].show_in_browser is True
    assert json.loads(normalized)[0]["show_in_bot"] is True
    assert json.loads(normalized)[0]["show_in_telegram_webapp"] is True
    assert json.loads(normalized)[0]["show_in_browser"] is True
    assert "show_in_webapp" not in json.loads(normalized)[0]
    assert "icon" not in json.loads(normalized)[0]


def test_notification_settings_is_a_supported_webapp_target() -> None:
    payload = _payload()
    payload[1]["target"] = "/notifications/"

    assert parse_menu_buttons(payload)[1].target == "notifications"


def test_payment_history_is_a_supported_webapp_target() -> None:
    payload = _payload()
    payload[1]["target"] = "/payment-history/"
    assert parse_menu_buttons(payload)[1].target == "payment-history"


def test_shared_access_is_a_supported_webapp_target() -> None:
    payload = _payload()
    payload[1]["target"] = "/family/"
    assert parse_menu_buttons(payload)[1].target == "family"
    assert public_menu_buttons(payload, "ru")[1]["target"] == "family"


def test_button_to_an_address_that_became_reserved_does_not_hide_the_others() -> None:
    payload = _payload()
    payload[1].update({"kind": "page", "target": "/family"})

    with pytest.raises(ValueError, match="MENU_BUTTONS_JSON is invalid"):
        parse_menu_buttons(payload)
    assert [button.id for button in configured_menu_buttons(payload)] == [payload[0]["id"]]


def test_information_page_button_keeps_an_arbitrary_safe_internal_path() -> None:
    payload = _payload()
    payload[1].update({"kind": "page", "target": "/company/about"})

    button = parse_menu_buttons(payload)[1]

    assert button.kind == "page"
    assert button.target == "/company/about"


@pytest.mark.parametrize("target", ["/home", "/api/pages/about", "/../secret", "about"])
def test_information_page_button_rejects_reserved_and_unsafe_paths(target: str) -> None:
    payload = _payload()
    payload[1].update({"kind": "page", "target": target})

    with pytest.raises(ValueError):
        parse_menu_buttons(payload)


def test_generic_link_automatically_becomes_a_telegram_target() -> None:
    payload = _payload()
    payload[0]["kind"] = "external"
    payload[0]["target"] = "telegram.me/help_center?start=hello"

    button = parse_menu_buttons(payload)[0]

    assert button.kind == "telegram"
    assert button.target == "https://t.me/help_center?start=hello"


def test_menu_buttons_reject_unsafe_and_non_telegram_targets() -> None:
    payload = _payload()
    payload[0]["target"] = "https://example.com/help"

    with pytest.raises(ValueError, match=r"must use t\.me"):
        parse_menu_buttons(json.dumps(payload))

    payload[0]["kind"] = "external"
    payload[0]["target"] = "javascript:alert(1)"
    with pytest.raises(ValueError, match="HTTP"):
        parse_menu_buttons(json.dumps(payload))


def test_menu_buttons_require_every_configured_locale() -> None:
    buttons = parse_menu_buttons(_payload())

    with pytest.raises(ValueError, match="de"):
        validate_menu_button_languages(buttons, {"ru", "en", "de"})


def test_menu_button_labels_and_public_payload_use_locale_fallbacks() -> None:
    button = parse_menu_buttons(_payload())[0]

    assert localized_menu_button_label(button, "en-US") == "Support"
    assert telegram_menu_button_text(button, "ru") == "🆘 Поддержка"
    assert public_menu_buttons(_payload(), "en")[0] == {
        "id": "support",
        "kind": "telegram",
        "target": "https://t.me/help_center",
        "icon": "LifeBuoy",
        "show_in_telegram_webapp": True,
        "show_in_browser": True,
        "label": "Support",
    }


def test_legacy_icon_is_migrated_to_surface_specific_values() -> None:
    payload = _payload()
    payload[0].pop("webapp_icon")
    payload[0].pop("telegram_emoji")
    payload[0]["icon"] = "Send"

    normalized = normalize_menu_buttons_json(payload)
    button = parse_menu_buttons(normalized)[0]

    assert button.webapp_icon == "Send"
    assert button.telegram_emoji == "✈️"
    assert "icon" not in json.loads(normalized)[0]


def test_menu_button_visibility_is_split_between_telegram_and_browser() -> None:
    payload = _payload()
    payload[0]["show_in_telegram_webapp"] = False
    payload[0]["show_in_browser"] = True
    payload[1]["show_in_bot"] = False
    payload[1]["show_in_telegram_webapp"] = True
    payload[1]["show_in_browser"] = False

    buttons = parse_menu_buttons(payload)

    assert buttons[0].show_in_bot is True
    assert buttons[0].show_in_telegram_webapp is False
    assert buttons[0].show_in_browser is True
    assert buttons[1].show_in_bot is False
    assert buttons[1].show_in_telegram_webapp is True
    assert buttons[1].show_in_browser is False
    assert [button["id"] for button in public_menu_buttons(payload, "en")] == [
        "support",
        "devices",
    ]


def test_legacy_webapp_visibility_populates_both_new_surfaces() -> None:
    payload = _payload()
    payload[0]["show_in_webapp"] = False

    normalized = normalize_menu_buttons_json(payload)
    button = parse_menu_buttons(normalized)[0]

    assert button.show_in_telegram_webapp is False
    assert button.show_in_browser is False
    assert "show_in_webapp" not in json.loads(normalized)[0]
    assert [item["id"] for item in public_menu_buttons(payload, "en")] == ["devices"]


def test_draft_keeps_only_the_buttons_that_are_ready() -> None:
    ready, unfinished, repeated = _payload()[0], {"id": "new", "kind": "external"}, _payload()[0]
    repeated["labels"] = {"en": "Another"}
    buttons = valid_menu_buttons(json.dumps([unfinished, ready, "junk", None, repeated]))

    assert [button.id for button in buttons] == ["support"]
    assert buttons[0].labels["en"] == "Support"
    many = [{**ready, "id": f"button_{index}"} for index in range(MAX_MENU_BUTTONS + 3)]
    assert len(valid_menu_buttons(json.dumps(many))) == MAX_MENU_BUTTONS


@pytest.mark.parametrize(
    "raw",
    ["", "  ", "{oops", '{"id": "x"}', "null", "[" * 100_000],
    ids=["empty", "blank", "broken", "object", "null", "too-deep"],
)
def test_draft_that_is_not_a_list_has_no_buttons(raw: str) -> None:
    assert valid_menu_buttons(raw) == []
