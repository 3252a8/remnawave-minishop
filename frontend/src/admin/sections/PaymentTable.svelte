<script lang="ts">
  import { getPaymentsStore } from "$lib/admin/context";
  import {
    AdminBadge,
    AdminCopyableValue,
    AdminEmptyState,
    AdminPersonCell,
    AdminSelect,
    AdminSortableHeader,
    AdminTable,
    AdminTableSkeleton,
    VirtualTableRows,
  } from "$components/patterns/admin/index.js";
  import { TableHandler } from "@vincjo/datatables";
  import {
    paymentAmountDisplay,
    paymentTableLayout,
    paymentDescriptionDisplay,
    paymentDiscountDisplay,
  } from "$lib/admin/paymentTable.js";
  import { compactUserId, paymentStatusLabel } from "$lib/admin/format.js";
  import type { PaymentOut } from "$lib/admin/stores/paymentsStore";
  import type { AdminBadgeVariant } from "$components/patterns/admin/types";
  import type { AdminSortColumn } from "$lib/admin/tableSort.js";
  import PaymentPurchasesCell from "./PaymentPurchasesCell.svelte";
  import PaymentIdCell from "./PaymentIdCell.svelte";
  import PaymentProviderCell from "$components/patterns/admin/PaymentProviderCell.svelte";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  let {
    at = (key) => key,
    payments = [],
    loading = false,
    sort = "date_desc",
    skeletonRows = 8,
    emptyLabel = "",
    fmtDate = (value) => String(value || ""),
    fmtMoney = (value) => String(value),
    paymentStatusVariant = () => "muted",
    onSort = () => {},
    onOpenUserCard = () => {},
  }: {
    at?: TranslateFn;
    payments?: PaymentOut[];
    loading?: boolean;
    sort?: string;
    skeletonRows?: number;
    emptyLabel?: string;
    fmtDate?: (value: string | null | undefined) => string;
    fmtMoney?: (value: number, currency?: string | null) => string;
    paymentStatusVariant?: (status: string | null | undefined) => AdminBadgeVariant;
    onSort?: (sort: string) => void;
    onOpenUserCard?: (userId: number) => void;
  } = $props();

  const paymentsStore = getPaymentsStore();
  const paymentsTable = new TableHandler<PaymentOut>();

  function copyLabel(value: unknown): string {
    return at("copy_value", { value }, "Copy {value}");
  }

  function copyValue(value: unknown): void {
    paymentsStore.copyToClipboard(value, at("value_copied", {}, "Value copied"));
  }

  $effect(() => paymentsTable.setRows(payments));

  const paymentHeaders = $derived([
    at("id", {}, "ID"),
    at("user", {}, "User"),
    at("payments_col_purchases", {}, "Add-ons"),
    at("amount", {}, "Amount"),
    at("payments_col_discount", {}, "Discount"),
    at("provider", {}, "Provider"),
    at("description", {}, "Description"),
    at("status", {}, "Status"),
    at("date", {}, "Date"),
  ]);
  const resolvedEmptyLabel = $derived(emptyLabel || at("payments_empty", {}, "No payments"));
  const paymentSortColumns = [
    { asc: "id_asc", desc: "id_desc", defaultDirection: "desc" },
    { asc: "user_asc", desc: "user_desc", defaultDirection: "asc" },
    { asc: "amount_asc", desc: "amount_desc", defaultDirection: "desc" },
    { asc: "discount_asc", desc: "discount_desc", defaultDirection: "desc" },
    { asc: "provider_asc", desc: "provider_desc", defaultDirection: "asc" },
    { asc: "description_asc", desc: "description_desc", defaultDirection: "asc" },
    { asc: "status_asc", desc: "status_desc", defaultDirection: "asc" },
    { asc: "date_asc", desc: "date_desc", defaultDirection: "desc" },
  ] satisfies AdminSortColumn<never>[];
  const sortItems = $derived(
    paymentSortColumns.flatMap((column, index) => {
      // The third column (add-ons) has no server-side sort.
      const label = paymentHeaders[index < 2 ? index : index + 1];
      return [
        { value: column.asc, label: `${label} ↑` },
        { value: column.desc, label: `${label} ↓` },
      ];
    })
  );
</script>

{#snippet payer(p: PaymentOut)}
  {#snippet copyableId()}
    <AdminCopyableValue
      class="admin-payments-user-id"
      value={p.user_minishop_id}
      text={compactUserId(p.user_minishop_id || "")}
      copyLabel={copyLabel(p.user_minishop_id)}
      kind="user-id"
      oncopy={copyValue}
    />
  {/snippet}
  <AdminPersonCell
    user={p.user}
    fallbackName={p.user_label || ""}
    title={at("payments_open_user", {}, "Open user card")}
    details={p.user_minishop_id ? copyableId : undefined}
    onopen={() => onOpenUserCard(p.user_id)}
  />
{/snippet}

<div class="admin-payments-table-shell">
  {#if loading}
    <AdminTableSkeleton
      headers={paymentHeaders}
      rows={skeletonRows}
      rowHeight={76}
      class="admin-payments-table"
      preserveRowHeightOnMobile
      {...paymentTableLayout}
    />
  {:else if !paymentsTable.rows.length}
    <AdminEmptyState tone="card"
      ><span class="admin-muted">{resolvedEmptyLabel}</span></AdminEmptyState
    >
  {:else}
    <AdminTable class="admin-payments-table" {...paymentTableLayout}>
      <thead>
        <tr>
          <AdminSortableHeader
            label={at("id", {}, "ID")}
            column={paymentSortColumns[0]}
            currentSort={sort}
            {at}
            {onSort}
          />
          <AdminSortableHeader
            label={at("user", {}, "User")}
            column={paymentSortColumns[1]}
            currentSort={sort}
            {at}
            {onSort}
          />
          <th class="admin-payments-purchases-header">
            {at("payments_col_purchases", {}, "Add-ons")}
          </th>
          <AdminSortableHeader
            label={at("amount", {}, "Amount")}
            column={paymentSortColumns[2]}
            currentSort={sort}
            {at}
            {onSort}
          />
          <AdminSortableHeader
            label={at("payments_col_discount", {}, "Discount")}
            column={paymentSortColumns[3]}
            currentSort={sort}
            {at}
            {onSort}
          />
          <AdminSortableHeader
            label={at("provider", {}, "Provider")}
            column={paymentSortColumns[4]}
            currentSort={sort}
            {at}
            {onSort}
          />
          <AdminSortableHeader
            label={at("description", {}, "Description")}
            column={paymentSortColumns[5]}
            currentSort={sort}
            {at}
            {onSort}
          />
          <AdminSortableHeader
            label={at("status", {}, "Status")}
            column={paymentSortColumns[6]}
            currentSort={sort}
            {at}
            {onSort}
          />
          <AdminSortableHeader
            label={at("date", {}, "Date")}
            column={paymentSortColumns[7]}
            currentSort={sort}
            {at}
            {onSort}
          />
        </tr>
      </thead>
      <VirtualTableRows
        rows={paymentsTable.rows}
        colspan={9}
        rowHeight={76}
        getKey={(p) => p.payment_id}
      >
        {#snippet children(p)}
          <tr>
            <td class="admin-cell-id" data-label="ID">
              <PaymentIdCell {at} payment={p} onopen={() => paymentsStore.openPayment(p)} />
            </td>
            <td data-label={at("user", {}, "User")}>{@render payer(p)}</td>
            <td
              class="admin-cell-purchases"
              data-label={at("payments_col_purchases", {}, "Add-ons")}
            >
              <PaymentPurchasesCell payment={p} {at} />
            </td>
            <td data-label={at("amount", {}, "Amount")}>{paymentAmountDisplay(p, fmtMoney, at)}</td>
            <td data-label={at("payments_col_discount", {}, "Discount")}>
              {paymentDiscountDisplay(p, fmtMoney)}
            </td>
            <td data-label={at("provider", {}, "Provider")}>
              <PaymentProviderCell {at} provider={p.provider} />
            </td>
            <td class="admin-cell-wrap" data-label={at("description", {}, "Description")}
              >{paymentDescriptionDisplay(p, at)}</td
            >
            <td data-label={at("status", {}, "Status")}>
              <AdminBadge wrap variant={paymentStatusVariant(p.status)}
                >{paymentStatusLabel(p.status, at)}</AdminBadge
              >
            </td>
            <td data-label={at("date", {}, "Date")}>{fmtDate(p.created_at)}</td>
          </tr>
        {/snippet}
      </VirtualTableRows>
    </AdminTable>

    <div class="admin-payments-mobile-sort">
      <span>{at("sort", {}, "Sort")}</span>
      <AdminSelect
        value={sort}
        items={sortItems}
        ariaLabel={at("sort", {}, "Sort")}
        onValueChange={onSort}
      />
    </div>
    <ul class="admin-payments-mobile-list">
      {#each paymentsTable.rows as p (p.payment_id)}
        <li class="admin-payment-mobile-card" data-mobile-payment-id={p.payment_id}>
          <div class="admin-payment-mobile-head">
            {@render payer(p)}
            <span class="admin-payment-mobile-sum">
              <strong>{paymentAmountDisplay(p, fmtMoney, at)}</strong>
              <AdminBadge wrap variant={paymentStatusVariant(p.status)}
                >{paymentStatusLabel(p.status, at)}</AdminBadge
              >
            </span>
          </div>

          <div class="admin-payment-mobile-line">
            <PaymentProviderCell {at} provider={p.provider} />
            <span>{paymentDescriptionDisplay(p, at)}</span>
          </div>
          <!-- A card shows the discount only when there was one. -->
          {#if paymentDiscountDisplay(p, fmtMoney) !== "—"}
            <div class="admin-payment-mobile-line">
              <span>{at("payments_col_discount", {}, "Discount")}</span>
              <span>{paymentDiscountDisplay(p, fmtMoney)}</span>
            </div>
          {/if}
          <PaymentPurchasesCell payment={p} {at} mode="mobile" />

          <div class="admin-payment-mobile-foot">
            <PaymentIdCell {at} payment={p} compact onopen={() => paymentsStore.openPayment(p)} />
            <time datetime={p.created_at || undefined}>{fmtDate(p.created_at)}</time>
          </div>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .admin-payments-table-shell {
    container-type: inline-size;
    min-width: 0;
  }

  .admin-payments-table-shell :global(.admin-table-wrap) {
    overflow-x: auto;
  }

  .admin-payments-table-shell :global(.admin-payments-table) {
    width: 100%;
    min-width: 0;
    table-layout: fixed;
  }

  .admin-payments-table-shell :global(.admin-payments-table thead th),
  .admin-payments-table-shell :global(.admin-payments-table tbody td) {
    padding-inline: 8px;
  }

  .admin-payments-mobile-sort,
  .admin-payments-mobile-list {
    display: none;
  }

  .admin-payments-table-shell :global(.admin-payments-purchases-header) {
    white-space: normal;
    line-height: 1.25;
  }

  .admin-payments-table-shell :global(.admin-payments-user-id) {
    min-height: 24px;
    color: var(--admin-muted);
    font-family: var(--font-mono);
    font-size: 11px;
  }

  .admin-payments-table-shell :global(.admin-payments-table tbody td.admin-cell-id) {
    padding-inline: 6px;
  }

  @container (width < 920px) {
    .admin-payments-table-shell :global(.admin-table-wrap) {
      overflow-x: hidden;
    }

    .admin-payments-table-shell
      :global(.admin-table-wrap:has(.admin-payments-table:not(.admin-table-skeleton))) {
      display: none;
    }

    .admin-payments-mobile-sort {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding-bottom: 10px;
      color: var(--admin-muted);
      font-size: 12px;
    }

    .admin-payments-mobile-sort :global(.admin-select-trigger) {
      width: min(60%, 220px);
    }

    .admin-payments-mobile-list {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr));
      gap: 10px;
      width: 100%;
      min-width: 0;
      margin: 0;
      padding: 0;
      list-style: none;
    }

    .admin-payment-mobile-card {
      display: grid;
      gap: 10px;
      min-width: 0;
      padding: 12px;
      border: 1px solid var(--admin-border);
      border-radius: 12px;
      background: var(--admin-surface-2);
    }

    .admin-payment-mobile-head,
    .admin-payment-mobile-line,
    .admin-payment-mobile-foot {
      display: flex;
      align-items: center;
      gap: 9px;
      min-width: 0;
    }

    /* Who paid and how much; the rest of the card explains these two. */
    .admin-payment-mobile-head :global(.admin-user-cell) {
      flex: 1 1 auto;
    }

    .admin-payment-mobile-sum {
      display: grid;
      flex: 0 0 auto;
      justify-items: end;
      gap: 4px;
      max-width: 50%;
      text-align: right;
    }

    .admin-payment-mobile-sum strong {
      font-size: 15px;
      font-variant-numeric: tabular-nums;
    }

    .admin-payment-mobile-line {
      justify-content: space-between;
      font-size: 12px;
    }

    .admin-payment-mobile-line > span:last-child {
      min-width: 0;
      overflow-wrap: anywhere;
      color: var(--admin-muted);
      text-align: right;
    }

    .admin-payment-mobile-foot {
      justify-content: space-between;
      padding-top: 6px;
      border-top: 1px solid var(--admin-border);
      color: var(--admin-muted);
      font-size: 11px;
    }

    /* The date keeps its full width; the transaction id is what truncates. */
    .admin-payment-mobile-foot time {
      flex: 0 0 auto;
      font-variant-numeric: tabular-nums;
    }
  }
</style>
