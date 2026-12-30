<script lang="ts">
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import { onMount } from "svelte";
  import { CreditCardCheck, RefreshCw } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Badge from "$components/ui/badge.svelte";
  import { Tooltip } from "$components/ui/primitives.js";
  import {
    AdminCopyableValue,
    AdminPagination,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import PaymentProviderCell from "$components/patterns/admin/PaymentProviderCell.svelte";
  import PaymentPurchasesCell from "../../admin/sections/PaymentPurchasesCell.svelte";
  import {
    paymentAmountDisplay,
    paymentDiscountDisplay,
    paymentHistoryPurchase,
    paymentTransactionCopyValue,
    paymentTransactionId,
  } from "$lib/admin/paymentTable.js";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import { buildPaymentHistoryPath, unwrap, type ApiClient } from "$lib/webapp/publicApi.js";
  import {
    paymentHistoryStatus,
    paymentHistoryTranslate,
    type PaymentHistoryItem,
  } from "$lib/webapp/paymentHistory.js";
  import type { CopyTextAction, Translate, VoidAction } from "$lib/webapp/types.js";

  let {
    api,
    copyText,
    currentLang = "ru",
    goSettings,
    t,
  }: {
    api: ApiClient["api"];
    copyText: CopyTextAction;
    currentLang?: string;
    goSettings: VoidAction;
    t: Translate;
  } = $props();

  const pageSize = 10;
  let items = $state<PaymentHistoryItem[]>([]);
  let total = $state<number | null>(null);
  let page = $state(0);
  let loading = $state(true);
  let failed = $state(false);
  let openStatusTooltip = $state<number | null>(null);
  let list: HTMLElement;
  let listHeight = $state(0);
  let listWidth = $state(0);
  const cards = $derived(listWidth < 880);
  const tableLayout = $derived({
    appearance: "webapp",
    cards,
    layout: "fixed",
    minWidth: "0px",
    columnWidths: ["15%", "27%", "13%", "14%", "17%", "14%"],
  } as const);
  let reservation = $state({ width: 0, height: 0 });
  const reservedHeight = $derived(reservation.width === listWidth ? reservation.height : 0);
  let controller: AbortController | undefined;
  let requestSequence = 0;

  const pageCount = $derived(Math.max(1, Math.ceil((total ?? 0) / pageSize)));
  const hasPendingPayments = $derived(
    items.some((item) =>
      ["awaiting_payment", "processing", "crediting", "review"].includes(item.history_state)
    )
  );
  const at = $derived(paymentHistoryTranslate(t));
  const money = (amount: number, currency?: string | null) =>
    formatMoney(amount, currency || "RUB");
  const headers = $derived([
    t("wa_payment_history_id"),
    t("wa_payment_history_col_purchase"),
    t("wa_payment_history_amount"),
    t("wa_payment_history_provider"),
    t("wa_payment_history_status"),
    t("wa_payment_history_date"),
  ]);

  function date(value: string | null | undefined): string {
    if (!value) return "—";
    const parsed = new Date(value);
    if (!Number.isFinite(parsed.getTime())) return "—";
    return new Intl.DateTimeFormat(currentLang, {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(parsed);
  }

  function changePage(nextPage: number) {
    if (list.getBoundingClientRect().top < 0) {
      list.scrollIntoView({ block: "start", behavior: "instant" });
    }
    void loadPage(nextPage);
  }

  async function loadPage(nextPage: number, quiet = false): Promise<void> {
    if (total !== null) {
      reservation = { width: listWidth, height: Math.max(reservedHeight, listHeight) };
    }
    const sequence = ++requestSequence;
    controller?.abort();
    controller = new AbortController();
    loading = !quiet;
    if (!quiet) openStatusTooltip = null;
    failed = false;
    try {
      const result = unwrap(
        await api(buildPaymentHistoryPath(pageSize, nextPage * pageSize), {
          signal: controller.signal,
        })
      );
      if (sequence !== requestSequence) return;
      if (result.total > 0 && result.offset >= result.total) {
        await loadPage(Math.max(0, Math.ceil(result.total / pageSize) - 1));
        return;
      }
      items = result.items;
      total = result.total;
      page = Math.floor(result.offset / pageSize);
    } catch {
      if (sequence === requestSequence && !controller.signal.aborted) failed = true;
    } finally {
      if (sequence === requestSequence) loading = false;
    }
  }

  onMount(() => {
    void loadPage(0);
    const refreshPending = () => {
      if (document.visibilityState === "visible" && hasPendingPayments && !loading)
        void loadPage(page, true);
    };
    const timer = window.setInterval(refreshPending, 15000);
    window.addEventListener("focus", refreshPending);
    document.addEventListener("visibilitychange", refreshPending);
    return () => {
      requestSequence += 1;
      controller?.abort();
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshPending);
      document.removeEventListener("visibilitychange", refreshPending);
    };
  });
</script>

<main class="content with-nav payment-history-screen">
  <Card data-part="payments.heading" class="payment-history-heading">
    <ScreenHeading
      title={t("wa_payment_history_title")}
      subtitle={t("wa_payment_history_hint")}
      back={{ label: t("wa_back"), onclick: goSettings, railItem: true }}
    >
      {#snippet icon()}<CreditCardCheck />{/snippet}
      {#snippet actions()}
        <Button
          variant={cards ? "icon" : "secondary"}
          size={cards ? "icon" : "sm"}
          aria-label={t("wa_payment_history_refresh")}
          title={t("wa_payment_history_refresh")}
          disabled={loading}
          onclick={() => void loadPage(page)}
        >
          <RefreshCw size={18} />
          {#if !cards}{t("wa_payment_history_refresh")}{/if}
        </Button>
      {/snippet}
    </ScreenHeading>
  </Card>

  <section
    class={["payment-history-list", { cards }]}
    bind:this={list}
    bind:clientHeight={listHeight}
    bind:clientWidth={listWidth}
    style:min-height={`${reservedHeight}px`}
    aria-label={t("wa_payment_history_title")}
    aria-busy={loading}
  >
    <div class="payment-history-content">
      {#if loading}
        <span class="payment-history-loading-label" role="status">{t("wa_loading")}</span>
        <div class="payment-history-skeleton" inert>
          <AdminTableSkeleton {headers} rows={items.length || 3} {...tableLayout} />
        </div>
      {/if}
      <div class={["payment-history-result", { loading }]} inert={loading}>
        {#if failed}
          <Card class="payment-history-state">
            <p role="alert">{t("wa_payment_history_load_failed")}</p>
            <Button variant="secondary" onclick={() => void loadPage(page)}>{t("wa_retry")}</Button>
          </Card>
        {:else if total === 0}
          <Card class="payment-history-empty">
            <CreditCardCheck size={32} />
            <h2>{t("wa_payment_history_empty")}</h2>
            <p>{t("wa_payment_history_empty_hint")}</p>
          </Card>
        {:else if items.length}
          <AdminTable {...tableLayout}>
            <thead
              ><tr
                >{#each headers as header (header)}<th scope="col">{header}</th>{/each}</tr
              ></thead
            >
            <tbody>
              {#each items as item (item.payment_id)}
                {const status = $derived(paymentHistoryStatus(item, t))}
                {const discount = $derived(paymentDiscountDisplay(item, money))}
                {const purchase = $derived(paymentHistoryPurchase(item, at))}
                {const txDisplay = $derived(paymentTransactionId(item))}
                <tr class="ph-row" data-payment-history-id={item.payment_id}>
                  <td class="ph-id" data-label={headers[0]}>
                    <AdminCopyableValue
                      kind="payment-id"
                      value={paymentTransactionCopyValue(item)}
                      text={txDisplay}
                      copyLabel={`${t("wa_copy")} ${txDisplay}`}
                      wrap={cards}
                      oncopy={copyText}
                    />
                  </td>
                  <td
                    class="ph-description"
                    data-label={headers[1]}
                    data-empty={purchase.title || purchase.addons.length ? undefined : ""}
                  >
                    {#if purchase.title}<div>{purchase.title}</div>{/if}
                    {#if purchase.addons.length}
                      <div class="ph-purchases">
                        <PaymentPurchasesCell addons={purchase.addons} {at} mode="history" />
                      </div>
                    {:else if !purchase.title}—{/if}
                  </td>
                  <td class="ph-amount" data-label={headers[2]} data-numeric>
                    {paymentAmountDisplay(item, money, at)}
                    {#if discount !== "—"}
                      <small class="ph-discount"
                        >{t("wa_payment_history_col_discount")}: {discount}</small
                      >
                    {/if}
                  </td>
                  <td class="ph-provider" data-label={headers[3]}
                    ><PaymentProviderCell provider={item.provider} {at} wrapPhrases /></td
                  >
                  <td class="ph-status" data-label={headers[4]}>
                    <Tooltip.Root
                      open={openStatusTooltip === item.payment_id}
                      onOpenChange={(open) => {
                        if (open) openStatusTooltip = item.payment_id;
                        else if (openStatusTooltip === item.payment_id) openStatusTooltip = null;
                      }}
                      delayDuration={180}
                      disableCloseOnTriggerClick={item.history_state !== "awaiting_payment" ||
                        !item.checkout_url}
                    >
                      {#if item.history_state === "awaiting_payment" && item.checkout_url}
                        <Tooltip.Trigger>
                          {#snippet child({ props })}
                            <a
                              {...props}
                              class="payment-history-status-trigger payment-history-checkout"
                              href={item.checkout_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              data-payment-history-checkout={item.payment_id}
                            >
                              <Badge wrap variant={status.variant}>{status.label}</Badge>
                            </a>
                          {/snippet}
                        </Tooltip.Trigger>
                      {:else}
                        <Tooltip.Trigger
                          class="payment-history-status-trigger"
                          type="button"
                          onclick={() => (openStatusTooltip = item.payment_id)}
                        >
                          <Badge wrap variant={status.variant}>{status.label}</Badge>
                        </Tooltip.Trigger>
                      {/if}
                      <Tooltip.Portal>
                        <Tooltip.Content
                          class="payment-method-tooltip"
                          role="tooltip"
                          side="top"
                          sideOffset={6}
                          collisionPadding={12}
                        >
                          {status.hint}
                        </Tooltip.Content>
                      </Tooltip.Portal>
                    </Tooltip.Root>
                  </td>
                  <td class="ph-date" data-label={headers[5]}>{date(item.created_at)}</td>
                </tr>
              {/each}
            </tbody>
          </AdminTable>
        {/if}
      </div>
    </div>
    {#if total !== null && total > 0}
      <AdminPagination
        appearance="webapp"
        {page}
        {pageCount}
        {total}
        disabled={loading}
        pageLabel={t("wa_partner_pagination_page")}
        ofLabel={t("wa_partner_pagination_of")}
        totalLabel={t("wa_partner_pagination_total")}
        jumpLabel={t("wa_partner_pagination_page")}
        jumpAriaLabel={t("wa_partner_pagination_jump")}
        goLabel={t("wa_partner_pagination_go")}
        prevLabel={t("wa_partner_pagination_previous")}
        nextLabel={t("wa_partner_pagination_next")}
        onPageChange={changePage}
      />
    {/if}
  </section>
</main>

<style>
  .payment-history-screen {
    grid-template-columns: minmax(0, 1fr);
  }
  :global(.payment-history-empty p) {
    margin: 6px 0 0;
    color: var(--muted);
    line-height: 1.5;
  }
  .payment-history-list {
    scroll-margin-top: max(12px, var(--content-safe-area-top, 0px));
    min-width: 0;
  }
  .ph-id {
    font-family: var(--font-mono);
    font-weight: 600;
  }
  .ph-description > div + .ph-purchases {
    margin-top: 6px;
  }
  .payment-history-list .ph-row > .ph-amount {
    white-space: normal;
    overflow-wrap: anywhere;
  }
  .ph-discount {
    display: block;
    margin-top: 2px;
    color: var(--muted);
    font-size: 12px;
    font-weight: 500;
  }
  .payment-history-content {
    position: relative;
    min-height: 220px;
  }
  .payment-history-result.loading {
    visibility: hidden;
  }
  .payment-history-skeleton {
    position: absolute;
    inset: 0;
    overflow: hidden;
  }
  .payment-history-loading-label {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  :global(.payment-history-status-trigger) {
    display: inline-flex;
    max-width: 100%;
    padding: 0;
    border: 0;
    border-radius: var(--role-radius-pill, 999px);
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: help;
  }
  :global(.payment-history-status-trigger:focus-visible) {
    outline: 2px solid var(--accent);
    outline-offset: 3px;
  }
  :global(.payment-history-checkout) {
    text-decoration: none;
    cursor: pointer;
  }
  .payment-history-state,
  :global(.payment-history-state) {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--role-space-3, 12px);
    padding: var(--role-space-4, 16px);
  }
  :global(.payment-history-empty) {
    text-align: center;
    padding: 32px 20px;
  }
  :global(.payment-history-empty h2) {
    font-size: 18px;
  }
  .payment-history-list.cards .ph-row {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    grid-template-areas:
      "purchase purchase"
      "amount status"
      "provider date"
      "id id";
    align-items: center;
    gap: 8px 12px;
    padding: 12px 14px;
  }
  /* A payment stands on the page as a card does: with the shadow a theme gives the cards. */
  :global([data-shadow="own"]) .payment-history-list.cards .ph-row {
    box-shadow: var(--theme-shadow);
  }
  .payment-history-list.cards .ph-row > td {
    display: block;
  }
  .payment-history-list.cards .ph-row > td::before,
  .payment-history-list.cards .ph-row > td[data-empty] {
    display: none;
  }
  .cards .ph-id {
    grid-area: id;
    color: var(--muted);
    font-size: 11px;
  }
  .cards .ph-description {
    grid-area: purchase;
    font-weight: 600;
  }
  .cards .ph-amount {
    grid-area: amount;
    font-size: 16px;
    font-weight: 700;
  }
  .cards .ph-status {
    grid-area: status;
    justify-self: end;
    text-align: right;
  }
  .cards .ph-provider {
    grid-area: provider;
  }
  .cards .ph-date {
    grid-area: date;
    text-align: right;
    color: var(--muted);
    font-size: 12px;
  }
</style>
