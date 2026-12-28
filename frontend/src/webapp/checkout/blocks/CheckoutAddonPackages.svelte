<script lang="ts" module>
  /** One package of a device or traffic top-up, as the window shows it. */
  export type CheckoutAddonPackage = {
    key: string;
    title: string;
    /** Short value for the stepper, e.g. "+1" or "50 GB". */
    value: string;
    hint: string;
    bonus: string;
    price: string;
    /** The price before a promo code, when one applies. */
    basePrice: string;
    /** Price per gigabyte, when the package has one. */
    unit?: string;
    /** The day the package lasts until, dd.mm.yyyy; the pay bar names it. */
    until?: string;
  };
</script>

<script lang="ts">
  import { Minus, Plus } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import { checkoutHaptics } from "$lib/appearance/haptics.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import CheckoutStrip from "../../parts/CheckoutStrip.svelte";

  // Top-up packages (devices or traffic) in a checkout template: a stepper
  // through the packages, a list of them (the "sliders" view) or price cards.
  let {
    view = "sliders",
    label,
    caption = "",
    packages,
    selectedKey,
    single = false,
    hints = true,
    disabled = false,
    t,
    onSelect,
  }: {
    view?: string;
    label: string;
    /** The owner's words over views that do not show the label themselves. */
    caption?: string;
    packages: CheckoutAddonPackage[];
    selectedKey: string;
    /** One package and nothing to choose: name it without controls. */
    single?: boolean;
    /** cards: name the term on every card; off when the pay bar names it. */
    hints?: boolean;
    disabled?: boolean;
    t: Translate;
    onSelect: (key: string) => void;
  } = $props();

  const index = $derived(
    Math.max(
      0,
      packages.findIndex((item) => item.key === selectedKey)
    )
  );
  const selected = $derived(packages[index] || null);

  // The order of a wide window names the term too.
  const frame = checkoutFrame();
  const termOnCards = $derived(hints && !frame.wide);

  // Inside a templated window another package ticks.
  const haptics = checkoutHaptics();
  function choose(key: string) {
    if (key !== selected?.key) haptics.selection();
    onSelect(key);
  }

  function step(delta: number) {
    const next = packages[index + delta];
    if (next) choose(next.key);
  }
</script>

{#snippet price(item: CheckoutAddonPackage)}
  {#if item.basePrice && item.basePrice !== item.price}
    <span class="promo-price-pair"><s>{item.basePrice}</s><b>{item.price}</b></span>
  {:else}
    {item.price}
  {/if}
{/snippet}

{#snippet details(item: CheckoutAddonPackage)}
  {#if item.hint || item.unit}
    <span class="co-option-sub">{[item.hint, item.unit].filter(Boolean).join(" · ")}</span>
  {/if}
{/snippet}

{#if caption && !single && packages.length && (view === "cards" || view === "strip")}
  <span class="checkout-block-caption">{caption}</span>
{/if}
{#if single && selected}
  <div class="co-group co-addon-packages co-addon-single">
    <div class="co-group-row">
      <span class="co-option-main">
        <b>{label}</b>
        <span class="co-option-sub">{selected.title}</span>
        {@render details(selected)}
        {#if selected.bonus}<span class="co-option-sub co-addon-bonus">{selected.bonus}</span>{/if}
      </span>
      <b class="co-option-price">{@render price(selected)}</b>
    </div>
  </div>
{:else if packages.length && view === "stepper"}
  <div class="co-group co-addon-stepper co-addon-packages">
    <div class="co-group-row co-stepper-row">
      <span class="co-option-main">
        <b>{label}</b>
        {#if selected}
          <span class="co-option-sub">
            {selected.title} · {@render price(selected)}
          </span>
          {@render details(selected)}
          {#if selected.bonus}<span class="co-option-sub co-addon-bonus">{selected.bonus}</span
            >{/if}
        {/if}
      </span>
      <span class="co-stepper" role="group" aria-label={label}>
        <button
          type="button"
          class="co-stepper-button"
          aria-label={t("wa_co_less")}
          disabled={disabled || index <= 0}
          onclick={() => step(-1)}><Minus size={16} /></button
        >
        <b class="co-stepper-value" aria-live="polite">{selected?.value || ""}</b>
        <button
          type="button"
          class="co-stepper-button"
          aria-label={t("wa_co_more")}
          disabled={disabled || index >= packages.length - 1}
          onclick={() => step(1)}><Plus size={16} /></button
        >
      </span>
    </div>
  </div>
{:else if packages.length && view === "strip"}
  <CheckoutStrip
    cells={packages.map((item) => ({
      key: item.key,
      label: frame.glass ? item.title : item.value,
      text: item.price,
      hint: item.unit || "",
    }))}
    selectedKey={selected?.key}
    {label}
    {disabled}
    onSelect={choose}
  >
    {#snippet value(_cell, at)}{@render price(packages[at])}{/snippet}
  </CheckoutStrip>
  {#if selected?.bonus && !frame.plate}<p class="co-strip-note">{selected.bonus}</p>{/if}
{:else if packages.length && view === "cards"}
  <div
    class="co-tiles co-choice-tiles co-addon-packages"
    data-count={packages.length}
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
  >
    {#each packages as item (item.key)}
      <button
        type="button"
        class={[
          "co-tile co-choice-tile co-addon-package",
          { "is-active": item.key === selected?.key },
        ]}
        role="radio"
        aria-checked={item.key === selected?.key}
        {disabled}
        onclick={() => choose(item.key)}
      >
        <span class="co-tile-label">{item.title}</span>
        <b class="co-tile-value" style:--co-chars={item.price.length}>{@render price(item)}</b>
        {#if item.unit}<span class="co-tile-hint">{item.unit}</span>{/if}
        {#if item.bonus}<span class="co-tile-hint co-addon-bonus">{item.bonus}</span>{/if}
        {#if termOnCards && item.hint}<span class="co-tile-hint">{item.hint}</span>{/if}
      </button>
    {/each}
  </div>
{:else if packages.length}
  <span class="checkout-block-caption">{label}</span>
  <div
    class="co-option-list co-addon-packages"
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
  >
    {#each packages as item (item.key)}
      <button
        type="button"
        class={["co-option co-addon-package", { "is-active": item.key === selected?.key }]}
        role="radio"
        aria-checked={item.key === selected?.key}
        {disabled}
        onclick={() => choose(item.key)}
      >
        <span class="co-radio" aria-hidden="true"></span>
        <span class="co-option-main">
          <b class="co-option-title">{item.title}</b>
          {#if item.hint}<span class="co-option-sub">{item.hint}</span>{/if}
          {#if item.bonus}<span class="co-option-sub co-addon-bonus">{item.bonus}</span>{/if}
        </span>
        <span class="co-option-price-pair">
          <b class="co-option-price">{@render price(item)}</b>
          {#if item.unit}<span class="co-option-sub">{item.unit}</span>{/if}
        </span>
      </button>
    {/each}
  </div>
{/if}
