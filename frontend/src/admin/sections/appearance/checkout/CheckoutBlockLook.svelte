<script lang="ts">
  import { AdminButton, AdminSelect } from "$components/patterns/admin/index.js";
  import { Pencil } from "$components/ui/icons.js";
  import {
    CHECKOUT_CURRENT_TARIFFS,
    type CheckoutAlign,
    type CheckoutBlock,
    type CheckoutCurrentTariff,
    type CheckoutLead,
    type CheckoutScenario,
    type CheckoutSwitcher,
    type TariffCardFact,
  } from "$lib/checkout/layout";
  import { CHECKOUT_LABEL_LIMIT, CHECKOUT_TEXT_LIMIT } from "$lib/admin/checkoutLayoutEditor";
  import {
    badgeMonthChoices,
    badgeNeverShown,
    blockView,
    cardFactChoices,
    cardFacts,
    offeredViews,
    offersAddonResult,
    offersAddonsExpanded,
    offersCaption,
    offersCurrentTariff,
    offersFigures,
    offersRibbon,
    offersScale,
    offersSwitcher,
    pictureChoices,
    showsCurrentTariff,
    tariffPicture,
    toggleCardFact,
    withTariffPicture,
    type TariffPicture,
  } from "$lib/admin/checkoutLayoutEditorBlocks";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import type { CheckoutStoreSettings } from "$lib/admin/checkoutStoreSettings.svelte";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutLanguageFields from "./CheckoutLanguageFields.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import CheckoutTariffStrip from "./CheckoutTariffStrip.svelte";
  import CheckoutViewDrawing from "./CheckoutViewDrawing.svelte";
  import { options } from "../../../builder/options";
  import { blockViewLabel, type CheckoutLabels } from "./checkoutLabels";

  // How one part of the window looks: its views as drawings, then the rows its view
  // draws on this screen, and the words above it at the end.
  let {
    at,
    labels,
    screen,
    block,
    align = null,
    lead = "print",
    looks = [],
    known,
    pictured = false,
    wide = false,
    soldMonths = null,
    store = null,
    disabled = false,
    onview,
    onchange,
    onalign,
    ondescription,
    ontariff,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    screen: CheckoutScenario;
    block: CheckoutBlock;
    /** The alignment of the words on cards, when this block draws them. */
    align?: CheckoutAlign | null;
    /** Where the name and the numbers of this screen stand. */
    lead?: CheckoutLead;
    /** The shop's tariffs as they look now. */
    looks?: readonly TariffLook[];
    /** The facts the shop's tariffs have something to say for. */
    known: ReadonlySet<TariffCardFact>;
    /** A picture or an object stands behind this screen. */
    pictured?: boolean;
    /** On a computer the order has a column of its own. */
    wide?: boolean;
    /** Period lengths the shop sells; null while the catalog is not known. */
    soldMonths?: readonly number[] | null;
    /** Store settings: the description block shows the store's text. */
    store?: CheckoutStoreSettings | null;
    disabled?: boolean;
    onview: (view: string) => void;
    onchange: (patch: Partial<CheckoutBlock>) => void;
    onalign: (align: CheckoutAlign) => void;
    /** Leads to the one place where the store's text is edited. */
    ondescription?: () => void;
    /** Leads to the one place where the look of a tariff is set. */
    ontariff: (key: string) => void;
  } = $props();

  const name = $derived(labels.blocks[block.type]);
  const view = $derived(blockView(block, screen));
  const own = $derived(showsCurrentTariff(block, screen));
  // The renewed tariff is not a choice: the views of a choice would change nothing.
  // A strip of payment methods needs a wide order: elsewhere it is the row to open.
  const narrow = (item: string) => block.type === "methods" && item === "strip" && !wide;
  const views = $derived(
    own ? [] : offeredViews(block.type, screen).filter((item) => item === view || !narrow(item))
  );
  const pictures = $derived(block.type === "tariffs" ? pictureChoices(block, screen) : []);
  const facts = $derived(
    block.type === "tariffs"
      ? cardFactChoices(block, screen, pictured).filter(
          (fact) => fact !== "image" && known.has(fact)
        )
      : []
  );
  const badgeItems = $derived([
    { value: "auto", label: at("checkout_layout_badge_auto") },
    { value: "none", label: at("checkout_layout_badge_none") },
    ...badgeMonthChoices(soldMonths, block.badge).map((months) => ({
      value: String(months),
      label: at("checkout_layout_badge_months", { months }),
    })),
  ]);
  const badgeHint = $derived.by(() => {
    if (badgeNeverShown(soldMonths, block.badge)) return at("checkout_layout_badge_not_sold");
    return view === "featured" ? at("checkout_layout_badge_featured_hint") : "";
  });
  const descriptionText = $derived.by(() => {
    if (!store) return [];
    if (!store.descriptionEnabled) return [at("checkout_layout_description_off_hint")];
    const words = [store.shownDescription("ru"), store.shownDescription("en")].filter(Boolean);
    return words.length ? [...new Set(words)] : [at("checkout_layout_description_empty")];
  });
</script>

<div class="cb-look-body" data-options={block.type}>
  {#if views.length > 1}
    <div class="cb-look-views">
      <BuilderOptionCards
        kind="view"
        label={at("checkout_layout_block_view_named", { block: name })}
        labelHidden
        value={view}
        items={views.map((value) => ({
          value,
          label: blockViewLabel(labels, block.type, value, screen),
        }))}
        {disabled}
        onchange={onview}
      >
        {#snippet drawing(option, active)}
          <CheckoutViewDrawing type={block.type} view={option.value} {screen} {active} />
        {/snippet}
      </BuilderOptionCards>
    </div>
  {/if}
  <div class="cb-rows">
    {#if block.type === "tariffs"}
      <CheckoutTariffStrip {at} {labels} {looks} onopen={ontariff} />
    {/if}
    {#if offersCurrentTariff(block, screen)}
      <BuilderSettingRow
        label={at("checkout_layout_current_tariff")}
        hint={own
          ? at("checkout_layout_current_tariff_hint")
          : at("checkout_layout_current_tariff_none_hint")}
        wide
      >
        <BuilderSegmented
          label={at("checkout_layout_current_tariff")}
          labelHidden
          value={block.current || "none"}
          items={CHECKOUT_CURRENT_TARIFFS.map((value) => ({
            value,
            label: labels.currentTariffs[value],
          }))}
          {disabled}
          onchange={(value) =>
            onchange({ current: value === "none" ? undefined : (value as CheckoutCurrentTariff) })}
        />
      </BuilderSettingRow>
    {/if}
    {#if pictures.length}
      <BuilderSettingRow label={at("checkout_layout_picture")}>
        <BuilderSegmented
          label={at("checkout_layout_picture")}
          labelHidden
          value={tariffPicture(block, screen)}
          items={pictures.map((value) => ({ value, label: labels.pictures[value] }))}
          {disabled}
          onchange={(value) => onchange(withTariffPicture(block, value as TariffPicture))}
        />
      </BuilderSettingRow>
    {/if}
    {#if offersFigures(block, screen)}
      <BuilderSettingRow label={at("checkout_layout_figures")}>
        <BuilderSegmented
          label={at("checkout_layout_figures")}
          labelHidden
          value={block.figures ? "large" : "lines"}
          items={[
            { value: "lines", label: at("checkout_layout_figures_lines") },
            { value: "large", label: at("checkout_layout_figures_large") },
          ]}
          {disabled}
          onchange={(value) => onchange({ figures: value === "large" || undefined })}
        />
      </BuilderSettingRow>
    {/if}
    {#if offersSwitcher(block, screen, lead)}
      <BuilderSettingRow label={at("checkout_layout_switcher")} wide>
        <BuilderSegmented
          label={at("checkout_layout_switcher")}
          labelHidden
          value={block.switcher || "strip"}
          items={options(labels.switchers)}
          {disabled}
          onchange={(value) =>
            onchange({ switcher: value === "strip" ? undefined : (value as CheckoutSwitcher) })}
        />
      </BuilderSettingRow>
    {/if}
    {#if block.type === "tariffs" && offersScale(block, screen, lead)}
      <BuilderSettingRow
        label={at("checkout_layout_scale")}
        hint={at("checkout_layout_scale_hint")}
        checked={Boolean(block.scale)}
        {disabled}
        onchange={(value) => onchange({ scale: value || undefined })}
      />
    {/if}
    {#if align}
      <BuilderSettingRow label={at("checkout_layout_card_align")}>
        <BuilderSegmented
          label={at("checkout_layout_card_align")}
          labelHidden
          value={align}
          items={options(labels.aligns)}
          {disabled}
          onchange={(value) => onalign(value as CheckoutAlign)}
        />
      </BuilderSettingRow>
    {/if}
    {#if offersRibbon(block, screen)}
      <BuilderSettingRow
        label={at("checkout_layout_ribbon")}
        hint={at("checkout_layout_ribbon_hint")}
        checked={Boolean(block.ribbon)}
        {disabled}
        onchange={(value) => onchange({ ribbon: value || undefined })}
      />
    {/if}
    {#if facts.length}
      <BuilderSettingRow label={at("checkout_layout_card_facts")} wide>
        <div class="cb-chips" role="group" aria-label={at("checkout_layout_card_facts")}>
          {#each facts as fact (fact)}
            <button
              type="button"
              class="cb-chip"
              data-fact={fact}
              aria-pressed={cardFacts(block).includes(fact)}
              {disabled}
              onclick={() => onchange({ show: toggleCardFact(cardFacts(block), fact) })}
              >{labels.facts[fact]}</button
            >
          {/each}
        </div>
      </BuilderSettingRow>
    {/if}
    {#if block.type === "periods"}
      <BuilderSettingRow label={at("checkout_layout_badge")} hint={badgeHint}>
        <AdminSelect
          controlSize="md"
          value={String(block.badge ?? "none")}
          items={badgeItems}
          ariaLabel={at("checkout_layout_badge")}
          {disabled}
          onValueChange={(value) =>
            onchange({ badge: value === "auto" || value === "none" ? value : Number(value) })}
        />
      </BuilderSettingRow>
      <BuilderSettingRow
        label={at("checkout_layout_per_month")}
        checked={block.per_month ?? true}
        {disabled}
        onchange={(value) => onchange({ per_month: value })}
      />
    {:else if offersAddonsExpanded(block, screen)}
      <BuilderSettingRow
        label={at("checkout_layout_addons_expanded")}
        hint={at("checkout_layout_addons_expanded_hint")}
        checked={Boolean(block.expanded)}
        {disabled}
        onchange={(value) => onchange({ expanded: value || undefined })}
      />
    {:else if offersAddonResult(block, screen)}
      <BuilderSettingRow
        label={at("checkout_layout_addon_result")}
        hint={at("checkout_layout_addon_result_hint")}
        checked={Boolean(block.result)}
        {disabled}
        onchange={(value) => onchange({ result: value || undefined })}
      />
      {#if offersScale(block, screen, lead)}
        <BuilderSettingRow
          label={at("checkout_layout_places")}
          hint={at("checkout_layout_places_hint")}
          checked={Boolean(block.scale)}
          {disabled}
          onchange={(value) => onchange({ scale: value || undefined })}
        />
      {/if}
    {:else if block.type === "description" && store}
      <BuilderSettingRow
        label={at("checkout_layout_description_text")}
        hint={at("checkout_layout_description_shared")}
        wide
      >
        <div class="cb-store-text">
          {#each descriptionText as words (words)}<p>{words}</p>{/each}
          {#if ondescription}
            <AdminButton data-edit-description onclick={ondescription}
              ><Pencil size={14} />{at("checkout_layout_description_edit")}</AdminButton
            >
          {/if}
        </div>
      </BuilderSettingRow>
    {:else if block.type === "text"}
      <BuilderSettingRow label={at("checkout_layout_block_text_field")} wide>
        <CheckoutLanguageFields
          {at}
          name={at("checkout_layout_block_text_field")}
          value={block.text}
          limit={CHECKOUT_TEXT_LIMIT}
          rows={3}
          {disabled}
          onchange={(text) => onchange({ text: text || {} })}
        />
      </BuilderSettingRow>
    {/if}
    {#if offersCaption(block)}
      <BuilderSettingRow
        label={at("checkout_layout_block_label_field")}
        hint={at("checkout_layout_block_label_hint")}
        wide
      >
        <CheckoutLanguageFields
          {at}
          name={at("checkout_layout_block_label_field")}
          value={block.label}
          limit={CHECKOUT_LABEL_LIMIT}
          {disabled}
          onchange={(label) => onchange({ label })}
        />
      </BuilderSettingRow>
    {/if}
  </div>
</div>

<style>
  .cb-look-views {
    padding: 16px 20px;
  }
  .cb-look-views + .cb-rows:not(:empty) {
    border-top: 1px solid var(--admin-border);
  }
  .cb-store-text {
    display: grid;
    justify-items: start;
    gap: 10px;
  }
  .cb-store-text p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.5;
    white-space: pre-line;
  }
  @container cb-mid (max-width: 560px) {
    .cb-look-views {
      padding: 14px 16px;
    }
  }
</style>
