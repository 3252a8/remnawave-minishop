<script lang="ts">
  import { ChevronLeft, ChevronRight } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types.js";
  import type { CheckoutTariffOption } from "../checkoutTariffs.js";
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";

  // The way to the tariffs on both sides of the chosen one: their names under the
  // figures that look out from the edges of the stage. The others are there too, for
  // the keyboard and a screen reader.
  let {
    tariffs,
    selectedIndex,
    t,
    onSelect,
  }: {
    tariffs: readonly CheckoutTariffOption[];
    selectedIndex: number;
    t: Translate;
    onSelect: (key: string) => void;
  } = $props();
</script>

<div
  class="co-beside"
  role="radiogroup"
  aria-label={t("wa_co_tariff_choice")}
  data-ends
  {@attach radioGroupKeys}
>
  {#each tariffs as tariff, index (tariff.key)}
    {const side = $derived(index - selectedIndex)}
    <button
      type="button"
      role="radio"
      aria-checked={side === 0}
      class={{ "is-before": side === -1, "is-after": side === 1 }}
      onclick={() => onSelect(tariff.key)}
    >
      {#if side === -1}<ChevronLeft size={20} />{/if}
      <span>{tariff.title}</span>
      {#if side === 1}<ChevronRight size={20} />{/if}
    </button>
  {/each}
</div>
