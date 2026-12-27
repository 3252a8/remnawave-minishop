<script lang="ts">
  import { AdminButton, AdminCopyableValue } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { FileText } from "$components/ui/icons.js";
  import { getPaymentsStore } from "$lib/admin/context";
  import {
    paymentTransactionCopyValue,
    paymentTransactionId,
    type PaymentIdentityRow,
  } from "$lib/admin/paymentTable.js";

  type Props = {
    payment: PaymentIdentityRow;
    at: TranslateFn;
    onopen?: () => void;
    compact?: boolean;
  };

  let { payment, at, onopen, compact = false }: Props = $props();

  const paymentsStore = getPaymentsStore();
  const value = $derived(paymentTransactionCopyValue(payment));
</script>

<span class="admin-payment-id-actions">
  {#if onopen}
    <AdminButton
      class="admin-payment-id-btn"
      variant="ghost"
      size="icon"
      title={at("payment_detail_open")}
      aria-label={at("payment_detail_open")}
      onclick={onopen}
    >
      <FileText size={14} />
    </AdminButton>
  {/if}
  <AdminCopyableValue
    {value}
    text={paymentTransactionId(payment)}
    copyLabel={at("copy_value", { value })}
    kind="payment-id"
    wrap={compact ? false : "mobile"}
    oncopy={(text) => paymentsStore.copyToClipboard(text, at("value_copied"))}
  />
</span>

<style>
  .admin-payment-id-actions {
    display: flex;
    align-items: center;
    gap: 2px;
    min-width: 0;
    max-width: 100%;
    font-family: var(--font-mono);
    font-size: 12px;
  }

  .admin-payment-id-actions :global(.admin-payment-id-btn.admin-btn) {
    flex: 0 0 28px;
    width: 28px;
    height: 28px;
    min-width: 28px;
    min-height: 28px;
    padding: 0;
    color: var(--admin-text);
  }

  .admin-payment-id-actions :global(.admin-copyable-value) {
    margin-inline: 0;
    gap: 2px;
  }

  @media (max-width: 720px) {
    .admin-payment-id-actions :global(.admin-payment-id-btn.admin-btn) {
      flex-basis: 36px;
      height: 36px;
    }
  }
</style>
