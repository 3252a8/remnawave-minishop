<script lang="ts">
  import { Input, Sortable } from "$components/ui/index.js";
  import { Sliders, Undo2 } from "$components/ui/icons.js";
  import { Switch } from "$components/ui/primitives.js";
  import { AdminBadge, AdminButton } from "$components/patterns/admin/index.js";
  import {
    paymentMethodOrderItems,
    reorderVisiblePaymentMethods,
    serializePaymentMethodOrder,
    type PaymentMethodOrderItem,
  } from "$lib/admin/paymentMethodsOrder";
  import type { AdminSettingField } from "$lib/admin/settingsSections";
  import type { PaymentMethodOrderOption } from "$lib/admin/stores/settingsStore";
  import BuilderSegmented from "../../builder/BuilderSegmented.svelte";
  import PaymentMark from "./PaymentMark.svelte";
  import { buttonLabel, orderedButtonWords } from "./paymentWords";
  import { getSettingsPage } from "./settingsPage.svelte";

  // The payment buttons in the customer's order. Each row is the button's own text: it is
  // changed right here, for the place and the language chosen over the list.
  let {
    value = "",
    options = [],
    onValueChange = () => {},
  }: {
    value?: unknown;
    options?: PaymentMethodOrderOption[];
    onValueChange?: (value: string) => void;
  } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  let showDisabled = $state(false);
  const items = $derived(paymentMethodOrderItems(value, options));
  const disabledCount = $derived(items.filter((item) => item.known && !item.enabled).length);
  const visibleItems = $derived(
    showDisabled ? items : items.filter((item) => !item.known || item.enabled)
  );

  function itemKey(item: PaymentMethodOrderItem): string {
    return item.id;
  }

  function reorder(from: number, to: number): void {
    const reordered = reorderVisiblePaymentMethods(items, visibleItems, from, to);
    onValueChange(serializePaymentMethodOrder(reordered));
  }

  function statusLabel(item: PaymentMethodOrderItem): string {
    if (!item.known) return at("settings_payment_order_unknown", {}, "Unknown method");
    if (item.admin_only) return at("settings_payment_order_admin_only", {}, "Admins only");
    return item.enabled ? at("enabled", {}, "Enabled") : at("disabled", {}, "Disabled");
  }

  const wordsField = (item: PaymentMethodOrderItem) =>
    orderedButtonWords(tools, item.id).labels[
      `${page.wordsPlace}-${page.wordsLanguage === "en" ? "en" : "ru"}`
    ];
  /** What the customer reads while the field is empty: Telegram repeats the cabinet. */
  const emptyText = (item: PaymentMethodOrderItem): string =>
    page.wordsPlace === "telegram"
      ? buttonLabel(
          tools,
          orderedButtonWords(tools, item.id),
          "webapp",
          page.wordsLanguage,
          item.label
        )
      : item.label;

  /** What is typed now: an emptied field stays empty until it is left. */
  let typing = $state<{ key: string; text: string } | null>(null);
  const shownText = (item: PaymentMethodOrderItem, field: AdminSettingField): string =>
    tools.textValue(field).trim() || emptyText(item);
  /** The text the button has anyway is not kept as its own: it goes on following the default. */
  function write(item: PaymentMethodOrderItem, field: AdminSettingField, text: string): void {
    typing = { key: field.key, text };
    const next = text.trim() === emptyText(item).trim() ? "" : text;
    if (next === String(field.value ?? "")) tools.undo(field);
    else tools.set(field, next);
  }
</script>

<div class="payment-method-order">
  <div class="payment-method-order-tools">
    <BuilderSegmented
      label={at("settings_payment_order_place")}
      labelHidden
      value={page.wordsPlace}
      items={[
        { value: "webapp", label: at("settings_preview_cabinet") },
        { value: "telegram", label: "Telegram" },
      ]}
      onchange={(next) => (page.wordsPlace = next === "telegram" ? "telegram" : "webapp")}
    />
    <BuilderSegmented
      label={at("settings_payment_words_language")}
      labelHidden
      value={page.wordsLanguage}
      items={[
        { value: "ru", label: at("settings_language_ru") },
        { value: "en", label: at("settings_language_en") },
      ]}
      onchange={(next) => (page.wordsLanguage = next)}
    />
  </div>

  {#if visibleItems.length}
    <div class="payment-method-order-list">
      <Sortable
        items={visibleItems}
        class="payment-method-order-row"
        getKey={itemKey}
        handleLabel={at("settings_payment_order_drag", {}, "Drag to reorder payment button")}
        onReorder={reorder}
      >
        {#snippet children(item: PaymentMethodOrderItem)}
          {const field = $derived(wordsField(item))}
          {const place = $derived(page.paymentButton(item.id))}
          <PaymentMark provider={place?.provider} name={item.provider_label} size={28} />
          <div class="payment-method-order-copy">
            {#if field}
              <Input
                class="input"
                type="text"
                aria-label={at("settings_payment_order_text", { name: item.label })}
                placeholder={emptyText(item)}
                value={typing?.key === field.key ? typing.text : shownText(item, field)}
                oninput={(event) => write(item, field, event.currentTarget.value)}
                onblur={() => (typing = null)}
              />
            {:else}<strong>{item.label}</strong>{/if}
            <div class="payment-method-order-line">
              <small>
                {#if item.known && item.provider_label !== item.id}
                  <span class="payment-method-order-system">{`${item.provider_label} · `}</span>
                {/if}
                <code>{page.showKeys && field ? field.key : item.id}</code>
                <!-- Most buttons are simply on: the badge is for what differs. -->
                {#if !item.enabled || item.admin_only || !item.known}
                  <AdminBadge variant={item.known ? "muted" : "warning"}
                    >{statusLabel(item)}</AdminBadge
                  >
                {/if}
              </small>
              {#if field && tools.dirty(field.key)}
                <AdminButton
                  size="sm"
                  variant="ghost"
                  class="setting-line-back"
                  title={at("settings_undo_hint")}
                  aria-label={at("settings_undo_named", { name: item.label })}
                  onclick={() => tools.undo(field)}
                  ><Undo2 size={14} aria-hidden="true" /><span class="payment-method-order-undo"
                    >{at("settings_undo")}</span
                  ></AdminButton
                >
              {/if}
            </div>
          </div>
          {#if place}
            <AdminButton
              size="icon"
              variant="ghost"
              class="payment-method-order-open"
              title={at("settings_payment_order_open")}
              aria-label={`${item.label}: ${at("settings_payment_order_open")}`}
              onclick={() => page.openPath(place.path)}><Sliders size={15} /></AdminButton
            >
          {/if}
        {/snippet}
      </Sortable>
    </div>
  {:else}
    <p class="payment-method-order-empty">
      {at("settings_payment_order_empty")}
    </p>
  {/if}

  {#if disabledCount}<label class="payment-method-order-filter">
      <Switch.Root
        aria-label={at("settings_payment_order_show_disabled")}
        checked={showDisabled}
        onCheckedChange={(checked) => (showDisabled = checked)}
        class="admin-switch-root"
      >
        <Switch.Thumb class="admin-switch-thumb" />
      </Switch.Root>
      <span>
        {at("settings_payment_order_show_disabled")}
        <small>{disabledCount}</small>
      </span>
    </label>{/if}
</div>

<style>
  .payment-method-order {
    display: grid;
    flex: 1 1 100%;
    gap: 12px;
    width: 100%;
    min-width: 0;
  }

  .payment-method-order-tools {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(210px, 100%), 1fr));
    gap: 8px 12px;
  }

  .payment-method-order-filter {
    display: flex;
    align-items: center;
    gap: 9px;
    width: fit-content;
    max-width: 100%;
    color: var(--admin-text);
    font-size: 12px;
    cursor: pointer;
  }

  .payment-method-order-filter > span {
    display: flex;
    align-items: baseline;
    gap: 7px;
    min-width: 0;
  }

  .payment-method-order-filter small {
    color: var(--admin-muted);
    white-space: nowrap;
  }

  .payment-method-order-list {
    min-width: 0;
  }

  .payment-method-order-list :global(.payment-method-order-row) {
    display: grid;
    grid-template-columns: 24px auto minmax(0, 1fr) auto;
    gap: 8px;
    align-items: center;
    padding: 8px;
    border: 1px solid var(--admin-border);
    background: color-mix(in srgb, var(--admin-surface-2) 70%, transparent);
  }

  .payment-method-order-copy {
    display: grid;
    gap: 5px;
    min-width: 0;
  }

  .payment-method-order-copy > :global(.input) {
    width: 100%;
  }

  .payment-method-order-copy strong {
    color: var(--admin-text);
    font-size: 13px;
    line-height: 1.3;
  }

  .payment-method-order-line {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    min-width: 0;
    padding-left: 2px;
  }

  /* The row keeps its height while its text is being changed. */
  .payment-method-order-line > :global(.setting-line-back) {
    flex: none;
    margin-block: -12px;
  }

  .payment-method-order-copy small {
    min-width: 0;
    color: var(--admin-muted);
    font-size: 11px;
    overflow-wrap: anywhere;
  }

  .payment-method-order-copy code {
    color: var(--admin-dim);
    font-family: var(--font-mono);
  }

  .payment-method-order-copy small > :global(.admin-badge) {
    margin-left: 4px;
  }

  /* A phone gives the text the whole width: the way to the editor goes down to the line below. */
  @media (max-width: 560px) {
    .payment-method-order-list :global(.payment-method-order-row) {
      grid-template-areas: "grip mark text text" "grip mark line open";
      gap: 5px 8px;
    }

    .payment-method-order-list :global(.payment-method-order-row > :first-child) {
      grid-area: grip;
    }

    .payment-method-order-list :global(.payment-mark) {
      grid-area: mark;
    }

    .payment-method-order-list :global(.payment-method-order-open) {
      grid-area: open;
      margin-block: -6px;
    }

    .payment-method-order-copy {
      display: contents;
    }

    .payment-method-order-copy > :global(:first-child) {
      grid-area: text;
    }

    .payment-method-order-line {
      grid-area: line;
    }

    .payment-method-order-undo {
      display: none;
    }
  }

  /* The logo names the system where its name does not fit. */
  @media (max-width: 360px) {
    .payment-method-order-system {
      display: none;
    }
  }

  .payment-method-order-empty {
    margin: 0;
    padding: 12px;
    border: 1px dashed var(--admin-border-strong);
    border-radius: 8px;
    color: var(--admin-muted);
    font-size: 12px;
    text-align: center;
  }
</style>
