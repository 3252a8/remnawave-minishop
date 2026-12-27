<script lang="ts">
  import { adminDurationLabel } from "$lib/admin/tariffPeriods";
  import { getPaymentsStore } from "$lib/admin/context";
  import {
    CalendarDays,
    Copy,
    CreditCard,
    Database,
    Tag,
    User,
    UsersRound,
    WalletCards,
  } from "$components/ui/icons.js";
  import { AdminBadge, AdminButton, AdminCopyableValue } from "$components/patterns/admin/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { Checkbox, Textarea } from "$components/ui/index.js";
  import type { AdminPayment } from "../../lib/admin/stores/paymentsStore";
  import type { AdminBadgeVariant } from "$components/patterns/admin/types";
  import {
    paymentAmountDisplay,
    paymentDescriptionDisplay,
    paymentDiscountDisplay,
    paymentProviderLabel,
    paymentPurchaseDisplay,
    paymentTransactionCopyValue,
    paymentTransactionId,
  } from "$lib/admin/paymentTable.js";
  import { paymentStatusLabel } from "$lib/admin/format.js";
  import { isReversalReasonValid } from "$lib/admin/reversalReason.js";
  import { demoPartnerAttributionForPayment } from "$lib/webapp/mockApi/partnerProgram.js";
  import { partnerStatusVariant } from "$lib/admin/partnerProgramUi.js";
  import PaymentPurchasesCell from "./PaymentPurchasesCell.svelte";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type MetaRow = {
    label: string;
    value: unknown;
    copy?: unknown;
    href?: string | null;
    promo?: boolean;
    /** Audit rows are hidden while empty: most payments are never applied or reversed by hand. */
    optional?: boolean;
  };

  function hasMetaValue(value: unknown): boolean {
    return value !== null && value !== undefined && String(value).trim() !== "" && value !== "—";
  }

  let {
    at = (key, _params = {}, fallback = "") => fallback || key,
    fmtDate = (value) => String(value || ""),
    fmtMoney = (amount, currency) => `${amount} ${currency || ""}`.trim(),
    paymentStatusVariant = () => "muted",
    onOpenUserCard = () => {},
    onOpenPartnerCard = () => {},
    onOpenPromoCard = () => {},
  }: {
    at?: TranslateFn;
    fmtDate?: (value: string | null | undefined) => string;
    fmtMoney?: (amount: unknown, currency?: string | null) => string;
    paymentStatusVariant?: (status: string | null | undefined) => AdminBadgeVariant;
    onOpenUserCard?: (userId: number) => void;
    onOpenPartnerCard?: (partnerId: string) => void;
    onOpenPromoCard?: (promoId: number) => void;
  } = $props();

  const paymentsStore = getPaymentsStore();
  const closePayment = (): void => paymentsStore.closePayment();
  const openedPaymentId = $derived(paymentsStore.openedPaymentId as number | null);
  const openedPayment = $derived(paymentsStore.openedPayment as AdminPayment | null);
  const paymentDetailLoading = $derived(Boolean(paymentsStore.paymentDetailLoading));
  const paymentActionBusy = $derived(Boolean(paymentsStore.paymentActionBusy));
  let actionMode = $state<"finalize" | "reverse" | null>(null);
  let actionReason = $state("");
  let withoutReason = $state(false);
  let confirmPromoConflict = $state(false);
  let confirmSubscriptionEndChange = $state(false);
  let restorePromoUsage = $state(true);
  let refundToBalance = $state(true);
  const payment = $derived(
    (openedPayment ||
      (openedPaymentId ? { payment_id: openedPaymentId } : null)) as AdminPayment | null
  );
  const paymentDisplayId = $derived(paymentTransactionId(payment));
  const paymentTitleId = $derived(paymentTransactionId(payment, "short"));
  const paymentCopyId = $derived(paymentTransactionCopyValue(payment));
  const title = $derived(
    paymentDetailLoading && !openedPayment
      ? at("loading", {}, "Loading…")
      : payment
        ? at("payment_detail_title", { id: paymentTitleId }, `Payment ${paymentTitleId}`)
        : ""
  );
  const providerLabel = $derived(
    payment?.provider ? paymentProviderLabel(payment.provider, at) : ""
  );
  const receiptStatus = $derived.by(() => {
    switch (payment?.lknpd_receipt_status) {
      case "pending":
        return at("receipt_pending");
      case "sending":
        return at("receipt_sending");
      case "sent":
        return at("receipt_sent");
      case "failed":
        return at("receipt_failed");
      default:
        return "";
    }
  });
  const usesSubscriptionDays = $derived(payment?.provider === "subscription_days");
  const description = $derived(
    payment
      ? [
          providerLabel,
          payment.created_at ? fmtDate(payment.created_at) : "",
          payment.user_label || payment.user_minishop_id || "—",
        ]
          .filter(Boolean)
          .join(" · ")
      : ""
  );

  function present(value: unknown): boolean {
    return value !== null && value !== undefined && value !== "";
  }

  function display(value: unknown): string {
    return present(value) ? String(value) : "—";
  }

  function money(value: unknown, currency?: string | null): string {
    return present(value) ? fmtMoney(value, currency) : "—";
  }

  function formatGb(value: unknown): string {
    if (!present(value)) return "—";
    const n = Number(value);
    if (Number.isNaN(n)) return display(value);
    const rounded = Math.abs(n - Math.round(n)) < 1e-9 ? Math.round(n) : Math.round(n * 100) / 100;
    return `${rounded} GB`;
  }

  function formatTrafficSplit(p: AdminPayment | null): string {
    const parts: string[] = [];
    const regularGb = p?.traffic_regular_gb;
    const premiumGb = p?.traffic_premium_gb;
    if (present(regularGb)) {
      parts.push(
        at(
          "payment_detail_regular_traffic",
          { gb: formatGb(regularGb) },
          `Regular: ${formatGb(regularGb)}`
        )
      );
    }
    if (present(premiumGb)) {
      parts.push(
        at(
          "payment_detail_premium_traffic",
          { gb: formatGb(premiumGb) },
          `Premium: ${formatGb(premiumGb)}`
        )
      );
    }
    return parts.join(" · ") || "—";
  }

  function paymentDescription(p: AdminPayment | null): string {
    const raw = p?.description && String(p.description).trim();
    if (raw) return raw;
    return formatTrafficSplit(p);
  }

  function copy(value: unknown): void {
    paymentsStore.copyToClipboard(value, at("payment_detail_copied", {}, "Copied"));
  }

  function copyLabel(value: unknown): string {
    return at("copy_value", { value }, "Copy {value}");
  }

  function openPartner(): void {
    const partnerId = partnerAttribution?.partnerId;
    if (!partnerId) return;
    paymentsStore.closePayment({ skipPush: true });
    onOpenPartnerCard(partnerId);
  }

  function openUser(): void {
    const userId = Number(payment?.user_id);
    if (!Number.isFinite(userId) || userId === 0) return;
    paymentsStore.closePayment({ skipPush: true });
    onOpenUserCard(userId);
  }

  function openPromo(): void {
    const promoId = Number(payment?.promo_code_id);
    if (!Number.isFinite(promoId) || promoId <= 0) return;
    paymentsStore.closePayment({ skipPush: true });
    onOpenPromoCard(promoId);
  }

  function startAction(mode: "finalize" | "reverse"): void {
    actionMode = mode;
    actionReason = "";
    withoutReason = false;
    confirmPromoConflict = false;
    confirmSubscriptionEndChange = false;
    restorePromoUsage = true;
    refundToBalance = true;
  }

  function cancelAction(): void {
    actionMode = null;
    actionReason = "";
    withoutReason = false;
  }

  async function submitAction(): Promise<void> {
    const reason = actionReason.trim();
    if (!actionMode || !isReversalReasonValid(reason, actionMode === "reverse" && withoutReason))
      return;
    const succeeded =
      actionMode === "finalize"
        ? await paymentsStore.finalizePayment(
            reason,
            confirmPromoConflict,
            confirmSubscriptionEndChange
          )
        : await paymentsStore.reversePayment(
            reason,
            usesSubscriptionDays ? false : restorePromoUsage,
            usesSubscriptionDays ? false : refundToBalance,
            withoutReason
          );
    if (succeeded) cancelAction();
  }

  function warningLabel(code: string): string {
    if (code === "active_subscription_end_changed") {
      return at(
        "payment_warning_subscription_end_changed",
        {},
        "The subscription end date changed. Check the payment and subscription history before applying the frozen purchase to the current subscription."
      );
    }
    if (code === "entitlement_context_conflict") {
      return at(
        "payment_warning_entitlement_context_conflict",
        {},
        "The subscription or tariff no longer matches this purchase. Reconcile the payment before applying any entitlement."
      );
    }
    if (code === "promo_used_by_another_payment") {
      return at(
        "payment_warning_promo_used_by_another_payment",
        {},
        "The promo code was already used by another payment."
      );
    }
    if (code === "provider_payment_id_missing") {
      return at(
        "payment_warning_provider_payment_id_missing",
        {},
        "Provider payment ID is missing; verify the charge externally."
      );
    }
    if (code === "provider_status_not_failed") {
      return at(
        "payment_warning_provider_status_not_failed",
        {},
        "The current provider status is not a terminal failure."
      );
    }
    return at(
      "payment_warning_purchase_context_missing",
      {},
      "The immutable purchase context is incomplete."
    );
  }

  function fulfillmentSourceLabel(source: string | null | undefined): string {
    if (source === "admin") {
      return at("payment_fulfillment_source_admin", {}, "Administrator");
    }
    if (source) {
      return at("payment_fulfillment_source_provider", {}, "Payment provider");
    }
    return "—";
  }

  function offlineMethodLabel(provider: unknown, method: string | null | undefined): string {
    if (provider !== "offline") return "";
    if (method === "card") return at("user_offline_payment_method_card", {}, "Card transfer");
    if (method === "cash") return at("user_offline_payment_method_cash", {}, "Cash");
    if (method === "other") return at("user_offline_payment_method_other", {}, "Other");
    return method || "";
  }

  function reversalBlockLabel(code: string | null | undefined): string {
    if (code === "fulfillment_snapshot_missing") {
      return at(
        "payment_reversal_snapshot_missing",
        {},
        "This payment has no fulfillment snapshots and cannot be reversed safely."
      );
    }
    if (code === "payment_already_reversed") {
      return at("payment_reversal_already_reversed", {}, "This payment is already reversed.");
    }
    return at(
      "payment_reversal_not_succeeded",
      {},
      "Only successfully applied payments can be reversed."
    );
  }

  function durationText(p: AdminPayment | null): string {
    if (p?.subscription_duration_days) return adminDurationLabel(p.subscription_duration_days, at);
    const months = p?.subscription_duration_months;
    return present(months)
      ? at("payment_detail_months_count", { count: months }, `${months} mo.`)
      : "";
  }

  const paymentRows = $derived(
    (
      [
        {
          label: at("payment_detail_transaction_id", {}, "Transaction ID"),
          value: paymentDisplayId,
          copy: paymentCopyId,
        },
        {
          label: at("amount", {}, "Amount"),
          value: payment ? paymentAmountDisplay(payment, fmtMoney, at) : "—",
        },
        { label: at("status", {}, "Status"), value: paymentStatusLabel(payment?.status, at) },
        {
          label: at("date", {}, "Date"),
          value: payment?.created_at ? fmtDate(payment.created_at) : "",
        },
        {
          label: at("payment_detail_updated_at", {}, "Updated"),
          value: payment?.updated_at ? fmtDate(payment.updated_at) : "",
        },
        {
          optional: true,
          label: at("receipt_status"),
          value: receiptStatus,
        },
        {
          optional: true,
          label: at("receipt_time"),
          value: payment?.lknpd_receipt_at ? fmtDate(payment.lknpd_receipt_at) : "",
        },
        {
          optional: true,
          label: at("receipt_uuid"),
          value: payment?.lknpd_receipt_uuid,
          copy: payment?.lknpd_receipt_uuid,
        },
        {
          optional: true,
          label: at("user_offline_payment_method", {}, "Payment method"),
          value: offlineMethodLabel(payment?.provider, payment?.provider_method),
        },
        {
          optional: true,
          label: at("payment_detail_fulfillment_source", {}, "Applied by"),
          value: fulfillmentSourceLabel(payment?.fulfillment_source),
        },
        {
          optional: true,
          label: at("payment_detail_fulfilled_at", {}, "Applied at"),
          value: payment?.fulfilled_at ? fmtDate(payment.fulfilled_at) : "",
        },
        {
          optional: true,
          label: at("payment_detail_reversed_at", {}, "Reversed at"),
          value: payment?.reversed_at ? fmtDate(payment.reversed_at) : "",
        },
        {
          optional: true,
          label: at("payment_detail_fulfilled_by_admin", {}, "Applied by admin ID"),
          value: payment?.fulfilled_by_admin_id,
          copy: payment?.fulfilled_by_admin_id,
        },
        {
          optional: true,
          label: at("payment_detail_fulfillment_note", {}, "Application reason"),
          value: payment?.fulfillment_note,
        },
        {
          optional: true,
          label: at("payment_detail_reversed_by_admin", {}, "Reversed by admin ID"),
          value: payment?.reversed_by_admin_id,
          copy: payment?.reversed_by_admin_id,
        },
        {
          optional: true,
          label: at("payment_detail_reversal_note", {}, "Reversal reason"),
          value: payment?.reversal_note,
        },
        { label: at("description", {}, "Description"), value: paymentDescription(payment) },
      ] satisfies MetaRow[]
    ).filter((row: MetaRow) => !row.optional || hasMetaValue(row.value))
  );

  const providerRows = $derived(
    (
      [
        { label: at("provider", {}, "Provider"), value: providerLabel },
        {
          label: at("payment_detail_provider_payment_id", {}, "Provider ID"),
          value: payment?.provider_payment_id,
          copy: payment?.provider_payment_id,
        },
        {
          label: at("payment_detail_provider_payment_url", {}, "Payment link"),
          value: payment?.provider_payment_url,
          href: payment?.provider_payment_url,
          copy: payment?.provider_payment_url,
        },
        {
          optional: true,
          label: "YooKassa ID",
          value: payment?.yookassa_payment_id,
          copy: payment?.yookassa_payment_id,
        },
        {
          label: at("payment_detail_idempotence_key", {}, "Idempotence key"),
          value: payment?.idempotence_key,
          copy: payment?.idempotence_key,
        },
      ] satisfies MetaRow[]
    ).filter((row: MetaRow) => !row.optional || hasMetaValue(row.value))
  );

  const purchaseRows = $derived([
    {
      label: at("payment_detail_sale_mode", {}, "Sale type"),
      value:
        usesSubscriptionDays && payment
          ? paymentPurchaseDisplay(payment, at)
              .map((item) => item.label)
              .join(" · ") || paymentDescriptionDisplay(payment, at)
          : payment?.sale_mode,
    },
    { label: at("payment_detail_tariff_key", {}, "Tariff"), value: payment?.tariff_key },
    {
      label: at("payment_detail_duration_months", {}, "Period"),
      value: durationText(payment),
    },
    {
      label: at("payments_col_discount", {}, "Discount"),
      value: payment
        ? paymentDiscountDisplay(payment, (value, currency) => fmtMoney(value, currency))
        : "—",
    },
    {
      label: at("payment_detail_promo_code", {}, "Promo code"),
      value: payment?.promo_code,
      promo: Boolean(payment?.promo_code_id),
    },
  ] satisfies MetaRow[]);

  const userRows = $derived([
    { label: at("user", {}, "User"), value: payment?.user_label },
    {
      label: "ID",
      value: payment?.user_minishop_id,
      copy: payment?.user_minishop_id,
    },
    { label: "Telegram ID", value: payment?.telegram_id, copy: payment?.telegram_id },
  ] satisfies MetaRow[]);

  // Demo partner attribution is derived from the same payment rows as the
  // payments table, so the linked user, payment, and commission stay aligned.
  const partnerAttribution = $derived(demoPartnerAttributionForPayment(payment?.payment_id));
</script>

<Dialog
  open={Boolean(openedPaymentId)}
  {title}
  {description}
  closeLabel={at("close", {}, "Close")}
  onclose={closePayment}
  class="admin-dialog admin-payment-dialog"
>
  {#if payment}
    <div class="admin-payment-dialog-body">
      <aside class="admin-payment-aside">
        <div class="admin-payment-summary">
          <span class="admin-payment-icon" aria-hidden="true">
            <WalletCards size={24} />
          </span>
          <div class="admin-payment-summary-meta">
            <strong>{paymentAmountDisplay(payment, fmtMoney, at)}</strong>
            <small>{paymentDescription(payment)}</small>
            <div class="admin-payment-summary-tags">
              <AdminBadge wrap variant={paymentStatusVariant(payment.status)}
                >{paymentStatusLabel(payment.status, at)}</AdminBadge
              >
              {#if payment.provider}
                <AdminBadge variant="muted">{providerLabel}</AdminBadge>
              {/if}
              {#if payment.fulfillment_source === "admin"}
                <AdminBadge variant="warning">
                  {at("payment_manual_badge", {}, "Applied manually")}
                </AdminBadge>
              {/if}
            </div>
          </div>
        </div>

        <div class="admin-payment-stats">
          <div class="admin-payment-stat">
            <CreditCard size={15} />
            <span>{at("payment_detail_provider", {}, "Provider")}</span>
            <strong>{display(providerLabel)}</strong>
          </div>
          <div class="admin-payment-stat">
            <CalendarDays size={15} />
            <span>{at("date", {}, "Date")}</span>
            <strong>{payment.created_at ? fmtDate(payment.created_at) : "—"}</strong>
          </div>
        </div>

        <div class="admin-subsection-title">
          {at("payment_detail_user_section", {}, "User")}
        </div>
        <ul class="admin-meta-list admin-payment-meta-list">
          {#each userRows as row (row.label)}
            <li>
              <span>{row.label}</span>
              <strong class={{ "admin-meta-truncate": row.copy }}>
                {#if row.copy}
                  <AdminCopyableValue
                    value={row.copy}
                    text={display(row.value)}
                    copyLabel={copyLabel(row.copy)}
                    showIcon={false}
                    wrap
                    oncopy={copy}
                  />
                {:else}
                  {display(row.value)}
                {/if}
              </strong>
              {#if row.copy}
                <AdminButton
                  size="icon"
                  variant="icon"
                  title={at("user_copy_tooltip", {}, "Copy")}
                  aria-label={copyLabel(row.copy)}
                  onclick={() => copy(row.copy)}
                >
                  <Copy size={14} />
                </AdminButton>
              {/if}
            </li>
          {/each}
        </ul>

        <AdminButton variant="ghost" onclick={openUser} disabled={!payment.user_id}>
          <User size={14} />
          {at("payments_open_user", {}, "Open user card")}
        </AdminButton>

        {#if partnerAttribution}
          <div class="admin-subsection-title">
            {at("payment_detail_partner_section", {}, "Partner program")}
          </div>
          <ul class="admin-meta-list admin-payment-meta-list">
            <li>
              <span>{at("payment_detail_partner", {}, "Partner")}</span>
              <strong class="admin-meta-truncate">{partnerAttribution.partnerName}</strong>
            </li>
            <li>
              <span>{at("payment_detail_partner_rate", {}, "Rate")}</span>
              <strong>{partnerAttribution.rate}%</strong>
            </li>
            <li>
              <span>{at("payment_detail_partner_commission", {}, "Commission")}</span>
              <strong>{money(partnerAttribution.amount, payment.currency)}</strong>
            </li>
            <li>
              <span>{at("payment_detail_partner_commission_status", {}, "Commission status")}</span>
              <strong>
                <AdminBadge variant={partnerStatusVariant(partnerAttribution.status)}>
                  {at(
                    `partners_status_${partnerAttribution.status}`,
                    {},
                    partnerAttribution.status
                  )}
                </AdminBadge>
              </strong>
            </li>
          </ul>
          <AdminButton variant="ghost" onclick={openPartner}>
            <UsersRound size={14} />
            {at("payment_detail_open_partner", {}, "Open partner card")}
          </AdminButton>
        {/if}
      </aside>

      <main class="admin-payment-main">
        {#if paymentDetailLoading && !openedPayment}
          <p class="admin-muted">{at("loading", {}, "Loading…")}</p>
        {:else}
          <section class="admin-payment-panel">
            <div class="admin-payment-panel-head">
              <CreditCard size={16} />
              <h3>{at("payment_detail_payment_section", {}, "Payment")}</h3>
            </div>
            <ul class="admin-meta-list admin-payment-meta-list">
              {#each paymentRows as row (row.label)}
                <li>
                  <span>{row.label}</span>
                  <strong class={{ "admin-meta-truncate": row.copy }}>
                    {#if row.copy}
                      <AdminCopyableValue
                        value={row.copy}
                        text={display(row.value)}
                        copyLabel={copyLabel(row.copy)}
                        showIcon={false}
                        wrap
                        oncopy={copy}
                      />
                    {:else}
                      {display(row.value)}
                    {/if}
                  </strong>
                  {#if row.copy}
                    <AdminButton
                      size="icon"
                      variant="icon"
                      title={at("user_copy_tooltip", {}, "Copy")}
                      aria-label={copyLabel(row.copy)}
                      onclick={() => copy(row.copy)}
                    >
                      <Copy size={14} />
                    </AdminButton>
                  {/if}
                </li>
              {/each}
            </ul>
          </section>

          <section class="admin-payment-panel">
            <div class="admin-payment-panel-head">
              <Database size={16} />
              <h3>{at("payment_detail_provider_section", {}, "Provider")}</h3>
            </div>
            <ul class="admin-meta-list admin-payment-meta-list">
              {#each providerRows as row (row.label)}
                <li>
                  <span>{row.label}</span>
                  {#if row.href}
                    <a
                      class="admin-payment-meta-link admin-meta-truncate"
                      href={row.href}
                      target="_blank"
                      rel="noopener noreferrer">{display(row.value)}</a
                    >
                  {:else}
                    <strong class={{ "admin-meta-truncate": row.copy }}>
                      {#if row.copy}
                        <AdminCopyableValue
                          value={row.copy}
                          text={display(row.value)}
                          copyLabel={copyLabel(row.copy)}
                          showIcon={false}
                          wrap
                          oncopy={copy}
                        />
                      {:else}
                        {display(row.value)}
                      {/if}
                    </strong>
                  {/if}
                  {#if row.copy}
                    <AdminButton
                      size="icon"
                      variant="icon"
                      title={at("user_copy_tooltip", {}, "Copy")}
                      aria-label={copyLabel(row.copy)}
                      onclick={() => copy(row.copy)}
                    >
                      <Copy size={14} />
                    </AdminButton>
                  {/if}
                </li>
              {/each}
            </ul>
          </section>

          <section class="admin-payment-panel">
            <div class="admin-payment-panel-head">
              <Tag size={16} />
              <h3>{at("payment_detail_purchase_section", {}, "Purchase")}</h3>
            </div>
            <PaymentPurchasesCell {payment} {at} mode="detail" />
            <ul class="admin-meta-list admin-payment-meta-list">
              {#each purchaseRows as row (row.label)}
                <li>
                  <span>{row.label}</span>
                  {#if row.promo}
                    <AdminButton variant="ghost" size="sm" onclick={openPromo}>
                      {display(row.value)}
                    </AdminButton>
                  {:else}
                    <strong>{display(row.value)}</strong>
                  {/if}
                </li>
              {/each}
            </ul>
          </section>

          {#if payment.can_manual_finalize || payment.can_reverse || payment.status === "succeeded" || payment.manual_finalize_warnings?.includes("entitlement_context_conflict") || actionMode}
            <section class="admin-payment-panel admin-payment-actions-panel">
              <div class="admin-payment-panel-head">
                <Database size={16} />
                <h3>{at("payment_actions_title", {}, "Manual actions")}</h3>
              </div>

              {#if !actionMode}
                <div class="admin-payment-action-buttons admin-payment-action-buttons--triggers">
                  {#if payment.can_manual_finalize}
                    <AdminButton variant="primary" onclick={() => startAction("finalize")}>
                      {at("payment_manual_finalize", {}, "Apply payment")}
                    </AdminButton>
                  {/if}
                  {#if payment.can_reverse}
                    <AdminButton variant="danger" onclick={() => startAction("reverse")}>
                      {at("payment_reverse", {}, "Reverse payment")}
                    </AdminButton>
                  {/if}
                </div>
                {#if payment.manual_finalize_warnings?.includes("entitlement_context_conflict")}
                  <p class="admin-payment-action-unavailable">
                    {warningLabel("entitlement_context_conflict")}
                  </p>
                {/if}
                {#if payment.status === "succeeded" && !payment.can_reverse}
                  <p class="admin-payment-action-unavailable">
                    {reversalBlockLabel(payment.reversal_block_reason)}
                  </p>
                {/if}
              {:else}
                <div class="admin-payment-action-confirm">
                  <p>
                    {actionMode === "finalize"
                      ? at(
                          "payment_manual_finalize_confirm",
                          {},
                          "Apply all frozen purchase effects to this customer?"
                        )
                      : at(
                          "payment_reverse_confirm",
                          {},
                          "Reverse only the effects recorded for this payment?"
                        )}
                  </p>

                  {#if actionMode === "reverse" && usesSubscriptionDays}
                    <p class="admin-payment-action-confirm">
                      {at("payment_reverse_subscription_days", {
                        days: payment.subscription_days_spent,
                      })}
                    </p>
                  {/if}

                  {#if actionMode === "finalize" && payment.manual_finalize_warnings?.length}
                    <ul class="admin-payment-warning-list">
                      {#each payment.manual_finalize_warnings as warning (warning)}
                        <li>{warningLabel(warning)}</li>
                      {/each}
                    </ul>
                  {/if}

                  {#if actionMode === "finalize" && payment.manual_finalize_requires_promo_confirmation}
                    <label class="admin-payment-action-check">
                      <Checkbox
                        bind:checked={confirmPromoConflict}
                        ariaLabel={at("payment_manual_confirm_promo_conflict")}
                        disabled={paymentActionBusy}
                      />
                      <span>
                        {at(
                          "payment_manual_confirm_promo_conflict",
                          {},
                          "Honor the frozen promo terms and record an extra override use"
                        )}
                      </span>
                    </label>
                  {/if}

                  {#if actionMode === "finalize" && payment.manual_finalize_requires_context_confirmation}
                    <label class="admin-payment-action-check">
                      <Checkbox
                        bind:checked={confirmSubscriptionEndChange}
                        ariaLabel={at("payment_manual_confirm_subscription_end_change")}
                        disabled={paymentActionBusy}
                      />
                      <span>
                        {at(
                          "payment_manual_confirm_subscription_end_change",
                          {},
                          "I checked the history: this purchase has not been applied. Apply it to the current subscription."
                        )}
                      </span>
                    </label>
                  {/if}

                  {#if actionMode === "reverse" && payment.promo_code_id && !usesSubscriptionDays}
                    <label class="admin-payment-action-check">
                      <Checkbox
                        bind:checked={restorePromoUsage}
                        ariaLabel={at("payment_reverse_restore_promo")}
                        disabled={paymentActionBusy}
                      />
                      <span>
                        {at(
                          "payment_reverse_restore_promo",
                          {},
                          "Return this use to the promo code"
                        )}
                      </span>
                    </label>
                  {/if}

                  {#if actionMode === "reverse" && payment.sale_mode
                      ?.split("|")
                      .includes("gift") && !usesSubscriptionDays}
                    <label class="admin-payment-action-check">
                      <Checkbox
                        bind:checked={refundToBalance}
                        ariaLabel={at("payment_reverse_gift_refund")}
                      />
                      <span>{at("payment_reverse_gift_refund")}</span>
                    </label>
                    {#if refundToBalance && !payment.balance_enabled}
                      <p class="admin-payment-action-unavailable">
                        {at("payment_reverse_gift_balance_disabled")}
                      </p>
                    {/if}
                  {/if}

                  <label class="admin-payment-action-reason">
                    <span>{at("payment_action_reason", {}, "Reason")}</span>
                    <Textarea
                      rows={3}
                      maxlength={500}
                      bind:value={actionReason}
                      ariaLabel={at("payment_action_reason", {}, "Reason")}
                      placeholder={at(
                        "payment_action_reason_placeholder",
                        {},
                        "Record why this manual action is required"
                      )}
                    />
                  </label>

                  {#if actionMode === "reverse"}
                    <label class="admin-payment-action-check">
                      <Checkbox
                        bind:checked={withoutReason}
                        ariaLabel={at("payment_reverse_without_reason")}
                      />
                      <span>{at("payment_reverse_without_reason")}</span>
                    </label>
                  {/if}

                  <div class="admin-payment-action-buttons">
                    <AdminButton
                      variant="ghost"
                      disabled={paymentActionBusy}
                      onclick={cancelAction}
                    >
                      {at("cancel", {}, "Cancel")}
                    </AdminButton>
                    <AdminButton
                      variant={actionMode === "reverse" ? "danger" : "primary"}
                      disabled={paymentActionBusy ||
                        !isReversalReasonValid(
                          actionReason,
                          actionMode === "reverse" && withoutReason
                        ) ||
                        (actionMode === "finalize" &&
                          payment.manual_finalize_requires_promo_confirmation &&
                          !confirmPromoConflict) ||
                        (actionMode === "finalize" &&
                          payment.manual_finalize_requires_context_confirmation &&
                          !confirmSubscriptionEndChange)}
                      onclick={submitAction}
                    >
                      {paymentActionBusy
                        ? at("saving", {}, "Saving…")
                        : at("confirm", {}, "Confirm")}
                    </AdminButton>
                  </div>
                </div>
              {/if}
            </section>
          {/if}
        {/if}
      </main>
    </div>
  {/if}
</Dialog>

<style>
  .admin-payment-meta-link {
    color: var(--accent-readable, var(--accent));
    font-weight: 700;
  }

  .admin-payment-action-buttons {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .admin-payment-action-buttons--triggers :global(.admin-btn) {
    width: 100%;
  }

  .admin-payment-action-confirm {
    display: grid;
    gap: 12px;
  }

  .admin-payment-action-confirm p,
  .admin-payment-warning-list {
    margin: 0;
  }

  .admin-payment-warning-list {
    display: grid;
    gap: 6px;
    padding: 10px 12px 10px 28px;
    border: 1px solid color-mix(in srgb, var(--warning) 45%, transparent);
    border-radius: 10px;
    color: var(--admin-text);
    background: color-mix(in srgb, var(--warning) 10%, transparent);
  }

  .admin-payment-action-check,
  .admin-payment-action-reason {
    display: flex;
    gap: 8px;
  }

  .admin-payment-action-check {
    align-items: flex-start;
  }

  .admin-payment-action-reason {
    flex-direction: column;
    font-size: 12px;
    font-weight: 700;
  }

  .admin-payment-action-reason :global(.textarea) {
    width: 100%;
    resize: vertical;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    padding: 10px 12px;
    color: var(--admin-text);
    background: var(--admin-surface);
    font: inherit;
  }
</style>
