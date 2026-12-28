<script lang="ts">
  import { pictureDot } from "$lib/appearance/art/pictures.js";
  import type { Translate } from "$lib/webapp/types.js";
  import type { CheckoutTariffOption } from "../checkoutTariffs.js";
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import { scrollRow } from "../scrollRow.js";

  // The tariffs by name, in the print of the other strips: the poster over them is
  // the headline, this is where one is chosen. More than fit scroll sideways.
  let {
    tariffs,
    pictures,
    selectedIndex,
    t,
    onSelect,
  }: {
    tariffs: readonly CheckoutTariffOption[];
    pictures: readonly string[];
    selectedIndex: number;
    t: Translate;
    onSelect: (key: string) => void;
  } = $props();
</script>

<div
  class="co-names"
  role="radiogroup"
  aria-label={t("wa_co_tariff_choice")}
  {@attach radioGroupKeys}
  {@attach scrollRow}
>
  {#each tariffs as tariff, index (tariff.key)}
    <button
      type="button"
      role="radio"
      aria-checked={index === selectedIndex}
      class={{ "is-active": index === selectedIndex }}
      style:--co-dot={tariff.accent || pictureDot(pictures[index]) || null}
      onclick={() => onSelect(tariff.key)}
    >
      {tariff.title}
    </button>
  {/each}
</div>
