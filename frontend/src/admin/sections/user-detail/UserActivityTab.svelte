<script lang="ts">
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminTable,
  } from "$components/patterns/admin/index.js";
  import { FileText } from "$components/ui/icons.js";
  import { Tabs } from "$components/ui/primitives.js";
  import { paymentStatusLabel } from "$lib/admin/format.js";
  import {
    formatPaymentTrafficGb,
    paymentDescriptionDisplay,
    paymentDiscountDisplay,
    paymentTransactionId,
  } from "$lib/admin/paymentTable.js";
  import type { AdminUserDetail } from "$lib/admin/stores/usersStoreState";
  import PaymentProviderCell from "$components/patterns/admin/PaymentProviderCell.svelte";
  import type { BadgeVariant, DateFormatter, MoneyFormatter, TranslateFn } from "./userDetailTypes";

  let {
    at,
    openedUserDetail,
    fmtMoney,
    fmtDateShort,
    paymentStatusVariant,
    onOpenPaymentCard,
  }: {
    at: TranslateFn;
    openedUserDetail: AdminUserDetail;
    fmtMoney: MoneyFormatter;
    fmtDateShort: DateFormatter;
    paymentStatusVariant: (status: unknown) => BadgeVariant;
    onOpenPaymentCard: (paymentId: number) => void;
  } = $props();
</script>

<Tabs.Content value="activity" class="admin-tabs-content">
  <div class="admin-subsection-title">
    {at(
      "user_recent_payments_title",
      { count: (openedUserDetail.recent_payments || []).length },
      "Recent Payments · {count}"
    )}
  </div>
  {#if (openedUserDetail.recent_payments || []).length}
    <div class="admin-user-payments-table">
      <AdminTable class="admin-table-compact admin-user-payments-table-grid">
        <colgroup>
          <col class="admin-user-payment-col-id" />
          <col class="admin-user-payment-col-amount" />
          <col class="admin-user-payment-col-status" />
          <col class="admin-user-payment-col-date" />
          <col class="admin-user-payment-col-provider" />
          <col class="admin-user-payment-col-description" />
          <col class="admin-user-payment-col-discount" />
          <col class="admin-user-payment-col-traffic" />
          <col class="admin-user-payment-col-traffic" />
        </colgroup>
        <thead>
          <tr>
            <th>ID</th>
            <th>{at("amount", {}, "Amount")}</th>
            <th>{at("status", {}, "Status")}</th>
            <th>{at("date", {}, "Date")}</th>
            <th>{at("provider", {}, "Provider")}</th>
            <th>{at("description", {}, "Description")}</th>
            <th>{at("payments_col_discount", {}, "Discount")}</th>
            <th>{at("payments_col_traffic_regular", {}, "Main traffic")}</th>
            <th>{at("payments_col_traffic_premium", {}, "Premium traffic")}</th>
          </tr>
        </thead>
        <tbody>
          {#each openedUserDetail.recent_payments as payment (payment.payment_id)}
            {const txDisplay = $derived(paymentTransactionId(payment))}
            <tr>
              <td class="admin-cell-id" data-label="ID">
                <AdminButton
                  class="admin-payment-id-btn"
                  variant="ghost"
                  size="sm"
                  title={txDisplay || at("payment_detail_open", {}, "Open payment")}
                  aria-label={at("payment_detail_open", {}, "Open payment")}
                  onclick={() => onOpenPaymentCard(payment.payment_id)}
                >
                  <FileText size={14} />
                  <span class="admin-user-payment-id-text">{txDisplay}</span>
                </AdminButton>
              </td>
              <td data-label={at("amount", {}, "Amount")}>
                {fmtMoney(payment.amount, payment.currency)}
              </td>
              <td data-label={at("status", {}, "Status")}>
                <AdminBadge wrap variant={paymentStatusVariant(payment.status)}>
                  {paymentStatusLabel(payment.status, at)}
                </AdminBadge>
              </td>
              <td data-label={at("date", {}, "Date")}>{fmtDateShort(payment.created_at)}</td>
              <td data-label={at("provider", {}, "Provider")}>
                <PaymentProviderCell {at} provider={payment.provider} />
              </td>
              <td class="admin-cell-wrap" data-label={at("description", {}, "Description")}>
                {paymentDescriptionDisplay(payment, at)}
              </td>
              <td data-label={at("payments_col_discount", {}, "Discount")}>
                {paymentDiscountDisplay(payment, fmtMoney)}
              </td>
              <td
                class="admin-cell-traffic-gb"
                data-label={at("payments_col_traffic_regular", {}, "Main traffic")}
              >
                {formatPaymentTrafficGb(payment.traffic_regular_gb)}
              </td>
              <td
                class="admin-cell-traffic-gb"
                data-label={at("payments_col_traffic_premium", {}, "Premium traffic")}
              >
                {formatPaymentTrafficGb(payment.traffic_premium_gb)}
              </td>
            </tr>
          {/each}
        </tbody>
      </AdminTable>
    </div>
  {:else}
    <AdminEmptyState tone="card" title={at("user_no_payments", {}, "No payments")} />
  {/if}
</Tabs.Content>

<style>
  .admin-user-payments-table {
    min-width: 0;
  }

  .admin-user-payments-table :global(.admin-table-wrap) {
    overflow-x: auto;
  }

  .admin-user-payments-table :global(.admin-user-payments-table-grid) {
    min-width: 1040px;
    table-layout: fixed;
  }

  /* Two-word headers ("Main traffic") wrap instead of running into the next column. */
  .admin-user-payments-table :global(.admin-user-payments-table-grid thead th) {
    white-space: normal;
  }

  .admin-user-payments-table :global(.admin-user-payment-col-id) {
    width: 136px;
  }

  .admin-user-payments-table :global(.admin-payment-id-btn.admin-btn) {
    max-width: 100%;
    min-width: 0;
  }

  .admin-user-payment-id-text {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-family: var(--font-mono);
  }

  .admin-user-payments-table :global(.admin-user-payment-col-amount) {
    width: 92px;
  }

  .admin-user-payments-table :global(.admin-user-payment-col-status) {
    width: 104px;
  }

  .admin-user-payments-table :global(.admin-user-payment-col-date) {
    width: 112px;
  }

  .admin-user-payments-table :global(.admin-user-payment-col-provider) {
    width: 132px;
  }

  .admin-user-payments-table :global(.admin-user-payment-col-description) {
    width: 176px;
  }

  .admin-user-payments-table :global(.admin-user-payment-col-discount) {
    width: 100px;
  }

  .admin-user-payments-table :global(.admin-user-payment-col-traffic) {
    width: 116px;
  }

  @media (max-width: 720px) {
    .admin-user-payments-table :global(.admin-user-payments-table-grid) {
      min-width: 0;
    }
  }
</style>
