"""Admin menu and users-table labels of the bundled blacklist plugin."""

from bot.plugins.builtin.blacklist.localization import _bundled_catalog
from bot.plugins.builtin.blacklist.runtime_menu import hide_section
from bot.plugins.builtin.blacklist.users_table import _adapt_metadata

EXTENSION = "minishop-blacklist:status"


def test_hide_section_marks_only_the_blacklist_section() -> None:
    other_section: dict[str, object] = {"id": "minishop-blacklist", "view": "x"}
    own_section: dict[str, object] = {"id": "minishop-blacklist", "view": "matched-users"}
    extra_section: dict[str, object] = {"id": "minishop-blacklist-extra", "view": "extra"}
    payload: dict[str, object] = {
        "ok": True,
        "plugins": [
            {"id": "other-plugin", "sections": [other_section]},
            {"id": "minishop-blacklist", "sections": [own_section, extra_section]},
        ],
    }

    hide_section(payload)

    assert own_section["hideInNavigation"] is True
    assert "hideInNavigation" not in other_section
    assert "hideInNavigation" not in extra_section


def test_hide_section_ignores_unexpected_shapes() -> None:
    payloads: list[dict[str, object]] = [
        {"ok": True},
        {"plugins": "x"},
        {
            "plugins": [
                None,
                {"id": "minishop-blacklist"},
                {"id": "minishop-blacklist", "sections": 1},
            ]
        },
    ]
    for payload in payloads:
        hide_section(payload)


def test_users_table_column_is_short_and_filter_keeps_the_full_name() -> None:
    column: dict[str, object] = {"id": EXTENSION, "label": "status"}
    option: dict[str, object] = {"value": "match", "label": "m"}
    filter_item: dict[str, object] = {"id": EXTENSION, "label": "status", "options": [option]}
    payload: dict[str, object] = {
        "ok": True,
        "extension_columns": [column],
        "extension_filters": [filter_item],
    }

    _adapt_metadata(payload, _bundled_catalog(), "ru", True)

    assert column["label"] == "ЧС"
    assert filter_item["label"] == "Чёрный список"
    assert option["label"] == "Есть совпадение"


def test_users_table_metadata_is_removed_when_hidden() -> None:
    payload: dict[str, object] = {
        "ok": True,
        "extension_columns": [{"id": EXTENSION, "label": "status"}],
        "extension_filters": [{"id": EXTENSION, "label": "status", "options": []}],
    }

    _adapt_metadata(payload, _bundled_catalog(), "en", False)

    assert payload["extension_columns"] == []
    assert payload["extension_filters"] == []
