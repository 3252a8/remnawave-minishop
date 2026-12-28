<script lang="ts">
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import { scrollRow } from "../scrollRow.js";
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import { CheckCircle2 } from "$components/ui/icons.js";
  import type { TariffCardFact } from "$lib/checkout/layout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import {
    accentInk,
    accentTone,
    shownFacts,
    tariffFactLine,
    tariffFactText,
    type CheckoutTariffOption,
  } from "../checkoutTariffs.js";
  import CheckoutTariffCard from "./CheckoutTariffCard.svelte";
  import CheckoutTariffCarousel from "./CheckoutTariffCarousel.svelte";
  import CheckoutTariffPicture from "./CheckoutTariffPicture.svelte";

  let {
    view,
    tariffs,
    selectedKey,
    show,
    overflow = false,
    figures = false,
    ribbon = false,
    animateValues = false,
    motion = "smooth",
    lang = "ru",
    t,
    onSelect,
  }: {
    view: string;
    tariffs: CheckoutTariffOption[];
    selectedKey: string;
    show: readonly TariffCardFact[];
    overflow?: boolean;
    /** Cards: limits as big numbers, and a gift ribbon. */
    figures?: boolean;
    ribbon?: boolean;
    animateValues?: boolean;
    motion?: string;
    lang?: string;
    t: Translate;
    onSelect: (key: string) => void;
  } = $props();

  const label = $derived(t("wa_co_tariff_choice"));
  const caption = (tariff: CheckoutTariffOption | undefined) =>
    show.includes("label") ? tariff?.label || "" : "";
  const sign = (tariff: CheckoutTariffOption | undefined) =>
    show.includes("corner") ? tariff?.corner || "" : "";
  // Tabs only name the tariffs: the chosen one is described under them. Its caption
  // is there too in a window with a picture; plain windows never had it.
  const frame = checkoutFrame();
  const selected = $derived(tariffs.find((tariff) => tariff.key === selectedKey));
  const selectedDescription = $derived(
    show.includes("description") ? selected?.description || "" : ""
  );
  const selectedMark = $derived(
    frame.pictured ? [sign(selected), caption(selected)].filter(Boolean).join(" ") : ""
  );

  function facts(tariff: CheckoutTariffOption): string {
    return shownFacts(tariff.facts, show)
      .map((fact) =>
        fact.kind === "premium_traffic"
          ? tariffFactLine(fact, t, lang)
          : tariffFactText(fact, t, lang)
      )
      .join(" · ");
  }
</script>

{#if view === "carousel"}
  <CheckoutTariffCarousel
    {tariffs}
    {selectedKey}
    {show}
    {overflow}
    {figures}
    {ribbon}
    {animateValues}
    {motion}
    {label}
    {lang}
    {t}
    {onSelect}
  />
{:else if view === "grid"}
  <div
    class={["co-tariff-grid", { "has-overflow": overflow && show.includes("image") }]}
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
  >
    {#each tariffs as tariff (tariff.key)}
      <button
        type="button"
        class="co-tariff-grid-item"
        role="radio"
        aria-checked={tariff.key === selectedKey}
        onclick={() => onSelect(tariff.key)}
      >
        <CheckoutTariffCard
          {tariff}
          {show}
          {overflow}
          {figures}
          {ribbon}
          {animateValues}
          size="small"
          active={tariff.key === selectedKey}
          {lang}
          {t}
        />
      </button>
    {/each}
  </div>
{:else if view === "tabs"}
  <div
    class="co-segmented co-tariff-tabs"
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
    {@attach scrollRow}
  >
    {#each tariffs as tariff (tariff.key)}
      <button
        type="button"
        role="radio"
        aria-checked={tariff.key === selectedKey}
        class={{ "is-active": tariff.key === selectedKey }}
        style:--tariff-accent={tariff.accent || null}
        style:--tariff-ink={accentInk(tariff.accent) || null}
        onclick={() => onSelect(tariff.key)}
      >
        {tariff.title}
      </button>
    {/each}
  </div>
  {#if selectedDescription || selectedMark}
    <p class="co-tariff-tab-description">
      {#if selectedMark}<span class="co-pill">{selectedMark}</span>{/if}
      {selectedDescription}
    </p>
  {/if}
{:else}
  <div
    class="co-option-list co-tariff-list"
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
  >
    {#each tariffs as tariff (tariff.key)}
      {const line = $derived(facts(tariff))}
      <button
        type="button"
        class={["co-option co-tariff-row", { "is-active": tariff.key === selectedKey }]}
        data-tone={accentTone(tariff.accent)}
        role="radio"
        aria-checked={tariff.key === selectedKey}
        style:--tariff-accent={tariff.accent || null}
        style:--tariff-ink={accentInk(tariff.accent) || null}
        onclick={() => onSelect(tariff.key)}
      >
        {#if show.includes("image")}
          <span class="co-tariff-thumb" aria-hidden="true">
            <CheckoutTariffPicture
              image={tariff.image}
              name={tariff.title}
              accent={tariff.accent}
            />
          </span>
        {/if}
        <span class="co-option-main">
          <span class="co-option-title">
            <b>{tariff.title}</b>
            {#if sign(tariff)}<i class="co-sign" aria-hidden="true">{sign(tariff)}</i>{/if}
            {#if caption(tariff)}<span class="co-pill">{caption(tariff)}</span>{/if}
          </span>
          {#if show.includes("description") && tariff.description}
            <span class="co-option-sub co-tariff-description">{tariff.description}</span>
          {/if}
          {#if line}<span class="co-option-sub">{line}</span>{/if}
          {#if show.includes("from_price") && tariff.fromPrice}
            <span class="co-option-accent">{tariff.fromPrice} {tariff.fromSuffix}</span>
          {/if}
        </span>
        {#if tariff.key === selectedKey}
          <CheckCircle2 size={18} class="co-option-check" />
        {/if}
      </button>
    {/each}
  </div>
{/if}
