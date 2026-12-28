<script lang="ts">
  import { tick } from "svelte";
  import { ChevronDown } from "$components/ui/icons.js";
  import {
    type CheckoutBlock,
    type CheckoutBlockType,
    type TariffCardFact,
  } from "$lib/checkout/layout";
  import type { ResolvedCheckout } from "$lib/checkout/resolve";
  import {
    blockKeys,
    offersCardAlign,
    tryBlockView,
    updateBlock,
    type KeptMark,
  } from "$lib/admin/checkoutLayoutEditorBlocks";
  import { orderPlan, type OrderContext, type OrderRow } from "$lib/admin/checkoutOrder";
  import { hasOrderColumn, isPictured, type CheckoutScreenPatch } from "$lib/admin/checkoutScreens";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import type { CheckoutStoreSettings } from "$lib/admin/checkoutStoreSettings.svelte";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutBlockLook from "./CheckoutBlockLook.svelte";
  import { BLOCK_ICONS } from "./checkoutIcons";
  import { blockSummary, type CheckoutLabels } from "./checkoutLabels";

  // "Look": the size of the words, then the parts of the window in the order the
  // customer meets them. One part is open at a time and is shown in the preview.
  let {
    at,
    labels,
    values,
    blocks,
    context,
    language,
    open = $bindable<string | null>(null),
    visit,
    looks,
    known,
    soldMonths = null,
    store = null,
    disabled = false,
    error = null,
    onchange,
    onpatch,
    onpoint,
    ondescription,
    ontariff,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    values: ResolvedCheckout;
    /** The screen's stored list. */
    blocks: CheckoutBlock[];
    context: OrderContext;
    /** Own words are shown in this language of the admin. */
    language: string;
    /** The open part, by what it is: its place may change under the hand. */
    open?: string | null;
    /** What a view brought along on this screen, to be taken back with it. */
    visit: { mark: KeptMark | null };
    /** The shop's tariffs as they look now. */
    looks: readonly TariffLook[];
    /** The facts they have something to say for. */
    known: ReadonlySet<TariffCardFact>;
    soldMonths?: readonly number[] | null;
    store?: CheckoutStoreSettings | null;
    disabled?: boolean;
    /** The block a server error is about. */
    error?: number | null;
    onchange: (blocks: CheckoutBlock[]) => void;
    onpatch: (patch: CheckoutScreenPatch) => void;
    onpoint: (type: CheckoutBlockType, ordinal: number) => void;
    ondescription?: () => void;
    ontariff: (key: string) => void;
  } = $props();

  const screen = $derived(context.screen);
  const id = $props.id();
  type Part = { at: number; key: string; block: CheckoutBlock; ordinal: number; unseen: string };
  const parts = $derived.by<Part[]>(() => {
    const plan = orderPlan(blocks, context);
    // Limits that are on the tariff itself have no look of their own.
    const drawn = (row: OrderRow) => row.reason !== "limits_in_current" || row.at === error;
    const after = plan.after.filter(drawn);
    const zones = plan.zones.flatMap((zone) => zone.rows).filter(drawn);
    const rows = [...zones, ...after].map((row) => ({
      at: row.at,
      key: row.key,
      block: row.block,
      ordinal: row.ordinal,
      unseen: row.reason ? labels.unseen[row.reason] : "",
    }));
    const keys = blockKeys(blocks);
    const fixed = (index: number) =>
      index < 0
        ? []
        : [{ at: index, key: keys[index], block: blocks[index], ordinal: 0, unseen: "" }];
    const below = rows.splice(zones.length);
    return [...fixed(plan.header), ...rows, ...fixed(plan.button), ...below];
  });
  // One setting for every card of a screen: it stands with the first part that has cards.
  const aligned = $derived(
    parts.find((part) => offersCardAlign([part.block], screen) && !part.unseen)?.at ?? null
  );

  function toggle(part: Part) {
    open = open === part.key ? null : part.key;
    if (open !== null && !part.unseen) onpoint(part.block.type, part.ordinal);
  }
  /** A part that was not seen until now (an own text got its words) is shown at once. */
  async function change(part: Part, next: CheckoutBlock[]) {
    onchange(next);
    if (!part.unseen) return;
    await tick();
    const now = parts.find((item) => item.key === part.key);
    if (now && !now.unseen) onpoint(now.block.type, now.ordinal);
  }
</script>

<section class="cb-card cb-parts" data-section="parts" aria-label={at("checkout_layout_parts")}>
  {#each parts as part (part.key)}
    {const Icon = $derived(BLOCK_ICONS[part.block.type])}
    {const opened = $derived(open === part.key)}
    <div
      class={["cb-part", { "is-open": opened, "has-error": error === part.at }]}
      data-part={part.key}
      data-block={part.block.type}
    >
      <h4>
        <button
          type="button"
          class="cb-part-head"
          aria-expanded={opened}
          aria-controls={`${id}-${part.key}`}
          onclick={() => toggle(part)}
        >
          <Icon size={18} aria-hidden="true" />
          <strong>{labels.blocks[part.block.type]}</strong>
          <span>{part.unseen || blockSummary(labels, part.block, screen, language)}</span>
          <ChevronDown size={17} aria-hidden="true" />
        </button>
      </h4>
      {#if opened}
        <div class="cb-part-body" id={`${id}-${part.key}`}>
          <CheckoutBlockLook
            {at}
            {labels}
            {screen}
            block={part.block}
            align={aligned === part.at ? values.typography.card_align : null}
            lead={values.surface.lead}
            {looks}
            {known}
            pictured={isPictured(values.backdrop)}
            wide={hasOrderColumn(values)}
            {soldMonths}
            {store}
            {disabled}
            onview={(view) => {
              const tried = tryBlockView(blocks, part.at, view, screen, visit.mark);
              visit.mark = tried.kept;
              void change(part, tried.blocks);
            }}
            onchange={(patch) => change(part, updateBlock(blocks, part.at, patch))}
            onalign={(align) => onpatch({ typography: { card_align: align } })}
            {ondescription}
            {ontariff}
          />
        </div>
      {/if}
    </div>
  {/each}
</section>

<style>
  .cb-parts {
    overflow: clip;
  }
  .cb-part + .cb-part {
    border-top: 1px solid var(--admin-border);
  }
  .cb-part.has-error {
    box-shadow: inset 3px 0 0 var(--danger);
  }
  .cb-part h4 {
    margin: 0;
  }
  .cb-part-head {
    display: grid;
    grid-template-columns: 20px minmax(0, 1fr) auto 18px;
    align-items: center;
    gap: 14px;
    width: 100%;
    min-height: 56px;
    padding: 8px 20px;
    border: 0;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
    transition: background-color 140ms ease;
  }
  .cb-part-head:hover {
    background: color-mix(in srgb, var(--admin-surface-2) 60%, transparent);
  }
  .cb-part-head:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -2px;
  }
  .cb-part-head strong {
    font-size: 14px;
    font-weight: 600;
  }
  .cb-part-head span {
    color: var(--admin-muted);
    font-size: 13px;
    font-weight: 400;
    text-align: right;
  }
  .cb-part-head > :global(svg) {
    color: var(--admin-muted);
  }
  .cb-part-head > :global(svg:last-child) {
    transition: transform 160ms ease;
  }
  .is-open .cb-part-head > :global(svg:first-child) {
    color: var(--accent);
  }
  .is-open .cb-part-head > :global(svg:last-child) {
    transform: rotate(180deg);
  }
  .cb-part-body {
    border-top: 1px solid var(--admin-border);
    background: var(--admin-bg);
  }
  @container cb-mid (max-width: 560px) {
    .cb-part-head {
      grid-template-columns: 20px minmax(0, 1fr) 18px;
      gap: 0 12px;
      padding: 8px 16px;
    }
    .cb-part-head span {
      grid-area: 2 / 2;
      font-size: 12.5px;
      text-align: left;
    }
    .cb-part-head > :global(svg) {
      grid-row: 1 / span 2;
    }
    .cb-part-head > :global(svg:last-child) {
      grid-column: 3;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .cb-part-head,
    .cb-part-head > :global(svg:last-child) {
      transition: none;
    }
  }
</style>
