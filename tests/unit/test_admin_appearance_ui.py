from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APPEARANCE = REPO_ROOT / "frontend/src/admin/sections/appearance"
APPEARANCE_SECTION = REPO_ROOT / "frontend/src/admin/sections/AppearanceSection.svelte"
THEME_LOGO_CARD = APPEARANCE / "theme/ThemeLogoCard.svelte"
THEME_HOME_STEP = APPEARANCE / "theme/ThemeHomeStep.svelte"
CHECKOUT_CLASSIC_SCREEN = APPEARANCE / "checkout/CheckoutClassicScreen.svelte"
CHECKOUT_STORE_SETTINGS = REPO_ROOT / "frontend/src/lib/admin/checkoutStoreSettings.svelte.ts"
MOCK_ADMIN_FALLBACK = REPO_ROOT / "frontend/src/lib/webapp/mockApi/adminFallback.ts"
SETTINGS_SECTIONS = REPO_ROOT / "frontend/src/lib/admin/settingsSections.ts"
SETTINGS_MANIFEST = REPO_ROOT / "backend/bot/app/web/admin_settings_manifest_fields.py"


def test_the_logo_of_the_theme_editor_saves_an_unsaved_upload():
    source = THEME_LOGO_CARD.read_text(encoding="utf-8")
    helper = source[
        source.index("async function saved(") : source.index("async function uploadLogo(")
    ]

    assert "persisted === false" in helper
    assert "settings.markDirty(key, value)" in helper
    assert "settings.setFieldValue(key, value)" in helper
    assert "settings.saveSettings(undefined, { only: Object.keys(values) })" in helper
    assert "WEBAPP_FAVICON_USE_CUSTOM: true" in source
    assert "<ThemeLogoCard" in THEME_HOME_STEP.read_text(encoding="utf-8")


def test_mock_favicon_upload_persists_custom_favicon_state():
    source = MOCK_ADMIN_FALLBACK.read_text(encoding="utf-8")
    route_start = source.index('if (path === "/admin/appearance/favicon")')
    route_block = source[route_start : source.index('if (path === "/admin/backups")', route_start)]

    assert "persistDemoSettings({" in route_block
    assert "WEBAPP_FAVICON_URL: faviconUrl" in route_block
    assert "WEBAPP_FAVICON_USE_CUSTOM: true" in route_block
    assert "persisted: true" in route_block


def test_appearance_has_one_place_for_each_setting():
    # No gear on a theme's card: the look is the theme editor's; the shop's behaviour is
    # the first group of the page and nowhere in «Settings».
    section = APPEARANCE_SECTION.read_text(encoding="utf-8")
    for gone in (
        "AppearanceBehaviorSettings",
        "AppearanceBrandCard",
        "AppearanceDefaultThemeEditor",
        "AppearanceCustomThemes",
        "HomeLogoPreview",
    ):
        assert not (APPEARANCE / f"{gone}.svelte").exists()
        assert gone not in section
    manifest = SETTINGS_MANIFEST.read_text(encoding="utf-8")
    general = (APPEARANCE / "AppearanceGeneral.svelte").read_text(encoding="utf-8")
    for key in ("WEBAPP_USER_THEME_MODE_ENABLED", "WEBAPP_ADMIN_THEME_EFFECTS_ENABLED"):
        block = manifest[manifest.index(f'"{key}"') :]
        assert '"appearance"' in block[: block.index("),")]
        assert f'key: "{key}"' in general
    # The look of the sign-in buttons is set up with the sign-in methods themselves.
    assert "WEBAPP_COMPACT_LOGIN_ENABLED" not in general
    assert 'WEBAPP_COMPACT_LOGIN_ENABLED: "login_methods"' in SETTINGS_SECTIONS.read_text(
        encoding="utf-8"
    )
    # What a theme decides is not repeated there.
    for key in ("WEBAPP_COMPACT_HOME_ENABLED", "WEBAPP_REFERRAL_BONUS_LIST_COLLAPSIBLE"):
        assert key not in general


def test_classic_checkout_settings_live_in_the_template_editor():
    section = APPEARANCE_SECTION.read_text(encoding="utf-8")
    screen = CHECKOUT_CLASSIC_SCREEN.read_text(encoding="utf-8")
    store = CHECKOUT_STORE_SETTINGS.read_text(encoding="utf-8")

    for key, setter in (
        ("PAYMENT_METHODS_DISPLAY_MODE", "store.setMethodsMode"),
        ("WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED", "store.setValueAnimation"),
        ("WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT", "store.setAddonsExpanded"),
    ):
        assert f'"{key}"' in store
        assert setter in screen
        assert key not in section


def test_theme_editor_exposes_universal_home_element_visibility_controls():
    home = THEME_HOME_STEP.read_text(encoding="utf-8")

    assert '["auto", "visible", "hidden"]' in home
    assert "subscription.show." in home
