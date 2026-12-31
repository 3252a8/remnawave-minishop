<script lang="ts">
  import { getPaymentsStore } from "$lib/admin/context";
  import { onMount } from "svelte";
  import {
    AdminButton,
    AdminField,
    AdminListToolbar,
    AdminPagination,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import { paymentProviderLabel } from "$lib/admin/paymentTable.js";
  import type { PeriodPreset } from "$lib/admin/periodFilter";
  import type { PaymentOut } from "$lib/admin/stores/paymentsStore";
  import type { AdminBadgeVariant } from "$components/patterns/admin/types";
  import { RefreshCw } from "$components/ui/icons.js";
  import DateInput from "$components/ui/date-input.svelte";
  import Input from "$components/ui/input.svelte";
  import PaymentTable from "./PaymentTable.svelte";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  let {
    at = (key) => key,
    fmtDate = (value) => String(value || ""),
    fmtMoney = (value) => String(value),
    paymentStatusVariant = () => "muted",
    onOpenUserCard = () => {},
  }: {
    at?: TranslateFn;
    fmtDate?: (value: string | null | undefined) => string;
    fmtMoney?: (value: number, currency?: string | null) => string;
    paymentStatusVariant?: (status: string | null | undefined) => AdminBadgeVariant;
    onOpenUserCard?: (userId: number) => void;
  } = $props();

  const paymentsStore = getPaymentsStore();
  let searchQuery = $state(paymentsStore.paymentsSearch);
  const PAYMENTS_PAGE_SIZE = 25;
  const payments = $derived(paymentsStore.payments as PaymentOut[]);
  const paymentsTotal = $derived(Number(paymentsStore.paymentsTotal || 0));
  const paymentsPage = $derived(Number(paymentsStore.paymentsPage || 0));
  const paymentsSort = $derived(String(paymentsStore.paymentsSort || "date_desc"));
  const paymentsLoading = $derived(Boolean(paymentsStore.paymentsLoading));
  const paymentsPageCount = $derived(
    Math.max(1, Math.ceil(Number(paymentsTotal || 0) / PAYMENTS_PAGE_SIZE))
  );

  const selection = $derived(paymentsStore.paymentsFilters);
  const filtered = $derived(
    Boolean(
      selection.status || selection.provider || selection.preset || paymentsStore.reviewReceipts
    )
  );
  const statusItems = $derived([
    { value: "", label: at("filter_all", {}, "All") },
    { value: "paid", label: at("payments_status_paid", {}, "Paid") },
    { value: "pending", label: at("payments_status_pending", {}, "Pending") },
    { value: "canceled", label: at("payments_status_canceled", {}, "Canceled or expired") },
    { value: "refunded", label: at("payments_status_refunded", {}, "Refunded") },
    { value: "failed", label: at("payments_status_failed", {}, "Failed") },
  ]);
  const providerItems = $derived([
    { value: "", label: at("filter_all", {}, "All") },
    ...paymentsStore.paymentsProviders
      .map((value) => ({ value, label: paymentProviderLabel(value, at) }))
      .sort((a, b) => a.label.localeCompare(b.label)),
  ]);
  const periodItems = $derived<{ value: PeriodPreset; label: string }[]>([
    { value: "", label: at("payments_period_all", {}, "All time") },
    { value: "today", label: at("payments_period_today", {}, "Today") },
    { value: "7d", label: at("payments_period_7d", {}, "7 days") },
    { value: "30d", label: at("payments_period_30d", {}, "30 days") },
    { value: "custom", label: at("payments_period_custom", {}, "Custom period") },
  ]);
  // Different currencies cannot be added up, so each one keeps its own sum.
  const sums = $derived(
    Object.entries(paymentsStore.paymentsAmounts)
      .sort(([, a], [, b]) => b - a)
      .map(([currency, amount]) => fmtMoney(amount, currency))
  );

  onMount(() => {
    paymentsStore.loadPayments();
  });
</script>

<AdminListToolbar
  total={paymentsTotal}
  totalLabel={at("total", {}, "Total")}
  columns={selection.preset === "custom" ? 5 : 3}
  filterBasis={selection.preset === "custom" ? undefined : "420px"}
  mobileColumns={2}
  onsubmit={() => paymentsStore.setSearch(searchQuery)}
>
  {#snippet search()}
    <Input
      type="search"
      class="input"
      bind:value={searchQuery}
      aria-label={at("payments_search_placeholder")}
      placeholder={at("payments_search_placeholder")}
    />
  {/snippet}
  {#snippet searchActions()}
    <AdminButton type="submit" variant="default" disabled={paymentsLoading}
      >{at("find", {}, "Find")}</AdminButton
    >
  {/snippet}
  {#snippet filters()}
    <AdminField label={at("status", {}, "Status")}>
      <AdminSelect
        value={selection.status}
        items={statusItems}
        ariaLabel={at("status", {}, "Status")}
        onValueChange={(status) => paymentsStore.setFilters({ status })}
      />
    </AdminField>
    <AdminField label={at("provider", {}, "Provider")}>
      <AdminSelect
        value={selection.provider}
        items={providerItems}
        ariaLabel={at("provider", {}, "Provider")}
        onValueChange={(provider) => paymentsStore.setFilters({ provider })}
      />
    </AdminField>
    <AdminField label={at("payments_period", {}, "Period")}>
      <AdminSelect
        value={selection.preset}
        items={periodItems}
        ariaLabel={at("payments_period", {}, "Period")}
        onValueChange={(preset) =>
          paymentsStore.setFilters({ preset: preset as PeriodPreset, from: "", until: "" })}
      />
    </AdminField>
    {#if selection.preset === "custom"}
      <AdminField label={at("payments_period_from", {}, "From")}>
        <DateInput
          value={selection.from}
          ariaLabel={at("payments_period_from", {}, "From")}
          locale={at("ads_calendar_locale", {}, "en")}
          clearLabel={at("ads_clear_date", {}, "Clear date")}
          onValueChange={(from) => paymentsStore.setFilters({ from })}
        />
      </AdminField>
      <AdminField label={at("payments_period_until", {}, "Until")}>
        <DateInput
          value={selection.until}
          ariaLabel={at("payments_period_until", {}, "Until")}
          locale={at("ads_calendar_locale", {}, "en")}
          clearLabel={at("ads_clear_date", {}, "Clear date")}
          onValueChange={(until) => paymentsStore.setFilters({ until })}
        />
      </AdminField>
    {/if}
  {/snippet}
  {#snippet totalDetails()}
    {#if sums.length}
      <span class="payments-sum">
        {selection.status ? at("payments_sum", {}, "Amount") : at("payments_sum_paid", {}, "Paid")}
        <strong>{sums.join(" · ")}</strong>
      </span>
    {/if}
  {/snippet}
  {#snippet actions()}
    {#if filtered}
      <AdminButton variant="ghost" disabled={paymentsLoading} onclick={paymentsStore.resetFilters}
        >{at("reset_filters", {}, "Reset filters")}</AdminButton
      >
    {/if}
    <AdminButton
      variant={paymentsStore.reviewReceipts ? "primary" : "default"}
      aria-pressed={paymentsStore.reviewReceipts}
      disabled={paymentsLoading}
      onclick={() => paymentsStore.setReviewReceipts(!paymentsStore.reviewReceipts)}
      >{at("payments_receipts_review")}</AdminButton
    >
    <AdminButton
      variant="ghost"
      disabled={paymentsLoading}
      onclick={() => paymentsStore.loadPayments({ refresh: true })}
      ><RefreshCw size={15} />{at("refresh", {}, "Refresh")}</AdminButton
    >
  {/snippet}
</AdminListToolbar>

<PaymentTable
  {at}
  {payments}
  loading={paymentsLoading}
  sort={paymentsSort}
  emptyLabel={filtered || paymentsStore.paymentsSearch
    ? at("payments_nothing_found", {}, "No payments match the filters")
    : ""}
  {fmtDate}
  {fmtMoney}
  {paymentStatusVariant}
  onSort={paymentsStore.setSort}
  {onOpenUserCard}
/>

<AdminPagination
  page={paymentsPage}
  pageCount={paymentsPageCount}
  pageLabel={at("page_short", {}, "Page")}
  ofLabel={at("pagination_of", {}, "of")}
  jumpLabel={at("page_short", {}, "Page")}
  jumpAriaLabel={at("pagination_jump_aria", {}, "Go to page")}
  goLabel={at("pagination_go", {}, "Go")}
  prevLabel={at("back", {}, "Back")}
  nextLabel={at("next", {}, "Next")}
  onPageChange={(page) => paymentsStore.setPage(page)}
/>

<style>
  .payments-sum {
    margin-left: 10px;
    color: var(--admin-muted);
    font-size: 13px;
  }

  .payments-sum strong {
    margin-left: 4px;
    color: var(--admin-text);
    font-size: 14px;
    font-variant-numeric: tabular-nums;
  }
</style>
