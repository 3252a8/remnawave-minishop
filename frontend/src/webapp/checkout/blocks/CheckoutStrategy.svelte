<script lang="ts" generics="Action">
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import { CheckCircle2 } from "$components/ui/icons.js";
  import { checkoutHaptics } from "$lib/appearance/haptics.js";
  import type { TariffChangeTile } from "../tariffChangeText.js";
  import CheckoutStrip from "../../parts/CheckoutStrip.svelte";

  let {
    view = "cards",
    actions,
    selectedKey,
    keyOf,
    titleOf,
    hintOf,
    tileOf = (action) => ({ label: "", value: titleOf(action), hint: hintOf(action) }),
    label,
    caption = "",
    onSelect,
  }: {
    view?: string;
    actions: Action[];
    selectedKey: string;
    keyOf: (action: Action) => string;
    titleOf: (action: Action) => string;
    hintOf: (action: Action) => string;
    /** tiles: the same choice with its price or term in large print. */
    tileOf?: (action: Action) => TariffChangeTile;
    label: string;
    /** strip: only the owner's words stand over it, its cells speak for themselves. */
    caption?: string;
    onSelect: (action: Action) => void;
  } = $props();

  const haptics = checkoutHaptics();
  function select(action: Action) {
    if (keyOf(action) !== selectedKey) haptics.selection();
    onSelect(action);
  }
</script>

{#if actions.length && view === "strip"}
  {#if caption}<span class="checkout-block-caption">{caption}</span>{/if}
  <CheckoutStrip
    cells={actions.map((action, index) => {
      const tile = tileOf(action);
      return { key: String(index), label: tile.label, text: tile.value, hint: tile.hint };
    })}
    selectedKey={String(actions.findIndex((action) => keyOf(action) === selectedKey))}
    {label}
    onSelect={(key) => select(actions[Number(key)])}
  />
{:else if actions.length && view === "tiles"}
  <span class="checkout-block-caption">{label}</span>
  <div
    class="co-tiles co-choice-tiles co-strategy"
    data-count={actions.length}
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
  >
    {#each actions as action, index (index)}
      {const active = $derived(keyOf(action) === selectedKey)}
      {const tile = $derived(tileOf(action))}
      <button
        type="button"
        class={["co-tile co-choice-tile co-strategy-option", { "is-active": active }]}
        role="radio"
        aria-checked={active}
        onclick={() => select(action)}
      >
        {#if tile.label}<span class="co-tile-label">{tile.label}</span>{/if}
        <b class="co-tile-value" style:--co-chars={tile.value.length}>{tile.value}</b>
        {#if tile.hint}<span class="co-tile-hint">{tile.hint}</span>{/if}
      </button>
    {/each}
  </div>
{:else if actions.length}
  <span class="checkout-block-caption">{label}</span>
  <div
    class={["co-option-list co-strategy", { "is-cards": view === "cards" }]}
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
  >
    {#each actions as action, index (index)}
      {const active = $derived(keyOf(action) === selectedKey)}
      <button
        type="button"
        class={["co-option co-strategy-option", { "is-active": active }]}
        role="radio"
        aria-checked={active}
        onclick={() => select(action)}
      >
        {#if view === "cards"}<span class="co-radio" aria-hidden="true"></span>{/if}
        <span class="co-option-main">
          <b class="co-option-title">{titleOf(action)}</b>
          {#if hintOf(action)}<span class="co-option-sub">{hintOf(action)}</span>{/if}
        </span>
        {#if view !== "cards" && active}<CheckCircle2 size={18} class="co-option-check" />{/if}
      </button>
    {/each}
  </div>
{/if}
