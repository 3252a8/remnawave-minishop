import io
import json
from typing import Any

import pytest
from PIL import Image
from pydantic import ValidationError

from bot.app.web.webapp.contract_schemas import WebappBootstrapConfigOut
from bot.middlewares.i18n import is_valid_locale_language_code
from bot.services.appearance_assets import (
    CHECKOUT_ASSET_MAX_BYTES,
    CheckoutAssetError,
    prepare_checkout_asset,
)
from bot.services.checkout_layout_builtins import BUILTIN_LAYOUT_ORDER, BUILTIN_LAYOUTS
from bot.services.checkout_layout_reading import read_stored_layout
from bot.services.checkout_layout_schema import (
    CHECKOUT_SCENARIO_BLOCKS,
    CheckoutBlock,
    CheckoutLayout,
    CheckoutLayoutDraft,
)
from bot.services.checkout_layouts import (
    CheckoutLayoutError,
    builtin_layout,
    classic_layout_for,
    layout_for_tariffs,
    layout_payload,
    merge_layout,
    resolve_layout,
    slugify_key,
    unique_layout_key,
)
from config.tariffs_config import TariffsConfig

ASSET = "/api/checkout-layouts/assets/" + "a" * 64 + ".webp"
FRONTEND_DEFAULT_BLOCKS = [
    {"type": "header", "view": "bar"},
    {"type": "description", "view": "plain"},
    {
        "type": "tariffs",
        "view": "list",
        "show": ["description", "traffic", "devices", "from_price"],
    },
    {"type": "limits", "view": "list"},
    {"type": "periods", "view": "tiles", "badge": "none", "per_month": True},
    {"type": "addons", "view": "sliders"},
    {"type": "methods", "view": "select"},
    {"type": "promo", "view": "field"},
    {"type": "balance", "view": "checkbox"},
    {"type": "summary", "view": "inline"},
]
THEME_SURFACE = {
    "corners": "theme",
    "edges": "cards",
    "palette": "theme",
    "lead": "print",
    "tiles": "plain",
    "object_motion": "still",
}
BASE_BLOCKS = [
    {"type": "header"},
    {"type": "tariffs"},
    {"type": "periods"},
    {"type": "methods"},
    {"type": "summary"},
]


CARD_FACTS = ["description", "traffic", "devices", "from_price"]


def _types(blocks: Any) -> list[str]:
    return [block.type for block in blocks]


def _views(blocks: Any) -> list[tuple[str, str]]:
    return [(block.type, block.view) for block in blocks]


def _screen(key: str, scenario: Any) -> Any:
    """A built-in's own block list for a screen."""

    blocks = builtin_layout(key).scenarios[scenario].blocks
    assert blocks is not None
    return blocks


def test_builtins_are_valid_ordered_and_classic_matches_the_frontend_default() -> None:
    assert BUILTIN_LAYOUT_ORDER == ("classic", "steps", "compact", "showcase", "poster", "prism")
    assert set(BUILTIN_LAYOUTS) == set(BUILTIN_LAYOUT_ORDER)
    classic = builtin_layout("classic")
    assert [b.model_dump(exclude_none=True) for b in classic.blocks] == FRONTEND_DEFAULT_BLOCKS
    assert classic.window.model_dump() == {"phone": "center", "desktop": "center"}
    steps = builtin_layout("steps")
    assert (steps.flow, steps.window.phone, steps.blocks[-1].view) == ("steps", "sheet", "bar")
    compact = builtin_layout("compact")
    views = {block.type: block.view for block in compact.blocks}
    assert {builtin_layout(key).density for key in BUILTIN_LAYOUT_ORDER} == {"regular"}
    assert views["tariffs"] == "tabs"
    assert views["periods"] == "switch"
    assert views["methods"] == "row"
    for key in BUILTIN_LAYOUT_ORDER:
        layout = builtin_layout(key)
        assert layout.key == key and layout.based_on is None
    # Classic's screens follow purchase; the Mini App adds the transition choice.
    assert {key: set(builtin_layout(key).scenarios) for key in BUILTIN_LAYOUT_ORDER} == {
        "classic": set(),
        "steps": {"tariff_change"},
        "compact": {"tariff_change"},
        "showcase": {"tariff_change", "addon", "balance_topup", "gift"},
        "poster": {"renewal", "tariff_change", "addon", "balance_topup", "gift"},
        "prism": {"renewal", "tariff_change", "addon", "balance_topup", "gift"},
    }


def test_steps_and_compact_show_the_current_tariff_and_what_changes() -> None:
    for key, summary in (("steps", "bar"), ("compact", "sticky")):
        layout = builtin_layout(key)
        blocks = {block.type: block for block in layout.blocks}
        assert blocks["tariffs"].current == "row", key
        assert blocks["addons"].result is True, key
        assert blocks["summary"].view == summary, key
        assert (layout.backdrop, layout.window.desktop) == ("none", "center"), key
        assert _screen(key, "tariff_change")[1].current is None, key
    assert _views(_screen("steps", "tariff_change")) == [
        ("header", "bar"),
        ("tariffs", "list"),
        ("compare", "changes"),
        ("strategy", "cards"),
        ("methods", "list"),
        ("summary", "bar"),
    ]
    assert _views(_screen("compact", "tariff_change")) == [
        ("header", "bar"),
        ("tariffs", "tabs"),
        ("compare", "changes"),
        ("strategy", "tiles"),
        ("methods", "row"),
        ("summary", "sticky"),
    ]


def test_showcase_switches_the_new_views_on_by_default() -> None:
    showcase = builtin_layout("showcase")
    assert showcase.window.model_dump() == {"phone": "page", "desktop": "wide"}
    assert showcase.backdrop == "tariff"
    assert _views(showcase.blocks) == [
        ("header", "center"),
        ("tariffs", "carousel"),
        ("limits", "hidden"),
        ("periods", "featured"),
        ("addons", "stepper"),
        ("methods", "tiles"),
        ("promo", "row"),
        ("balance", "switch"),
        ("description", "plain"),
        ("summary", "bar"),
    ]
    tariffs, periods, addons = showcase.blocks[1], showcase.blocks[3], showcase.blocks[4]
    assert tariffs.model_dump(exclude_none=True) == {
        "type": "tariffs",
        "view": "carousel",
        "show": ["image", *CARD_FACTS, "label"],
        "image_overflow": True,
        "figures": True,
        "current": "card",
        "ribbon": True,
    }
    assert (periods.badge, periods.per_month, addons.result) == ("auto", True, True)
    assert _views(_screen("showcase", "tariff_change")) == [
        ("header", "center"),
        ("tariffs", "pair"),
        ("compare", "changes"),
        ("strategy", "tiles"),
        ("methods", "tiles"),
        ("summary", "bar"),
    ]
    addon = _screen("showcase", "addon")
    assert _views(addon) == [
        ("header", "center"),
        ("addons", "cards"),
        ("methods", "tiles"),
        ("promo", "row"),
        ("balance", "switch"),
        ("summary", "bar"),
    ]
    assert addon[1].result is True
    assert _views(_screen("showcase", "balance_topup")) == [
        ("header", "center"),
        ("amount", "hero"),
        ("methods", "tiles"),
        ("summary", "bar"),
    ]
    gift = _screen("showcase", "gift")
    assert _views(gift) == [
        ("header", "center"),
        ("tariffs", "carousel"),
        ("limits", "hidden"),
        ("periods", "featured"),
        ("delivery", "tiles"),
        ("addons", "stepper"),
        ("methods", "tiles"),
        ("promo", "row"),
        ("balance", "switch"),
        ("summary", "bar"),
    ]
    assert gift[1] == tariffs


def test_poster_is_one_more_set_of_views_and_fields() -> None:
    poster = builtin_layout("poster")
    assert (poster.window.phone, poster.window.desktop) == ("page", "split")
    assert poster.backdrop == "picture" and poster.picture is None
    assert poster.surface.model_dump() == {
        **THEME_SURFACE,
        "corners": "square",
        "edges": "lines",
        "palette": "paper",
    }
    assert poster.typography.title_font == "serif"
    # Screens without a tariff of their own to show have a picture of the set.
    pictures = {name: screen.picture for name, screen in poster.scenarios.items()}
    assert pictures == {
        "renewal": "builtin:blocks",
        "tariff_change": None,
        "addon": "builtin:orbits",
        "balance_topup": "builtin:sun",
        "gift": None,
    }
    # Nothing here belongs to the built-in alone.
    parts = {"surface": {"palette": "paper"}, "backdrop": "picture", "picture": "builtin:fold"}
    mixed = resolve_layout({"based_on": "compact", **parts}, key="x")
    assert mixed.picture == "builtin:fold"
    assert mixed.surface.model_dump() == {**THEME_SURFACE, "palette": "paper"}


def test_prism_is_one_more_set_of_views_and_fields() -> None:
    prism = builtin_layout("prism")
    assert (prism.window.phone, prism.window.desktop) == ("page", "split")
    assert prism.backdrop == "object" and prism.picture is None
    assert prism.surface.model_dump() == {
        "corners": "theme",
        "edges": "lines",
        "palette": "studio",
        "lead": "plate",
        "tiles": "glass",
        "object_motion": "still",
    }
    assert prism.typography.title_font == "grotesque"
    tariffs = next(block for block in prism.blocks if block.type == "tariffs")
    assert (tariffs.view, tariffs.switcher, tariffs.scale) == ("poster", "neighbours", True)
    pictures = {name: screen.picture for name, screen in prism.scenarios.items()}
    assert pictures == {
        "renewal": "builtin:ring",
        "tariff_change": None,
        "addon": "builtin:phones",
        "balance_topup": "builtin:coin",
        "gift": "builtin:gift",
    }
    # Nothing here belongs to the built-in alone.
    parts = {
        "backdrop": "object",
        "picture": "builtin:shield",
        "surface": {"lead": "plate", "tiles": "glass"},
    }
    mixed = resolve_layout({"based_on": "compact", **parts}, key="x")
    assert mixed.picture == "builtin:shield"
    assert mixed.surface.model_dump() == {**THEME_SURFACE, "lead": "plate", "tiles": "glass"}


def test_an_own_picture_moves_only_when_the_template_says_so() -> None:
    draft = {
        "surface": {"object_motion": "float"},
        "scenarios": {
            "gift": {"surface": {"object_motion": "from-the-future"}},
            "addon": {"surface": {"lead": "print"}},
        },
    }
    layout = resolve_layout({"based_on": "prism", **draft}, key="x")
    assert layout.surface.object_motion == "float"
    gift, addon = layout.scenarios["gift"].surface, layout.scenarios["addon"].surface
    assert gift is not None and gift.object_motion == "still"
    assert addon is not None and addon.object_motion is None
    for switcher in ("neighbours", "names"):
        block = {"type": "tariffs", "view": "poster", "switcher": switcher}
        assert CheckoutBlock.model_validate(block).switcher == switcher
    with pytest.raises(ValidationError):
        CheckoutBlock.model_validate({"type": "tariffs", "switcher": "thumbs"})


def test_glass_is_kept_by_name_like_the_other_pictures() -> None:
    draft = {
        "tariffs": {"a": {"image": "builtin:crystal"}, "b": {"image": "builtin:teapot"}},
        "scenarios": {"addon": {"picture": "builtin:phones"}},
    }
    layout = resolve_layout({"based_on": "poster", **draft}, key="x")
    assert layout.tariffs["a"].image == "builtin:crystal"
    assert layout.tariffs["b"].image is None
    assert layout.scenarios["addon"].picture == "builtin:phones"


def test_other_builtins_keep_the_theme_surface() -> None:
    for key in ("classic", "steps", "compact", "showcase"):
        layout = builtin_layout(key)
        assert layout.surface.model_dump() == THEME_SURFACE
        assert layout.typography.title_font == "theme"
        assert layout.picture is None


def test_pictures_are_kept_by_name_and_unknown_names_become_automatic() -> None:
    draft = {
        "tariffs": {
            "a": {"image": "builtin:wave"},
            "b": {"image": "builtin:from-the-future", "accent": "#123456"},
            "c": {"image": ASSET},
        },
        "picture": "builtin:from-the-future",
        "scenarios": {
            "addon": {"picture": "tariff"},
            "renewal": {"picture": ASSET},
            "gift": {"picture": "builtin:nothing", "flow": "steps"},
        },
    }
    payload = layout_payload(resolve_layout(draft, key="x"))
    assert payload["tariffs"] == {
        "a": {"image": "builtin:wave"},
        "b": {"accent": "#123456"},
        "c": {"image": ASSET},
    }
    assert "picture" not in payload
    assert payload["scenarios"] == {
        "addon": {"picture": "tariff"},
        "renewal": {"picture": ASSET},
        "gift": {"flow": "steps"},
    }
    for image in ("tariff", "https://example.com/a.webp", f"{ASSET}?builtin:wave"):
        with pytest.raises(CheckoutLayoutError):
            resolve_layout({"tariffs": {"a": {"image": image}}}, key="x")


def test_classic_takes_none_of_the_new_views_and_options() -> None:
    classic = builtin_layout("classic")
    assert classic.backdrop == "none" and classic.scenarios == {}
    new = {"figures", "current", "ribbon", "result"}
    assert not any(new & set(block.model_dump(exclude_none=True)) for block in classic.blocks)


def test_based_on_resolution_inherits_unspecified_fields() -> None:
    layout = resolve_layout(
        {
            "based_on": "showcase",
            "density": "compact",
            "window": {"phone": "sheet"},
            "typography": {"price": "s"},
            "tariffs": {"pro": {"accent": "#19E68C", "corner": "P", "image": ASSET}},
        },
        key="mine",
        name={"en": "Mine"},
    )
    showcase = builtin_layout("showcase")
    assert layout.key == "mine" and layout.based_on == "showcase"
    assert layout.density == "compact"
    assert layout.window.model_dump() == {"phone": "sheet", "desktop": "wide"}
    assert layout.backdrop == "tariff"
    assert layout.typography.model_dump() == {
        "title": "l",
        "price": "s",
        "card_align": "center",
        "title_font": "theme",
    }
    assert layout.blocks == showcase.blocks
    assert layout.tariffs["pro"].accent == "#19e68c"
    assert layout.motion == showcase.motion


def test_merge_replaces_block_lists_tariffs_and_screens() -> None:
    base = {
        "blocks": [1],
        "tariffs": {"a": {"accent": "#000000"}, "b": {}},
        "scenarios": {"tariff_change": {"blocks": [3]}},
        "window": {"phone": "page", "desktop": "center"},
        "flow": "single",
    }
    merged = merge_layout(
        base,
        {
            "blocks": [2],
            "tariffs": {"a": {"corner": "A"}},
            "scenarios": {"renewal": {"flow": "steps"}},
            "window": {"phone": "sheet"},
            "flow": None,
        },
    )
    # A copy keeps exactly its own screens and looks: nothing returns from the base.
    assert merged == {
        "blocks": [2],
        "tariffs": {"a": {"corner": "A"}},
        "scenarios": {"renewal": {"flow": "steps"}},
        "window": {"phone": "sheet", "desktop": "center"},
        "flow": "single",
    }


def test_a_copy_set_back_to_purchase_does_not_take_the_base_screen() -> None:
    layout = resolve_layout({"based_on": "showcase", "scenarios": {}}, key="mine")
    assert layout.scenarios == {}


def _old_showcase_copy(**fields: Any) -> dict[str, Any]:
    """A copy of the showcase as exported before backdrops, wide windows and screen blocks."""

    return {
        "schema_version": 1,
        "key": "winter",
        "name": {"en": "Winter"},
        "based_on": "showcase",
        "window": {"phone": "page", "desktop": "center"},
        "flow": "single",
        "skip_single_choice": True,
        "preselect": "last_paid",
        "motion": "smooth",
        "animate_values": True,
        "density": "relaxed",
        "haptics": "light",
        "typography": {"title": "l", "price": "l", "card_align": "center"},
        "tariffs": {},
        "blocks": [
            {"type": "header", "view": "hero"},
            {"type": "tariffs", "view": "carousel", "show": ["image"], "image_overflow": True},
            {"type": "limits", "view": "hidden"},
            {"type": "periods", "view": "switch", "badge": "auto", "per_month": True},
            {"type": "addons", "view": "stepper"},
            {"type": "promo", "view": "row"},
            {"type": "balance", "view": "switch"},
            {"type": "methods", "view": "row"},
            {"type": "description", "view": "plain"},
            {"type": "summary", "view": "sticky"},
        ],
        "scenarios": {
            "tariff_change": {
                "blocks": [
                    {"type": "header", "view": "bar"},
                    {"type": "tariffs", "view": "tabs"},
                    {"type": "compare", "view": "table"},
                    {"type": "strategy", "view": "cards"},
                    {"type": "methods", "view": "row"},
                    {"type": "summary", "view": "sticky"},
                ]
            }
        },
        **fields,
    }


def test_a_template_saved_before_this_version_looks_the_same() -> None:
    old = _old_showcase_copy()
    payload = layout_payload(resolve_layout(old, key="winter", name=old["name"]))
    # The base is lit and wide now and has its own gift; the copy takes none of it. Its
    # look of schema 1 (a relaxed window) is its special style now, on.
    assert payload == {
        **old,
        "schema_version": 2,
        "backdrop": "none",
        "surface": THEME_SURFACE,
        "typography": {**old["typography"], "title_font": "theme"},
        "special_style": {"enabled": True, "density": "relaxed"},
    }
    # Once the owner picked a light it stays, and a partial draft still follows its base.
    assert resolve_layout({**old, "backdrop": "tariff"}, key="x").backdrop == "tariff"
    assert resolve_layout({"based_on": "showcase", "flow": "steps"}, key="x").backdrop == "tariff"


def test_saved_screens_get_the_blocks_that_replaced_fixed_pieces() -> None:
    gift = [
        *BASE_BLOCKS[:3],
        {"type": "addons", "view": "stepper"},
        {"type": "text", "text": {"en": "Thanks"}},
        {"type": "balance"},
        *BASE_BLOCKS[3:],
        {"type": "promo", "view": "hidden"},
    ]
    topup = [
        {"type": "text", "text": {"en": "Hi"}},
        {"type": "methods"},
        {"type": "header"},
        {"type": "summary"},
    ]
    layout = resolve_layout(
        _old_showcase_copy(
            scenarios={"gift": {"blocks": gift}, "balance_topup": {"blocks": topup}}
        ),
        key="x",
    )
    blocks = layout.scenarios["gift"].blocks
    assert blocks is not None
    # After the choice of what is given, above the add-ons and the payment...
    assert _types(blocks) == [
        "header",
        "tariffs",
        "periods",
        "delivery",
        "addons",
        "text",
        "balance",
        "methods",
        "summary",
        "promo",
    ]
    assert dict(_views(blocks))["delivery"] == "row"
    blocks = layout.scenarios["balance_topup"].blocks
    assert blocks is not None
    # ...and above everything the top-up shows, wherever its header is listed.
    assert _types(blocks) == ["amount", "text", "methods", "header", "summary"]
    assert dict(_views(blocks))["amount"] == "field"


def test_screen_blocks_stay_where_the_owner_put_them_and_cannot_be_hidden() -> None:
    gift = [
        BASE_BLOCKS[0],
        {"type": "delivery", "view": "tiles"},
        *BASE_BLOCKS[1:],
    ]
    draft = {
        # Purchase may place them for the screens that follow it; it draws neither itself.
        "blocks": [*BASE_BLOCKS, {"type": "amount", "view": "hero"}, {"type": "delivery"}],
        "scenarios": {
            "gift": {"blocks": gift, "hide": ["delivery", "limits"]},
            "balance_topup": {"hide": ["amount"], "flow": "single"},
            "renewal": {"hide": ["delivery"], "flow": "steps"},
        },
    }
    layout = resolve_layout(draft, key="x")
    assert _types(layout.blocks)[-2:] == ["amount", "delivery"]
    own = layout.scenarios["gift"]
    assert own.blocks is not None and _views(own.blocks)[1] == ("delivery", "tiles")
    assert own.hide == ["limits"]
    assert layout.scenarios["balance_topup"].hide is None
    assert layout.scenarios["renewal"].hide is None
    # Nothing is written for screens that follow purchase: the Mini App adds the blocks.
    assert layout.scenarios["balance_topup"].blocks is None


def test_two_columns_are_stored_for_any_screen_but_never_for_a_phone() -> None:
    layout = resolve_layout(
        {
            "window": {"desktop": "wide"},
            "scenarios": {"balance_topup": {"window": {"desktop": "wide"}, "backdrop": "tariff"}},
        },
        key="x",
    )
    assert layout.window.desktop == "wide"
    # The Mini App draws a top-up centred, as it draws its steps on one screen.
    assert layout_payload(layout)["scenarios"]["balance_topup"] == {
        "window": {"desktop": "wide"},
        "backdrop": "tariff",
    }


def test_the_tariff_change_list_earlier_versions_wrote_is_dropped() -> None:
    legacy = [
        *BASE_BLOCKS[:3],
        {"type": "compare", "view": "table"},
        {"type": "strategy", "view": "cards"},
        *BASE_BLOCKS[3:],
    ]
    layout = resolve_layout(
        {
            "blocks": BASE_BLOCKS,
            "scenarios": {"tariff_change": {"blocks": legacy, "flow": "steps"}},
        },
        key="x",
    )
    change = layout.scenarios["tariff_change"]
    assert change.blocks is None and change.flow == "steps"
    bare = resolve_layout(
        {"blocks": BASE_BLOCKS, "scenarios": {"tariff_change": {"blocks": legacy}}}, key="x"
    )
    assert "tariff_change" not in bare.scenarios
    # Later versions kept only the blocks a tariff change shows: still the old list.
    trimmed = [block for block in legacy if block["type"] != "periods"]
    shown = resolve_layout(
        {"blocks": BASE_BLOCKS, "scenarios": {"tariff_change": {"blocks": trimmed}}}, key="x"
    )
    assert "tariff_change" not in shown.scenarios


def test_words_of_a_tariff_change_are_kept_even_when_purchase_says_the_same() -> None:
    note = {"type": "text", "view": "plain", "text": {"ru": "Ответим за 5 минут"}}
    caption = {"type": "methods", "view": "select", "label": {"ru": "Чем платим"}}
    change = [
        {"type": "header", "view": "bar"},
        {"type": "tariffs", "view": "carousel"},
        {"type": "compare", "view": "table"},
        {"type": "strategy", "view": "cards"},
        {"type": "methods", "view": "select"},
        {"type": "summary", "view": "inline"},
    ]
    # A screen that follows purchase shows neither its texts nor its captions.
    for purchase, own in (
        ([BASE_BLOCKS[0], note, *BASE_BLOCKS[1:]], [change[0], note, *change[1:]]),
        ([*BASE_BLOCKS[:3], caption, BASE_BLOCKS[4]], [*change[:4], caption, change[5]]),
    ):
        kept = resolve_layout(
            {"blocks": purchase, "scenarios": {"tariff_change": {"blocks": own}}}, key="x"
        )
        assert layout_payload(kept)["scenarios"]["tariff_change"]["blocks"] == own
        followed = resolve_layout(
            {"blocks": purchase, "scenarios": {"tariff_change": {"blocks": change}}}, key="x"
        )
        assert "tariff_change" not in followed.scenarios


def test_language_codes_are_the_ones_of_the_locales() -> None:
    layout = resolve_layout({"name": {"pt_BR": "a", "zh-Hans-CN": "b", "ru": "c"}}, key="x")
    assert layout.name == {"pt-br": "a", "zh-hans-cn": "b", "ru": "c"}
    assert all(is_valid_locale_language_code(code) for code in layout.name)
    for code in ("r", "1a", "ru-", "a" * 17):
        assert not is_valid_locale_language_code(code)
        with pytest.raises(CheckoutLayoutError):
            resolve_layout({"name": {code: "x"}}, key="x")


def test_published_patterns_work_in_javascript() -> None:
    schema = json.dumps(CheckoutLayoutDraft.model_json_schema())
    assert "/api/checkout-layouts/assets/" in schema
    assert "(?P" not in schema


def _read(stored: Any, based_on: str | None = "showcase", name: Any = None) -> Any:
    return read_stored_layout(
        key="mine", name={"ru": "Мой"} if name is None else name, based_on=based_on, stored=stored
    )


def test_a_row_of_a_newer_version_is_read_field_by_field() -> None:
    blocks = [
        {"type": "header", "view": "hologram"},
        {"type": "tariffs", "view": "grid", "show": ["traffic", "weather"], "glow": 3},
        {"type": "fireworks", "view": "big"},
        {"type": "periods", "view": "cards", "badge": "sparkling"},
        {"type": "methods", "view": "list"},
        {"type": "summary", "view": "bar"},
    ]
    layout, state = _read(
        {
            "sparkle": True,
            "schema_version": 2,
            "density": "compact",
            "motion": "teleport",
            "window": {"phone": "page", "desktop": "split3"},
            "tariffs": {
                "pro": {"accent": "#ff0000", "image": "builtin:comet"},
                "base": {"image": ASSET, "shine": 1},
                "bad key!": {"accent": "#00ff00"},
            },
            "blocks": blocks,
            "scenarios": {
                "renewal": {"density": "relaxed", "haptics": "earthquake"},
                "birthday": {"density": "compact"},
                "gift": {"blocks": [{"type": "header"}, {"type": "summary", "view": "bar"}]},
            },
        }
    )
    assert state == "partial"
    base = builtin_layout("showcase")
    assert layout.name == {"ru": "Мой"} and layout.density == "compact"
    assert layout.motion == base.motion
    assert (layout.window.phone, layout.window.desktop) == ("page", base.window.desktop)
    looks = layout_payload(layout)["tariffs"]
    assert looks == {"pro": {"accent": "#ff0000"}, "base": {"image": ASSET}}
    assert layout_payload(layout)["blocks"] == [
        {"type": "header"},
        {"type": "tariffs", "view": "grid", "show": ["traffic"]},
        {"type": "periods", "view": "cards"},
        *blocks[4:],
    ]
    assert layout.scenarios["renewal"].density == "relaxed"
    assert set(layout.scenarios) == {"renewal", "gift"}
    # A list without its required blocks gets them back, in their place.
    assert _types(layout.scenarios["gift"].blocks) == [
        "header",
        "tariffs",
        "periods",
        "delivery",
        "methods",
        "summary",
    ]


def test_rows_this_version_wrote_are_read_whole() -> None:
    assert _read({}).state == "ok"
    assert _read({"density": "compact"}, based_on=None).state == "ok"
    for key in BUILTIN_LAYOUT_ORDER:
        stored = builtin_layout(key).model_dump(mode="json", exclude_none=True)
        for field in ("key", "name", "based_on"):
            stored.pop(field, None)
        layout, state = _read(stored, based_on=key)
        assert state == "ok"
        assert layout.blocks == builtin_layout(key).blocks


@pytest.mark.parametrize(
    ("row", "state"),
    [
        ({"stored": {"density": "compact"}, "based_on": "aurora"}, "broken"),
        ({"stored": [1]}, "broken"),
        ({"stored": "abc"}, "broken"),
        ({"stored": None}, "ok"),
        ({"stored": {}, "name": ["x"]}, "partial"),
        ({"stored": {}, "name": {"ru": 5, "en": "Good"}}, "partial"),
        ({"stored": {}, "name": {"ru": "я" * 90}}, "partial"),
        ({"stored": {"blocks": []}}, "partial"),
        ({"stored": {"blocks": [1, None, {"view": "x"}]}}, "partial"),
        ({"stored": {"blocks": {"type": "header"}, "tariffs": [], "scenarios": 4}}, "partial"),
        ({"stored": {"blocks": [{"type": "header"}] * 40}}, "partial"),
        ({"stored": {"blocks": [*BASE_BLOCKS, {"type": "tariffs", "view": "pair"}]}}, "partial"),
    ],
)
def test_any_stored_row_gives_a_template_that_can_be_paid_with(row: Any, state: str) -> None:
    layout, read = _read(**row)
    assert read == state
    assert CheckoutLayout.model_validate(layout.model_dump()) == layout
    assert {"header", "tariffs", "periods", "methods", "summary"} <= set(_types(layout.blocks))
    if row.get("based_on") == "aurora":
        assert layout.density == "compact" and layout.based_on == "classic"


def test_every_builtin_places_the_store_description_on_purchase_and_renewal_only() -> None:
    for key in BUILTIN_LAYOUT_ORDER:
        assert "description" in _types(builtin_layout(key).blocks), key
    assert {
        name for name, blocks in CHECKOUT_SCENARIO_BLOCKS.items() if "description" in blocks
    } == {
        "first_purchase",
        "renewal",
    }


def test_classic_shows_payment_methods_as_the_store_setting_says() -> None:
    def view(mode: str) -> list[str | None]:
        return [b.view for b in classic_layout_for(mode).blocks if b.type == "methods"]

    assert (view("dropdown"), view("buttons")) == (["select"], ["grid"])
    assert builtin_layout("classic").blocks[6].view == "select", "the built-in itself is untouched"


def test_classic_starts_with_the_add_on_editor_the_store_chose() -> None:
    def expanded(opened: bool) -> list[bool | None]:
        blocks = classic_layout_for("dropdown", addons_expanded=opened).blocks
        return [b.expanded for b in blocks if b.type == "addons"]

    assert (expanded(False), expanded(True)) == ([None], [True])


def test_digits_roll_unless_a_template_or_the_store_says_otherwise() -> None:
    assert all(builtin_layout(key).animate_values for key in BUILTIN_LAYOUT_ORDER)
    assert classic_layout_for("dropdown").animate_values is True
    still = classic_layout_for("buttons", animate_values=False)
    assert still.animate_values is False
    assert [b.view for b in still.blocks if b.type == "methods"] == ["grid"]
    # A template saved before the field existed keeps rolling them.
    stored = builtin_layout("steps").model_dump(mode="json", exclude={"animate_values"})
    assert CheckoutLayout.model_validate(stored).animate_values is True
    assert resolve_layout({"animate_values": False}, key="x").animate_values is False


def test_templates_with_the_old_locations_fact_still_load() -> None:
    blocks = [
        {"type": "tariffs", "view": "list", "show": ["traffic", "locations"]},
        *(block for block in BASE_BLOCKS if block["type"] != "tariffs"),
    ]
    layout = resolve_layout({"blocks": blocks}, key="x")
    assert layout.blocks[0].show == ["traffic", "locations"]


def test_tariff_looks_follow_a_renamed_tariff() -> None:
    tariffs = TariffsConfig.model_validate(
        {
            "default_tariff": "plus",
            "tariffs": [
                {
                    "key": key,
                    "legacy_keys": legacy,
                    "billing_model": "period",
                    "monthly_gb": 100,
                    "enabled_periods": [1],
                    "prices_rub": {"1": 100},
                }
                for key, legacy in (("plus", ["standard", "base"]), ("pro", []))
            ],
        }
    )
    served = {"key": "x", "tariffs": {"standard": {"corner": "S"}, "pro": {"corner": "P"}}}
    moved = layout_for_tariffs(served, tariffs)
    assert moved is not None
    assert moved["tariffs"] == {"plus": {"corner": "S"}, "pro": {"corner": "P"}}
    assert served["tariffs"] == {"standard": {"corner": "S"}, "pro": {"corner": "P"}}
    # The look set after the rename wins over the one left under the old key.
    both = {"key": "x", "tariffs": {"plus": {"corner": "+"}, "standard": {"corner": "S"}}}
    assert (layout_for_tariffs(both, tariffs) or {})["tariffs"] == {"plus": {"corner": "+"}}
    # Renamed twice: the latest old key wins ("base" was added last).
    twice = {"key": "x", "tariffs": {"standard": {"corner": "S"}, "base": {"corner": "B"}}}
    assert (layout_for_tariffs(twice, tariffs) or {})["tariffs"] == {"plus": {"corner": "B"}}
    assert layout_for_tariffs(None, tariffs) is None
    assert layout_for_tariffs(served, None) is served


def test_no_base_means_classic() -> None:
    layout = resolve_layout({"flow": "steps"}, key="x")
    assert layout.blocks == builtin_layout("classic").blocks
    assert layout.based_on is None and layout.flow == "steps"


@pytest.mark.parametrize(
    ("draft", "path"),
    [
        ({"blocks": [*BASE_BLOCKS, {"type": "promo", "view": "carousel"}]}, "blocks.5"),
        ({"blocks": [{"type": "fancy"}, *BASE_BLOCKS]}, "blocks.0.type"),
        (
            {"blocks": [*BASE_BLOCKS, {"type": "text", "text": {"en": "x" * 501}}]},
            "blocks.5.text.en",
        ),
        (
            {"blocks": [*BASE_BLOCKS, {"type": "promo", "label": {"en": "x" * 41}}]},
            "blocks.5.label.en",
        ),
        ({"blocks": [*BASE_BLOCKS, {"type": "periods", "badge": True}]}, "blocks.5.badge"),
        ({"blocks": [*BASE_BLOCKS, {"type": "promo", "color": "red"}]}, "blocks.5.color"),
        ({"tariffs": {"pro": {"corner": "ABC"}}}, "tariffs.pro.corner"),
        ({"tariffs": {"pro": {"accent": "green"}}}, "tariffs.pro.accent"),
        ({"tariffs": {"pro": {"image": "https://example.com/a.png"}}}, "tariffs.pro.image"),
        ({"window": {"phone": "modal"}}, "window.phone"),
        ({"scenarios": {"checkout": {}}}, "scenarios.checkout"),
        ({"blocks": BASE_BLOCKS[:-1]}, "blocks"),
        ({"blocks": [*BASE_BLOCKS, {"type": "header"}]}, "blocks.5.type"),
        ({"scenarios": {"renewal": {"blocks": BASE_BLOCKS[1:]}}}, "scenarios.renewal.blocks"),
        ({"based_on": "mine"}, "based_on"),
        ({"haptics": "strong"}, "haptics"),
        ({"scenarios": {"renewal": {"haptics": True}}}, "scenarios.renewal.haptics"),
        (
            {"scenarios": {"gift": {"typography": {"price": "xxl"}}}},
            "scenarios.gift.typography.price",
        ),
        ({"scenarios": {"addon": {"density": "airy"}}}, "scenarios.addon.density"),
        ({"scenarios": {"renewal": {"sticky": True}}}, "scenarios.renewal.sticky"),
        ({"surprise": 1}, "surprise"),
        ({"window": {"phone": "wide"}}, "window.phone"),
        ({"scenarios": {"gift": {"window": {"phone": "wide"}}}}, "scenarios.gift.window.phone"),
        ({"backdrop": "glow"}, "backdrop"),
        ({"scenarios": {"renewal": {"backdrop": True}}}, "scenarios.renewal.backdrop"),
        ({"blocks": [*BASE_BLOCKS, {"type": "addons", "result": "big"}]}, "blocks.5.result"),
        (
            {"blocks": [{"type": "tariffs", "current": "full"}, *BASE_BLOCKS]},
            "blocks.0.current",
        ),
        # Views of one screen: purchase's list, then another screen's.
        (
            {"blocks": [BASE_BLOCKS[0], {"type": "tariffs", "view": "pair"}, *BASE_BLOCKS[2:]]},
            "blocks.1.view",
        ),
        ({"blocks": [*BASE_BLOCKS, {"type": "addons", "view": "cards"}]}, "blocks.5.view"),
        (
            {
                "scenarios": {
                    "gift": {
                        "blocks": [
                            # Not a gift's block: dropped, but the place still counts it.
                            {"type": "compare"},
                            *BASE_BLOCKS,
                            {"type": "addons", "view": "cards"},
                        ]
                    }
                }
            },
            "scenarios.gift.blocks.6.view",
        ),
        (
            {
                "scenarios": {
                    "addon": {
                        "blocks": [*BASE_BLOCKS, {"type": "addons"}, {"type": "addons"}],
                    }
                }
            },
            "scenarios.addon.blocks.6.type",
        ),
        (
            {"scenarios": {"balance_topup": {"blocks": [{"type": "header"}, {"type": "amount"}]}}},
            "scenarios.balance_topup.blocks",
        ),
    ],
)
def test_invalid_layouts_are_rejected_with_a_field_path(draft: dict[str, Any], path: str) -> None:
    with pytest.raises(CheckoutLayoutError) as caught:
        resolve_layout(draft, key="x")
    assert caught.value.path == path


def test_repeatable_blocks_and_card_facts() -> None:
    blocks = [
        *BASE_BLOCKS,
        {"type": "text", "view": "card", "text": {"ru": "a", "en": "b"}},
        {"type": "divider"},
        {"type": "divider", "view": "space"},
    ]
    assert len(resolve_layout({"blocks": blocks}, key="x").blocks) == 8
    duplicated = [
        *BASE_BLOCKS[:1],
        {"type": "tariffs", "show": ["image", "image"]},
        *BASE_BLOCKS[2:],
    ]
    with pytest.raises(CheckoutLayoutError):
        resolve_layout({"blocks": duplicated}, key="x")


def test_required_blocks_survive_hide_and_tariff_change_gets_its_strategy() -> None:
    layout = resolve_layout(
        {
            "blocks": BASE_BLOCKS,
            "scenarios": {
                "renewal": {"hide": ["tariffs", "promo", "methods"]},
                "tariff_change": {"hide": ["strategy", "header"], "flow": "steps"},
            },
        },
        key="x",
    )
    assert layout.scenarios["renewal"].hide == ["promo"]
    change = layout.scenarios["tariff_change"]
    # Following purchase, the Mini App adds the transition choice; nothing is stored.
    assert change.hide is None and change.flow == "steps" and change.blocks is None
    own = resolve_layout(
        {"scenarios": {"tariff_change": {"blocks": [*BASE_BLOCKS[:2], *BASE_BLOCKS[3:]]}}},
        key="x",
    )
    own_blocks = own.scenarios["tariff_change"].blocks
    assert own_blocks is not None
    # No periods in a tariff change; the transition choice is added before payment.
    assert _types(own_blocks) == ["header", "tariffs", "compare", "strategy", "methods", "summary"]
    explicit = resolve_layout(
        {"scenarios": {"tariff_change": {"blocks": [*BASE_BLOCKS, {"type": "strategy"}]}}},
        key="x",
    )
    blocks = explicit.scenarios["tariff_change"].blocks
    assert blocks is not None and "compare" not in _types(blocks)


def test_every_screen_setting_can_be_overridden_and_is_served() -> None:
    renewal = {
        "window": {"phone": "page"},
        "flow": "steps",
        "skip_single_choice": False,
        "preselect": "longest",
        "motion": "subtle",
        "density": "compact",
        "haptics": "medium",
        "typography": {"price": "l"},
    }
    layout = resolve_layout(
        {"based_on": "steps", "scenarios": {"renewal": renewal, "gift": {"haptics": "off"}}},
        key="x",
    )
    payload = layout_payload(layout)
    assert payload["scenarios"]["renewal"] == renewal, "partial typography stays partial"
    assert payload["scenarios"]["gift"] == {"haptics": "off"}
    assert payload["haptics"] == "light"


def test_screens_keep_only_the_blocks_they_can_show() -> None:
    renewal_blocks = [
        *BASE_BLOCKS[:2],
        {"type": "compare"},
        {"type": "text", "text": {"en": "Thanks"}},
        *BASE_BLOCKS[2:],
    ]
    layout = resolve_layout(
        {
            "scenarios": {
                "renewal": {"blocks": renewal_blocks, "hide": ["compare", "promo", "tariffs"]},
                "balance_topup": {"hide": ["promo", "periods"]},
                "addon": {"hide": ["strategy"]},
            }
        },
        key="x",
    )
    renewal = layout.scenarios["renewal"]
    assert renewal.blocks is not None
    # `tariffs` and `periods` are payment blocks: kept, the window skips what it cannot draw.
    assert _types(renewal.blocks) == ["header", "tariffs", "text", "periods", "methods", "summary"]
    assert renewal.hide == ["promo"]
    assert layout.scenarios["balance_topup"].hide is None
    assert layout.scenarios["addon"].hide is None
    assert "tariff_change" not in layout.scenarios


def test_haptics_default_to_silent_and_built_ins_tick_lightly() -> None:
    assert {key: builtin_layout(key).haptics for key in BUILTIN_LAYOUT_ORDER} == {
        "classic": "off",
        "steps": "light",
        "compact": "light",
        "showcase": "light",
        "poster": "light",
        "prism": "light",
    }
    stored = builtin_layout("steps").model_dump(mode="json", exclude={"haptics"})
    assert CheckoutLayout.model_validate(stored).haptics == "off"
    assert resolve_layout({"based_on": "compact"}, key="x").haptics == "light"
    for level in ("medium", "heavy"):
        assert resolve_layout({"haptics": level}, key="x").haptics == level
    typography = {"title": "xl", "price": "xl"}
    assert resolve_layout({"typography": typography}, key="x").typography.title == "xl"


def test_key_generation_is_unique_and_avoids_reserved_keys() -> None:
    assert slugify_key("  My Shop: Winter!  ") == "my-shop-winter"
    assert slugify_key("Зима") == ""
    taken = {"winter", "winter-2"}
    assert unique_layout_key(["Winter"], taken.__contains__) == "winter-3"
    assert unique_layout_key(["Зима", "showcase-copy"], taken.__contains__) == "showcase-copy"
    assert unique_layout_key(["showcase", "active"], taken.__contains__) == "showcase-2"
    assert unique_layout_key([""], taken.__contains__) == "layout"
    long_key = unique_layout_key(["x" * 60], {"x" * 40}.__contains__)
    assert long_key == "x" * 38 + "-2"


def _png(size: tuple[int, int] = (4, 4)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGBA", size, (25, 230, 140, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_asset_validation() -> None:
    png = prepare_checkout_asset(_png(), "image/png", "card.png")
    assert png.extension == "png" and png.content_type == "image/png"
    assert png.url == f"/api/checkout-layouts/assets/{png.sha256}.png"
    svg = prepare_checkout_asset(
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><rect width="1"/></svg>',
        "image/svg+xml",
        "a.svg",
    )
    assert svg.extension == "svg"
    cases = [
        (b"", "checkout_asset_invalid"),
        (b"x" * (CHECKOUT_ASSET_MAX_BYTES + 1), "checkout_asset_too_large"),
        (b"GIF89a....", "checkout_asset_unsupported"),
        (b"plain text", "checkout_asset_unsupported"),
        (b"\x89PNG\r\n\x1a\nbroken", "checkout_asset_invalid"),
        # Pillow answers a damaged chunk with SyntaxError.
        (_png().replace(b"IEND", b"\x00END"), "checkout_asset_invalid"),
        (
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "checkout_asset_invalid",
        ),
        (
            b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></svg>',
            "checkout_asset_invalid",
        ),
    ]
    for body, code in cases:
        with pytest.raises(CheckoutAssetError) as caught:
            prepare_checkout_asset(body, "image/svg+xml" if b"<svg" in body else "")
        assert caught.value.code == code, body[:20]


def test_bootstrap_config_schema_accepts_the_layout_and_null() -> None:
    required: dict[str, Any] = {
        name: field.default if not field.is_required() else _sample(field.annotation)
        for name, field in WebappBootstrapConfigOut.model_fields.items()
    }
    layout = builtin_layout("showcase").model_dump(mode="json", exclude_none=True)
    config = WebappBootstrapConfigOut.model_validate({**required, "checkoutLayout": layout})
    assert config.checkout_layout is not None and config.checkout_layout.key == "showcase"
    dumped = config.model_dump(mode="json", by_alias=True)
    assert dumped["checkoutLayout"]["key"] == "showcase"
    assert WebappBootstrapConfigOut.model_validate(required).checkout_layout is None
    assert json.dumps(dumped)


def _sample(annotation: Any) -> Any:
    return {bool: False, int: 0, str: ""}.get(annotation, [])
