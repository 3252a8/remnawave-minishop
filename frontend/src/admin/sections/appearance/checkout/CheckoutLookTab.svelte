<script lang="ts">
  import { tick } from "svelte";
  import { ChevronDown } from "$components/ui/icons.js";
  import {
    CHECKOUT_CORNERS,
    CHECKOUT_EDGES,
    CHECKOUT_LEADS,
    CHECKOUT_PALETTES,
    CHECKOUT_TEXT_SIZES,
    CHECKOUT_TILES,
    CHECKOUT_TITLE_FONTS,
    type CheckoutBlock,
    type CheckoutBlockType,
    type CheckoutSurface,
    type CheckoutTextSize,
    type CheckoutTitleFont,
    type TariffCardFact,
  } from "$lib/checkout/layout";
  import type { ResolvedCheckout } from "$lib/checkout/resolve";
  import {
    blockKeys,
    hasLead,
    hasTiles,
    offersCardAlign,
    tryBlockView,
    updateBlock,
    type KeptMark,
  } from "$lib/admin/checkoutLayoutEditorBlocks";
  import { orderPlan, type OrderContext, type OrderRow } from "$lib/admin/checkoutOrder";
  import {
    hasOrderColumn,
    isPictured,
    offersPriceSize,
    type CheckoutScreenPatch,
  } from "$lib/admin/checkoutScreens";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import type { CheckoutStoreSettings } from "$lib/admin/checkoutStoreSettings.svelte";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutBlockLook from "./CheckoutBlockLook.svelte";
  import CheckoutSegmented from "./CheckoutSegmented.svelte";
  import CheckoutSettingRow from "./CheckoutSettingRow.svelte";
  import CheckoutStepSlider from "./CheckoutStepSlider.svelte";
  import { BLOCK_ICONS } from "./checkoutIcons";
  import { blockSummary, type CheckoutLabels, type Option } from "./checkoutLabels";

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

  /** The blocks that print prices of their own. */
  const PRICED: readonly CheckoutBlockType[] = ["periods", "strategy", "addons", "amount"];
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
  // What the window is made of: each choice starts with how the theme draws it.
  const surface = $derived([
    {
      part: "palette",
      label: at("checkout_layout_palette"),
      items: CHECKOUT_PALETTES.map((value) => ({ value, label: labels.palettes[value] })),
    },
    {
      part: "edges",
      label: at("checkout_layout_edges"),
      items: CHECKOUT_EDGES.map((value) => ({ value, label: labels.edges[value] })),
    },
    {
      part: "corners",
      label: at("checkout_layout_corners"),
      items: CHECKOUT_CORNERS.map((value) => ({ value, label: labels.corners[value] })),
    },
    ...(hasLead(values.blocks, screen)
      ? [
          {
            part: "lead" as const,
            label: at("checkout_layout_lead"),
            items: CHECKOUT_LEADS.map((value) => ({ value, label: labels.leads[value] })),
          },
        ]
      : []),
    ...(hasTiles(values.blocks, screen)
      ? [
          {
            part: "tiles" as const,
            label: at("checkout_layout_tiles"),
            items: CHECKOUT_TILES.map((value) => ({ value, label: labels.tiles[value] })),
          },
        ]
      : []),
  ] satisfies { part: keyof CheckoutSurface; label: string; items: Option[] }[]);
  const sizes = $derived(
    CHECKOUT_TEXT_SIZES.map((value) => ({ value, label: labels.textSizes[value] }))
  );
  // One setting for every card of a screen: it stands with the first part that has cards.
  const aligned = $derived(
    parts.find((part) => offersCardAlign([part.block], screen) && !part.unseen)?.at ?? null
  );

  function toggle(part: Part) {
    open = open === part.key ? null : part.key;
    if (open !== null && !part.unseen) onpoint(part.block.type, part.ordinal);
  }
  /** By steps the prices may be on another one: the preview turns to them, if none is in sight. */
  function showPrices() {
    const drawn = document.querySelectorAll<HTMLElement>(".cb-preview .checkout [data-block]");
    const seen = [...drawn].some(
      ({ dataset, offsetParent }) =>
        offsetParent && PRICED.includes(dataset.block as CheckoutBlockType)
    );
    if (seen) return;
    const priced = parts.find((part) => PRICED.includes(part.block.type) && !part.unseen);
    if (context.flow === "steps" && priced) onpoint(priced.block.type, priced.ordinal);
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

<section class="cb-card" data-section="typography">
  <h3>{at("checkout_layout_section_typography")}</h3>
  <div class="cb-rows">
    <CheckoutSettingRow label={at("checkout_layout_title_size")}>
      <CheckoutStepSlider
        label={at("checkout_layout_title_size")}
        value={values.typography.title}
        items={sizes}
        {disabled}
        onchange={(value) => onpatch({ typography: { title: value as CheckoutTextSize } })}
      />
    </CheckoutSettingRow>
    {#if offersPriceSize(values)}
      <CheckoutSettingRow label={at("checkout_layout_price_size")}>
        <CheckoutStepSlider
          label={at("checkout_layout_price_size")}
          value={values.typography.price}
          items={sizes}
          {disabled}
          onchange={(value) => {
            onpatch({ typography: { price: value as CheckoutTextSize } });
            showPrices();
          }}
        />
      </CheckoutSettingRow>
    {/if}
    <CheckoutSettingRow label={at("checkout_layout_title_font")}>
      <CheckoutSegmented
        label={at("checkout_layout_title_font")}
        labelHidden
        value={values.typography.title_font}
        items={CHECKOUT_TITLE_FONTS.map((value) => ({ value, label: labels.titleFonts[value] }))}
        {disabled}
        onchange={(value) => onpatch({ typography: { title_font: value as CheckoutTitleFont } })}
      />
    </CheckoutSettingRow>
  </div>
</section>
<section class="cb-card" data-section="surface">
  <h3>{at("checkout_layout_section_surface")}</h3>
  <div class="cb-rows">
    {#each surface as { part, label, items } (part)}
      <CheckoutSettingRow {label}>
        <CheckoutSegmented
          {label}
          labelHidden
          value={values.surface[part]}
          {items}
          {disabled}
          onchange={(value) => onpatch({ surface: { [part]: value } })}
        />
      </CheckoutSettingRow>
    {/each}
  </div>
</section>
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
