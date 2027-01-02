from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GIFT_FEATURE = REPO_ROOT / "frontend" / "src" / "webapp" / "gifts" / "GiftFeature.svelte"
APP_MODE_CONTENT = REPO_ROOT / "frontend" / "src" / "webapp" / "AppModeContent.svelte"
GIFT_STATE = REPO_ROOT / "frontend" / "src" / "lib" / "webapp" / "gifts.svelte.ts"
ARRIVAL_STATE = REPO_ROOT / "frontend" / "src" / "lib" / "webapp" / "arrival.svelte.ts"
ARRIVAL_FEATURE = REPO_ROOT / "frontend" / "src" / "webapp" / "arrival" / "ArrivalFeature.svelte"
APP_ACTION_RUNTIME = REPO_ROOT / "frontend" / "src" / "lib" / "webapp" / "appActionRuntime.ts"
ARRIVAL_SCREEN = REPO_ROOT / "frontend" / "src" / "webapp" / "arrival" / "ArrivalScreen.svelte"


def test_gift_list_refresh_does_not_wait_for_user_id() -> None:
    source = GIFT_FEATURE.read_text(encoding="utf-8")
    start = source.index("  $effect(() => {\n    const revision = giftState.revision;")
    end = source.index("  $effect(() => {", start + 1)
    refresh_effect = source[start:end]

    assert "if (loggedIn) {" in refresh_effect
    assert "userId" not in refresh_effect
    assert "void refreshGifts();" in refresh_effect


def test_incoming_gift_is_read_before_and_after_signing_in() -> None:
    source = ARRIVAL_FEATURE.read_text(encoding="utf-8")

    # A guest has an empty account, and the answer is asked again for the account that signed in.
    # Opening the saved link by hand asks once more; a failed answer is not asked in a loop.
    key = 'const key = [account, arrivalState.openings, next.kind, next.token].join(":");'
    assert key in source
    assert "if (requested === key) return;" in source
    assert "loadArrival(api, next, language)" in source
    assert "if (!ready || !next" in source
    assert "!account" not in source


def test_incoming_gift_is_taken_only_after_its_preview() -> None:
    source = ARRIVAL_SCREEN.read_text(encoding="utf-8")

    button_end = source.index("onclick={act}")
    button = source[source.rindex("<Button", 0, button_end) : button_end]
    assert "loading" in button
    assert "!loaded" in button


def test_successful_gift_activation_refreshes_the_account_before_the_page_is_left() -> None:
    state_source = ARRIVAL_STATE.read_text(encoding="utf-8")
    accept_start = state_source.index("export async function acceptArrival(")
    accept_end = state_source.index("export function leaveArrival(", accept_start)
    accept = state_source[accept_start:accept_end]

    # Every way out of the page stays closed until the account is fresh.
    assert (
        accept.index('"/gifts/claim"')
        < accept.index("await onaccepted();")
        < accept.rindex("arrivalState.busy = false;")
    )

    app_source = APP_MODE_CONTENT.read_text(encoding="utf-8")
    assert "onaccepted={refreshAccount}" in app_source
    refresh_start = app_source.index("const refreshAccount = ")
    refresh = app_source[refresh_start : app_source.index(";", refresh_start)]
    assert "appActions.refreshAccount()" in refresh
    runtime_source = APP_ACTION_RUNTIME.read_text(encoding="utf-8")
    # The account is read past the cache, and the screen the person is on stays.
    assert "refreshAccount: () => loadData({ fresh: true, preserveView: true })" in runtime_source


def test_gift_checkout_uses_configured_payment_method_display_mode() -> None:
    feature_source = GIFT_FEATURE.read_text(encoding="utf-8")
    app_source = APP_MODE_CONTENT.read_text(encoding="utf-8")

    gift_mount_start = app_source.index("  <GiftFeature")
    gift_mount_end = app_source.index("  />", gift_mount_start)
    assert "{paymentMethodsDisplayMode}" in app_source[gift_mount_start:gift_mount_end]

    checkout_start = feature_source.index("<PaymentCheckoutDialog")
    checkout_end = feature_source.index("/>", checkout_start)
    assert "{paymentMethodsDisplayMode}" in feature_source[checkout_start:checkout_end]


def test_guest_gift_requires_a_link_and_does_not_interrupt_a_checkout() -> None:
    state_source = GIFT_STATE.read_text(encoding="utf-8")
    app_source = APP_MODE_CONTENT.read_text(encoding="utf-8")

    assert 'const linked = linkedArrivalToken("gift");' in state_source
    # A saved gift alone does not take over the page: the visit has to begin with its link.
    assert 'entryIntent: cameByLink("gift", token, Boolean(linked))' in state_source
    assert "entryIntent: initialGift.entryIntent" in state_source

    ready_start = app_source.index("const arrivalReady = ")
    ready = app_source[ready_start : app_source.index(";", ready_start)]
    assert "!checkoutEntryRequested" in ready
    # The preview of the sign-in screen in the admin panel shows no gift either.
    assert "!previewing.on" in ready
    assert "ready={arrivalReady}" in app_source
