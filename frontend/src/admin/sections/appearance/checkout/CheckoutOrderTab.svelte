<script lang="ts">
  import { tick } from "svelte";
  import { Sortable } from "$components/ui/index.js";
  import {
    ChevronDown,
    ChevronRight,
    ChevronUp,
    Eye,
    Pin,
    Plus,
    Trash2,
  } from "$components/ui/icons.js";
  import type {
    CheckoutBlock,
    CheckoutBlockType,
    CheckoutDesktopWindow,
  } from "$lib/checkout/layout";
  import { isPinnedSummary } from "$lib/checkout/resolve";
  import { isRepeatableBlock } from "$lib/admin/checkoutLayoutEditorBlocks";
  import {
    addRow,
    removedBlock,
    addableBlocks,
    moveRow,
    nearestPlace,
    nextPlace,
    orderPlan,
    removeRow,
    type OrderContext,
    type OrderPlan,
    type OrderRow,
    type OrderZone,
    type RemovedBlock,
  } from "$lib/admin/checkoutOrder";
  import type { Translate } from "$lib/webapp/types";
  import { BLOCK_ICONS } from "./checkoutIcons";
  import { blockSummary, type CheckoutLabels } from "./checkoutLabels";

  // "Order" is a plan of the window from top to bottom and nothing else: what cannot
  // move has no handle, and every move offered here is seen by the customer.
  let {
    at,
    labels,
    blocks,
    context,
    language,
    desktop,
    memory,
    balance = false,
    disabled = false,
    error = null,
    onchange,
    ondelete,
    onopen,
    onpoint,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    /** The screen's stored list. */
    blocks: CheckoutBlock[];
    context: OrderContext;
    /** Own words are shown in this language of the admin. */
    language: string;
    /** Two columns on a computer draw some blocks elsewhere. */
    desktop: CheckoutDesktopWindow;
    /** Blocks taken out of this screen while the editor is open: they know their places. */
    memory: Partial<Record<CheckoutBlockType, RemovedBlock>>;
    /** The shop takes payment from the customer's balance. */
    balance?: boolean;
    disabled?: boolean;
    /** The block a server error is about. */
    error?: number | null;
    onchange: (blocks: CheckoutBlock[]) => void;
    /** Own words are gone with their block: that can be undone. */
    ondelete: (type: CheckoutBlockType, blocks: CheckoutBlock[]) => void;
    /** Leads to the look of a block. */
    onopen: (key: string, ordinal: number) => void;
    /** Shows a block in the preview. */
    onpoint: (type: CheckoutBlockType, ordinal: number) => void;
  } = $props();

  type Heading = { heading: OrderZone; number: number };
  type Item = Heading | OrderRow;
  const isHeading = (item: Item): item is Heading => "heading" in item;

  const plan = $derived(orderPlan(blocks, context));
  // Headings count as places, as the model counts them.
  const items = $derived<Item[]>(
    plan.zones.flatMap((zone, index) =>
      zone.id === "all" ? zone.rows : [{ heading: zone, number: index + 1 }, ...zone.rows]
    )
  );
  const addable = $derived(addableBlocks(blocks, context.screen));
  const columnsNote = $derived.by(() => {
    if (desktop !== "wide" && desktop !== "split") return "";
    const button = blocks[plan.button];
    const pinned = Boolean(button) && isPinnedSummary(button);
    return [
      context.flow === "steps" ? at("checkout_layout_order_no_steps") : "",
      desktop === "wide" ? at("checkout_layout_order_wide") : at("checkout_layout_order_split"),
      desktop === "wide" && pinned ? at("checkout_layout_order_wide_text") : "",
    ]
      .filter(Boolean)
      .join(" ");
  });
  let root = $state<HTMLElement | null>(null);
  let spoken = $state("");
  let pointTimer: ReturnType<typeof setTimeout> | undefined;

  // Rows keep their element while they move. A single block is known by its type,
  // whatever list it comes from; own texts have no name of their own.
  const ids = new WeakMap<CheckoutBlock, number>();
  let nextId = 0;
  function keyOf(item: Item): string {
    if (isHeading(item)) return `step-${item.heading.id}`;
    const { type } = item.block;
    if (!isRepeatableBlock(type)) return type;
    if (!ids.has(item.block)) ids.set(item.block, nextId++);
    return `${type}-${ids.get(item.block)}`;
  }
  function headingName({ heading, number }: Heading): string {
    const own = heading.id === "period" && context.screen === "addon";
    const name = own ? labels.stepAddons : labels.steps[heading.id as keyof typeof labels.steps];
    return at("checkout_layout_step_number", { number, name });
  }

  /** The rows between the fixed ones, without headings. */
  const rowsOf = (of: OrderPlan) => of.zones.flatMap((zone) => zone.rows);
  async function focusOn(selectors: string[]) {
    await tick();
    for (const selector of selectors) {
      const target = root?.querySelector<HTMLElement>(selector);
      if (!target || target.matches(":disabled")) continue;
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: "nearest" });
      return;
    }
  }

  async function move(row: OrderRow, target: number | null, control: string) {
    if (target === null || disabled) return;
    const next = moveRow(blocks, context, row.at, target);
    if (next === blocks) return;
    // A list that reads like purchase's again is dropped for purchase's own: the row
    // is found by its type and number, not by its block.
    const rows = rowsOf(orderPlan(next, context));
    const place = rows.findIndex((item) => item.block === row.block);
    const { ordinal } = rows[place] ?? row;
    onchange(next);
    await tick();
    const { type } = row.block;
    const moved = rowsOf(plan).find((item) => item.block.type === type && item.ordinal === ordinal);
    if (!moved) return;
    spoken = at("checkout_layout_moved", {
      block: labels.blocks[type],
      place: place + 1,
      total: rows.length,
    });
    onpoint(type, ordinal);
    // The pressed arrow may be gone at the edge: the other one takes over.
    const within = `[data-row="${moved.at}"]`;
    const other = control === "up" ? "down" : "up";
    await focusOn(
      control === "handle"
        ? [`.ui-sortable-item:has(${within}) .ui-sortable-handle`]
        : [`${within} [data-move="${control}"]`, `${within} [data-move="${other}"]`]
    );
  }
  function step(row: OrderRow, direction: 1 | -1) {
    const target = nextPlace(blocks, context, row.at, direction);
    void move(row, target, direction < 0 ? "up" : "down");
  }
  function remove(row: OrderRow) {
    const { type } = row.block;
    const next = removeRow(blocks, context, row.at);
    if (isRepeatableBlock(type)) return ondelete(type, next);
    memory[type] = removedBlock(blocks, context, row.at);
    onchange(next);
    void focusOn([`[data-add="${type}"]`]);
  }
  function add(type: CheckoutBlockType) {
    const added = addRow(blocks, context, type, isRepeatableBlock(type) ? undefined : memory[type]);
    onchange(added.blocks);
    // Own text is nothing yet: it starts with its words.
    if (type === "text") onopen(added.key, 0);
    else void focusOn([`[data-key="${added.key}"] [data-open-look]`]);
  }
  /** The preview follows the pointer once it rests on a row. */
  function point(row: OrderRow, event: Event) {
    clearTimeout(pointTimer);
    if (row.reason) return;
    const wait = event.type === "pointerenter" ? 160 : 0;
    pointTimer = setTimeout(() => onpoint(row.block.type, row.ordinal), wait);
  }
  $effect(() => () => clearTimeout(pointTimer));
</script>

{#snippet rowBody(row: OrderRow, under = false)}
  {const type = $derived(row.block.type)}
  {const name = $derived(labels.blocks[type])}
  {const Icon = $derived(BLOCK_ICONS[type])}
  <div
    class={["cb-order-row", { "is-unseen": Boolean(row.reason), "has-error": error === row.at }]}
    role="group"
    aria-label={name}
    data-row={row.at}
    data-key={row.key}
    data-block={type}
    onpointerenter={(event) => point(row, event)}
    onpointerleave={() => clearTimeout(pointTimer)}
    onfocusin={(event) => point(row, event)}
  >
    <Icon size={18} aria-hidden="true" />
    <button
      type="button"
      class="cb-order-name"
      data-open-look
      title={at("checkout_layout_open_look")}
      onclick={() => onopen(row.key, row.ordinal)}
    >
      <strong>{name}</strong>
      <small
        >{row.reason
          ? labels.unseen[row.reason]
          : blockSummary(labels, row.block, context.screen, language)}</small
      >
      <span class="sr-only">{at("checkout_layout_open_look")}</span>
    </button>
    <span class="cb-order-actions">
      {#if row.first}
        <span class="cb-order-pin"
          ><Pin size={14} aria-hidden="true" />{at("checkout_layout_order_first")}</span
        >
      {/if}
      {#if !disabled && (row.up || row.down)}
        <button
          type="button"
          class="cb-icon is-quiet"
          data-move="up"
          disabled={!row.up}
          aria-label={under
            ? at("checkout_layout_block_above_button_named", { block: name })
            : at("checkout_layout_block_up_named", { block: name })}
          title={at("checkout_layout_block_up")}
          onclick={() => step(row, -1)}><ChevronUp size={17} /></button
        >
        {#if !under}
          <button
            type="button"
            class="cb-icon is-quiet"
            data-move="down"
            disabled={!row.down}
            aria-label={at("checkout_layout_block_down_named", { block: name })}
            title={at("checkout_layout_block_down")}
            onclick={() => step(row, 1)}><ChevronDown size={17} /></button
          >
        {/if}
      {/if}
      {#if !disabled && row.hideable}
        {const own = $derived(isRepeatableBlock(type))}
        <button
          type="button"
          class="cb-icon"
          aria-label={at(
            own ? "checkout_layout_block_delete_named" : "checkout_layout_block_hide_named",
            { block: name }
          )}
          title={at(own ? "checkout_layout_block_delete" : "checkout_layout_block_hide")}
          onclick={() => remove(row)}
          >{#if own}<Trash2 size={16} />{:else}<Eye size={17} />{/if}</button
        >
      {/if}
      <!-- The name leads there too: this one is for the eye and the mouse. -->
      <button
        type="button"
        class="cb-icon cb-order-look"
        aria-hidden="true"
        tabindex="-1"
        title={at("checkout_layout_open_look")}
        onclick={() => onopen(row.key, row.ordinal)}><ChevronRight size={17} /></button
      >
    </span>
  </div>
{/snippet}

{#snippet pinned(type: "header" | "summary", line: string)}
  {const Icon = $derived(BLOCK_ICONS[type])}
  <div class="cb-order-fixed" data-block={type}>
    <Icon size={18} aria-hidden="true" />
    <strong>{labels.blocks[type]}</strong>
    <small><Pin size={14} aria-hidden="true" />{line}</small>
  </div>
{/snippet}

<div class="cb-order" bind:this={root}>
  <section class="cb-card cb-order-card" data-section="order" aria-label={labels.tabs.order}>
    {@render pinned("header", at("checkout_layout_order_top"))}
    <div class="cb-order-list">
      <Sortable
        {items}
        getKey={keyOf}
        handleLabel={(item: Item) =>
          isHeading(item)
            ? ""
            : at("checkout_layout_block_drag_named", { block: labels.blocks[item.block.type] })}
        fixed={(item: Item) => isHeading(item) || !(item.up || item.down)}
        snap={(from: number, to: number) => {
          const item = items[from];
          return isHeading(item) ? from : (nearestPlace(blocks, context, item.at, to) ?? from);
        }}
        step={(index: number, direction: 1 | -1) => {
          const item = items[index];
          return isHeading(item) ? null : nextPlace(blocks, context, item.at, direction);
        }}
        onReorder={(from: number, to: number) => {
          const item = items[from];
          if (!isHeading(item)) void move(item, to, "handle");
        }}
        {disabled}
        class="cb-order-item"
        containerClass="cb-order-items"
      >
        {#snippet children(item: Item)}
          {#if isHeading(item)}
            <h4 class="cb-order-step" data-step-heading={item.heading.id}>{headingName(item)}</h4>
          {:else}{@render rowBody(item)}{/if}
        {/snippet}
      </Sortable>
    </div>
    {@render pinned("summary", at("checkout_layout_order_bottom"))}
    {#if plan.after.length}
      <div class="cb-order-after">
        <h4 class="cb-order-step">{at("checkout_layout_order_under")}</h4>
        {#each plan.after as row (row.at)}{@render rowBody(row, true)}{/each}
      </div>
    {/if}
  </section>
  {#if columnsNote}<p class="cb-note" data-columns-note>{columnsNote}</p>{/if}
  {#if !disabled && addable.length}
    <div class="cb-order-add" role="group" aria-label={at("checkout_layout_block_add")}>
      <span aria-hidden="true">{at("checkout_layout_block_add")}</span>
      {#each addable as type (type)}
        <button type="button" class="cb-chip" data-add={type} onclick={() => add(type)}
          ><Plus size={15} aria-hidden="true" />{labels.blocks[type]}</button
        >
      {/each}
    </div>
  {/if}
  {#if balance && addable.includes("balance")}
    <p class="cb-note" data-balance-note>{at("checkout_layout_balance_hidden_warning")}</p>
  {/if}
  <p class="sr-only" aria-live="polite">{spoken}</p>
</div>

<style>
  .cb-order {
    position: relative;
    display: grid;
    gap: 16px;
    min-width: 0;
  }
  .cb-order > .cb-order-card {
    margin: 0;
    overflow: hidden;
  }
  .cb-order-fixed {
    display: flex;
    align-items: center;
    gap: 14px;
    min-height: 52px;
    padding: 6px 18px;
    background: var(--admin-bg);
    color: var(--admin-muted);
  }
  .cb-order-fixed[data-block="header"] {
    border-bottom: 1px solid var(--admin-border);
  }
  .cb-order-fixed[data-block="summary"] {
    border-top: 1px solid var(--admin-border);
  }
  .cb-order-fixed strong {
    min-width: 0;
    color: var(--admin-text);
    font-size: 14px;
    font-weight: 600;
  }
  .cb-order-fixed small,
  .cb-order-pin {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin-left: auto;
    color: var(--admin-muted);
    font-size: 12.5px;
    white-space: nowrap;
  }
  .cb-order-pin {
    padding-inline: 8px;
  }
  .cb-order-list {
    padding: 8px;
  }
  .cb-order-list :global(.cb-order-items) {
    gap: 0;
  }
  .cb-order-list :global(.cb-order-item) {
    display: flex;
    align-items: stretch;
    border-radius: 11px;
  }
  .cb-order-list :global(.cb-order-item > .ui-sortable-handle) {
    flex: none;
    width: 28px;
    height: auto;
    margin-right: -28px;
    z-index: 1;
  }
  /* A step begins with a line across the whole card. */
  .cb-order-step {
    margin: 0;
    color: var(--admin-muted);
    font-size: 12.5px;
    font-weight: 600;
  }
  .cb-order-list .cb-order-step {
    flex: 1;
    margin-inline: -8px;
    padding: 14px 18px 8px;
  }
  .cb-order-list :global(.cb-order-item:not(:first-child) > .cb-order-step) {
    margin-top: 8px;
    border-top: 1px solid var(--admin-border);
  }
  .cb-order-row {
    flex: 1;
    display: grid;
    grid-template-columns: 20px minmax(0, 1fr) auto;
    align-items: center;
    gap: 12px;
    min-width: 0;
    min-height: 48px;
    padding: 2px 4px 2px 38px;
    border: 1px solid transparent;
    border-radius: 11px;
    transition: background-color 140ms ease;
  }
  .cb-order-row:hover,
  .cb-order-row:focus-within {
    background: var(--admin-surface-2);
  }
  .cb-order-row.has-error {
    border-color: var(--danger);
  }
  .cb-order-row.is-unseen > :global(svg),
  .cb-order-row.is-unseen strong {
    opacity: 0.6;
  }
  .cb-order-name {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    align-content: center;
    gap: 0 10px;
    min-width: 0;
    min-height: 44px;
    padding: 0;
    border: 0;
    border-radius: 8px;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .cb-order-name:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -2px;
  }
  .cb-order-name strong {
    font-size: 14px;
    font-weight: 600;
  }
  .cb-order-name small {
    min-width: 0;
    color: var(--admin-muted);
    font-size: 13px;
    overflow-wrap: anywhere;
  }
  .cb-order-actions {
    display: flex;
    align-items: center;
  }
  .cb-icon {
    display: inline-grid;
    place-items: center;
    width: 34px;
    height: 44px;
    padding: 0;
    border: 0;
    border-radius: 9px;
    background: transparent;
    color: var(--admin-muted);
    cursor: pointer;
    transition:
      color 140ms ease,
      opacity 140ms ease;
  }
  .cb-icon:hover:not(:disabled) {
    color: var(--admin-text);
  }
  .cb-icon:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -3px;
  }
  .cb-icon:disabled {
    opacity: 0.3;
    cursor: default;
  }
  /* With a mouse the arrows come with the row under it, or with the focus. */
  @media (hover: hover) {
    .cb-order-row:not(:hover, :focus-within) .is-quiet {
      opacity: 0;
    }
  }
  .cb-order-after {
    display: grid;
    padding: 8px;
    border-top: 1px solid var(--admin-border);
  }
  .cb-order-after .cb-order-step {
    padding: 6px 10px;
  }
  .cb-order-after .cb-order-row {
    padding-left: 10px;
  }
  .cb-order-add {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .cb-order-add > span {
    margin-right: 4px;
    color: var(--admin-muted);
    font-size: 13px;
  }
  @container cb-mid (max-width: 560px) {
    .cb-order-row {
      min-height: 56px;
      gap: 8px;
      padding-left: 44px;
    }
    .cb-order-name {
      display: grid;
    }
    .cb-order-name small {
      font-size: 12px;
    }
    .cb-icon {
      width: 44px;
    }
    .cb-order-look {
      display: none;
    }
    .cb-order-list :global(.cb-order-item > .ui-sortable-handle) {
      width: 44px;
      margin-right: -44px;
    }
    .cb-order-add > span {
      flex-basis: 100%;
    }
  }
  /* Four buttons and a name do not fit 320 px with the icon too. */
  @container cb-mid (max-width: 320px) {
    .cb-order-row {
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 2px;
      padding-right: 0;
    }
    .cb-order-name small {
      font-size: 11.5px;
    }
    .cb-order-row > :global(svg) {
      display: none;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .cb-order-row,
    .cb-icon {
      transition: none;
    }
  }
</style>
