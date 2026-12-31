import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
USER_DETAIL = REPO_ROOT / "frontend/src/admin/sections/UserDetailPage.svelte"
USER_DETAIL_VIEW = REPO_ROOT / "frontend/src/admin/sections/user-detail/UserDetailView.svelte"
USER_ACTIVITY = REPO_ROOT / "frontend/src/admin/sections/user-detail/UserActivityTab.svelte"
USER_DETAIL_FACTS = REPO_ROOT / "frontend/src/admin/sections/user-detail/UserDetailFacts.svelte"
USER_DETAIL_CSS = REPO_ROOT / "frontend/src/admin/sections/UserDetailPage.css"
USER_ACTIONS = REPO_ROOT / "frontend/src/admin/sections/user-detail/UserActionsTab.svelte"
USER_QUICK_ACTIONS = (
    REPO_ROOT / "frontend/src/admin/sections/user-detail/UserQuickActionsBlock.svelte"
)
USER_TARIFF_ACTION = (
    REPO_ROOT / "frontend/src/admin/sections/user-detail/UserTariffActionCard.svelte"
)
USER_TRAFFIC_OVERRIDE_ACTION = (
    REPO_ROOT / "frontend/src/admin/sections/user-detail/UserTrafficOverrideActionCard.svelte"
)
USER_HWID_ACTION = (
    REPO_ROOT / "frontend/src/admin/sections/user-detail/UserHwidLimitActionCard.svelte"
)
USER_TRAFFIC_GRANT_ACTION = (
    REPO_ROOT / "frontend/src/admin/sections/user-detail/UserTrafficGrantActionCard.svelte"
)
USER_BALANCE_ACTION = (
    REPO_ROOT / "frontend/src/admin/sections/user-detail/UserBalanceActionCard.svelte"
)
USER_DIALOGS = REPO_ROOT / "frontend/src/admin/sections/user-detail/UserDetailDialogs.svelte"
PAYMENTS_SECTION = REPO_ROOT / "frontend/src/admin/sections/PaymentsSection.svelte"
PAYMENT_TABLE = REPO_ROOT / "frontend/src/admin/sections/PaymentTable.svelte"
PAYMENT_ID_CELL = REPO_ROOT / "frontend/src/admin/sections/PaymentIdCell.svelte"
PAYMENT_PURCHASES_CELL = REPO_ROOT / "frontend/src/admin/sections/PaymentPurchasesCell.svelte"
PAYMENT_DETAIL_MODAL = REPO_ROOT / "frontend/src/admin/sections/PaymentDetailModal.svelte"
TICKET_MESSAGE_BUBBLE = (
    REPO_ROOT / "frontend/src/lib/components/patterns/webapp/TicketMessageBubble.svelte"
)
TICKET_MESSAGE_IMAGE = TICKET_MESSAGE_BUBBLE.with_name("TicketMessageImage.svelte")
IMAGE_VIEWER = REPO_ROOT / "frontend/src/lib/components/ui/image-viewer.svelte"
STATS_SECTION = REPO_ROOT / "frontend/src/admin/sections/StatsSection.svelte"
ADMIN_PANEL = REPO_ROOT / "frontend/src/admin/AdminPanel.svelte"
ADMIN_PANEL_LAYOUT = REPO_ROOT / "frontend/src/admin/AdminPanelLayout.svelte"
ADMIN_LAZY_MODALS = REPO_ROOT / "frontend/src/admin/AdminLazyModals.svelte"
ADMIN_CSS = REPO_ROOT / "frontend/src/styles/admin.css"
USERS_STORE = REPO_ROOT / "frontend/src/lib/admin/stores/usersStore.svelte.ts"


def _source() -> str:
    return USER_DETAIL.read_text(encoding="utf-8")


def _view_source() -> str:
    return USER_DETAIL_VIEW.read_text(encoding="utf-8")


def _facts_source() -> str:
    return USER_DETAIL_FACTS.read_text(encoding="utf-8")


def _actions_source() -> str:
    return USER_ACTIONS.read_text(encoding="utf-8")


def _quick_actions_source() -> str:
    return USER_QUICK_ACTIONS.read_text(encoding="utf-8")


def _dialogs_source() -> str:
    return USER_DIALOGS.read_text(encoding="utf-8")


def _extend_card_markup() -> str:
    source = _quick_actions_source()
    start = source.index('class="admin-user-action-sheet admin-user-action-sheet--extend"')
    end = source.index('class="admin-reset-trial-btn"', start)
    return source[start:end]


def test_extend_subscription_controls_are_grouped_in_action_card():
    source = _quick_actions_source()
    card = _extend_card_markup()

    assert '<AdminSectionHeader title={at("user_label_extend"' in card
    assert 'class="admin-user-extend-grid"' in card
    assert "bind:value={usersStore.userExtendDays}" in card
    assert 'max="3650"' in card
    assert "items={extendTariffItems}" in card
    assert "onclick={usersStore.extendUser}" in card
    assert source.index("admin-user-action-sheet--extend") < source.index(
        'class="admin-reset-trial-btn"'
    )


def test_extend_tariff_dropdown_uses_admin_select_and_marks_current_tariff():
    source = _source()
    card = _extend_card_markup()

    assert "<AdminSelect" in card
    assert "<select" not in card.lower()
    assert 'class="admin-user-tariff-select admin-user-extend-tariff-select"' in card
    assert "function tariffSelectItem" in source
    assert "user_tariff_current_badge" in source
    assert "markCurrent: true" in source
    assert 'currentSubscriptionTariff?.billing_model === "period"' in source


def test_extend_tariff_state_accepts_configured_hidden_selection():
    source = _source()

    assert "tariffCatalogItems.filter" in source
    assert "user_tariff_hidden_badge" in source
    assert "userExtendTariffValid" in source
    assert 'usersStore.updateState({ userExtendTariffKey: "" })' in source
    assert "!userExtendTariffValid" in source
    assert "extendTariffsLoading" in source


def test_extend_action_styles_fill_the_actions_column():
    css = ADMIN_CSS.read_text(encoding="utf-8")

    assert re.search(
        r"\.admin-user-quick-actions\s*{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)",
        css,
        re.S,
    )
    assert ".admin-user-extend-grid" in css
    assert (
        "grid-template-columns: minmax(112px, 0.72fr) minmax(220px, 1.28fr) minmax(136px, auto);"
    ) in css
    assert re.search(r"\.admin-reset-trial-btn\s*{[^}]*width:\s*100%", css, re.S)


def test_inactive_tabs_override_specific_tab_display_rules():
    css = ADMIN_CSS.read_text(encoding="utf-8")
    user_detail_css = USER_DETAIL_CSS.read_text(encoding="utf-8")

    assert re.search(
        r"\.admin-tabs-root\s+\.admin-tabs-content\[data-state=\"inactive\"\]\s*{[^}]*display:\s*none",
        css,
        re.S,
    )
    assert '\n.admin-tabs-content[data-state="inactive"] {' not in css
    assert ".admin-user-detail-page .admin-user-logs-tab" in user_detail_css
    assert re.search(
        r"\.admin-user-detail-page\s+\.admin-user-logs-tab\s*{[^}]*display:\s*flex",
        user_detail_css,
        re.S,
    )


def test_extend_tariff_current_badge_is_localized():
    for language in ("ru", "en"):
        messages = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text("utf-8"))
        assert messages["admin_user_tariff_current_badge"]
        assert messages["admin_user_tariff_hidden_badge"]


def test_user_detail_links_include_install_share_link():
    source = (USER_DETAIL_FACTS.parent / "UserDetailLinks.svelte").read_text(encoding="utf-8")

    assert "openedUserDetail.install_share_url" in source
    assert "user_label_install_share" in source
    assert "user_install_share_link_copied" in source

    for language in ("ru", "en"):
        messages = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text("utf-8"))
        assert messages["admin_user_install_share_link_label"]
        assert messages["admin_user_label_install_share"]
        assert messages["admin_user_install_share_link_copied"]


def test_user_detail_shows_hwid_device_usage():
    source = (USER_DETAIL_FACTS.parent / "UserDetailStats.svelte").read_text(encoding="utf-8")

    assert 'openedUserDetail?.hwid_devices?.current_devices ?? "—"' in source
    assert "openedUserDetail?.hwid_devices?.max_devices" in source
    assert 'limit != null && limit > 0 ? limit : "∞"' in source
    assert 'at("user_hwid_devices_usage", { current, max }' in source
    assert 'at("user_label_hwid_devices"' in source

    expected = {"ru": "{current} / {max}", "en": "{current} / {max}"}
    for language, value in expected.items():
        messages = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text("utf-8"))
        assert messages["admin_user_hwid_devices_usage"] == value


def test_action_save_buttons_require_dirty_valid_state():
    actions = _actions_source()
    tariff = USER_TARIFF_ACTION.read_text(encoding="utf-8")
    traffic_override = USER_TRAFFIC_OVERRIDE_ACTION.read_text(encoding="utf-8")
    hwid = USER_HWID_ACTION.read_text(encoding="utf-8")
    grant = USER_TRAFFIC_GRANT_ACTION.read_text(encoding="utf-8")

    assert "tariffActionDirty" in actions
    assert "dirty={premiumOverrideDirty}" in actions
    assert "dirty={regularOverrideDirty}" in actions
    assert "hwidLimitDirty" in actions
    assert "draftValid={premiumOverrideDraftValid}" in actions
    assert "draftValid={regularOverrideDraftValid}" in actions
    assert "hwidLimitDraftValid" in actions
    assert "grantTrafficGbValid" in actions
    assert '"is-dirty": tariffActionDirty' in tariff
    assert '"is-dirty": dirty' in traffic_override
    assert '"is-dirty": hwidLimitDirty' in hwid
    assert "!tariffActionDirty" in tariff
    assert "!dirty" in traffic_override
    assert "!hwidLimitDirty" in hwid
    assert "!grantTrafficGbValid" in grant


def test_action_cards_surface_unsaved_state():
    source = "\n".join(
        [
            USER_TARIFF_ACTION.read_text(encoding="utf-8"),
            USER_TRAFFIC_OVERRIDE_ACTION.read_text(encoding="utf-8"),
            USER_HWID_ACTION.read_text(encoding="utf-8"),
        ]
    )

    assert "admin-action-save-controls" in source
    assert "admin-unsaved-hint" in source
    assert "user_action_unsaved_hint" in source
    assert 'at("settings_badge_dirty"' in source

    for language in ("ru", "en"):
        messages = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text("utf-8"))
        assert messages["admin_user_action_unsaved_hint"]


def test_balance_actions_select_target_and_keep_horizontal_sections_separate():
    source = USER_BALANCE_ACTION.read_text(encoding="utf-8")

    summary = source.index("balance-section-block--summary")
    adjustment = source.index("balance-section-block--adjustment")
    conversion = source.index("balance-section-block--conversion")
    history = source.index('class="balance-history"')

    assert summary < adjustment < conversion < history
    assert "resolveBalanceTarget(" in source
    assert "value={adjustmentTarget}" in source
    assert "items={adjustmentTargets}" in source
    assert "manageableTargetCount <= 1" in source
    assert "target: adjustmentTarget" in source
    assert "entry.source_id" in source
    assert "grid-template-columns:" in source

    for language in ("ru", "en"):
        messages = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text("utf-8"))
        assert messages["admin_user_balance_target"]
        assert messages["admin_user_balance_adjustment_unavailable"]
        assert messages["admin_user_balance_history_manual_adjustment"]


def test_danger_actions_stay_last_in_user_actions_tab():
    source = _actions_source()

    squad_index = source.index("<UserSquadOverridesActionCard")
    danger_index = source.index("<UserDangerActionsCard")

    assert squad_index < danger_index
    assert source[danger_index:].strip().endswith("</Tabs.Content>")


def test_user_action_saves_refresh_details_without_reopening_modal():
    store = USERS_STORE.read_text(encoding="utf-8")
    action_start = store.index("async function extendUser()")
    action_end = store.index("async function deleteUser()", action_start)
    action_block = store[action_start:action_end]

    assert "async function refreshOpenedUserDetail" in store
    assert "userTariffActionBaselineKey" in store
    assert "premiumBonusGbBaseline" in store
    assert "regularBonusGbBaseline" in store
    assert "hwidDeviceLimitBaseline" in store
    assert "await openUser(" not in action_block
    assert action_block.count("await refreshOpenedUserDetail(") >= 7
    assert "resetPremium: false" in action_block
    assert "resetRegular: false" in action_block
    assert "resetHwid: false" in action_block


def test_tariff_hwid_limit_confirm_flow_is_localized():
    modal = _source()
    tariff = USER_TARIFF_ACTION.read_text(encoding="utf-8")
    dialogs = _dialogs_source()
    store = USERS_STORE.read_text(encoding="utf-8")

    assert "tariffHwidLimitChangeAvailable" in modal
    assert "userTariffHwidConfirmOpen: true" in tariff
    assert "user_tariff_hwid_confirm_title" in dialogs
    assert "userApplyTariffHwidLimit: true" in dialogs
    assert "apply_tariff_hwid_limit" in store

    for language in ("ru", "en"):
        messages = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text("utf-8"))
        assert messages["admin_user_tariff_hwid_confirm_title"]
        assert messages["admin_user_tariff_hwid_confirm_keep"]
        assert messages["admin_user_tariff_hwid_confirm_apply"]


def test_stats_recent_payments_open_payment_and_user_cards():
    stats = STATS_SECTION.read_text(encoding="utf-8")
    table = PAYMENT_TABLE.read_text(encoding="utf-8")

    assert "<PaymentTable" in stats
    assert "payments={recentPayments}" in stats
    assert 'payment.status === "succeeded"' in stats
    assert "paymentsStore.openPayment(p)" in table
    assert "onOpenUserCard(p.user_id)" in table
    assert table.count("<PaymentIdCell") == 2
    cell = PAYMENT_ID_CELL.read_text(encoding="utf-8")
    assert "payment_detail_open" in cell
    assert "payments_open_user" in table
    assert "admin-payment-id-btn" in cell
    assert "onclick={onopen}" in cell
    # The table and the phone cards show the payer with the shared person cell.
    assert "<AdminPersonCell" in table
    assert table.count("{@render payer(p)}") == 2


def test_stats_recent_payment_user_button_stays_in_current_section():
    source = ADMIN_PANEL.read_text(encoding="utf-8")

    assert "onOpenUserCard={openSectionUserCard}" in source
    assert "const openSectionUserCard = $derived(" in source
    assert 'active === "payments"' in source
    assert "openPaymentUserCard" in source
    assert 'active === "logs"' in source
    assert "openLogsUserCard" in source


def test_user_recent_payments_open_payment_cards():
    activity = USER_ACTIVITY.read_text(encoding="utf-8")
    modal = USER_DETAIL.read_text(encoding="utf-8")
    view = USER_DETAIL_VIEW.read_text(encoding="utf-8")
    layout = ADMIN_PANEL_LAYOUT.read_text(encoding="utf-8")
    lazy_modals = ADMIN_LAZY_MODALS.read_text(encoding="utf-8")
    panel = ADMIN_PANEL.read_text(encoding="utf-8")

    assert "<PaymentIdCell" in activity
    assert "onopen={() => onOpenPaymentCard(payment.payment_id)}" in activity
    assert "{onOpenPaymentCard}" in modal
    assert "{onOpenPaymentCard}" in view
    assert "{onOpenPaymentCard}" in layout
    assert "UserDetailPageComponent" in layout
    assert "UserDetailModalComponent" not in lazy_modals
    assert "void paymentsStore.openPayment(id)" in panel


def test_payment_tables_keep_identity_and_primary_fields_visible_first():
    payments = PAYMENTS_SECTION.read_text(encoding="utf-8")
    stats = STATS_SECTION.read_text(encoding="utf-8")
    table = PAYMENT_TABLE.read_text(encoding="utf-8")
    activity = USER_ACTIVITY.read_text(encoding="utf-8")
    header = activity[activity.index("<thead>") : activity.index("</thead>")]

    assert "<PaymentTable" in payments
    assert "<PaymentTable" in stats
    assert 'class="admin-payments-table"' in table
    assert "table-layout: fixed" in table
    assert "overflow-x: auto" in table
    # The row shows both ends of the user ID and copies the whole one.
    assert "text={compactUserId(p.user_minishop_id" in table
    assert "value={p.user_minishop_id}" in table
    assert header.index('at("amount"') < header.index('at("provider"')
    assert header.index('at("status"') < header.index('at("provider"')
    assert header.index('at("date"') < header.index('at("provider"')
    assert header.index('at("provider"') < header.index('at("payments_col_traffic_regular"')


def test_payments_list_combines_purchases_for_desktop_and_mobile():
    payments = PAYMENT_TABLE.read_text(encoding="utf-8")
    purchases = PAYMENT_PURCHASES_CELL.read_text(encoding="utf-8")
    table_header = payments[payments.index("<thead>") : payments.index("</thead>")]

    assert 'at("payments_col_purchases"' in table_header
    assert 'at("payments_col_traffic_regular"' not in table_header
    assert 'at("payments_col_traffic_premium"' not in table_header
    assert payments.count("<PaymentPurchasesCell") == 2
    assert 'mode="mobile"' in payments
    assert "data-payment-purchases={mode}" in purchases


def test_payment_detail_highlights_flexible_limits_and_addons():
    detail = PAYMENT_DETAIL_MODAL.read_text(encoding="utf-8")
    purchases = PAYMENT_PURCHASES_CELL.read_text(encoding="utf-8")

    assert '<PaymentPurchasesCell {payment} {at} mode="detail" />' in detail
    assert "payment_detail_purchases_flexible_note" in purchases
    assert "payment_detail_purchase_mode_limit" in purchases
    assert "admin-payment-purchases-detail-list" in purchases
    assert "admin-payment-purchases-detail-head" not in purchases


def test_ticket_images_and_user_avatars_share_zoomable_viewer():
    bubble = TICKET_MESSAGE_BUBBLE.read_text(encoding="utf-8")
    ticket_image = TICKET_MESSAGE_IMAGE.read_text(encoding="utf-8")
    dialogs = USER_DIALOGS.read_text(encoding="utf-8")
    modal = USER_DETAIL.read_text(encoding="utf-8")
    viewer = IMAGE_VIEWER.read_text(encoding="utf-8")

    assert "<TicketMessageImage" in bubble
    assert "<ImageViewer" in ticket_image
    assert "ticket-message-image-trigger" in ticket_image
    assert "<ImageViewer" in dialogs
    assert "quality=full" in modal
    assert "handleWheel" in viewer
    assert "handleDoubleClick" in viewer
    assert "handlePointerMove" in viewer
    assert "MAX_SCALE = 5" in viewer
    for language in ("ru", "en"):
        messages = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text("utf-8"))
        assert messages["admin_image_viewer_open"]
        assert messages["admin_image_viewer_title"]
        assert messages["admin_image_viewer_close"]
        assert messages["wa_image_viewer_open"]
