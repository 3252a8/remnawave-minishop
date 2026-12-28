<script lang="ts" module>
  /** More places than this are told by the numbers alone. */
  export const ADDON_PLACES = 6;
</script>

<script lang="ts">
  import { ArrowRight, Smartphone } from "$components/ui/icons.js";
  import AnimatedNumber from "$components/patterns/webapp/AnimatedNumber.svelte";
  import { formatCompactNumber, formatTrafficGb } from "$lib/webapp/formatters.js";
  import { trafficUnitLabel } from "$lib/webapp/trafficUnit.svelte.js";
  import type { Translate } from "$lib/webapp/types.js";
  import type { AddonResult } from "../addonResult.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import type { PlateCell } from "../../parts/plate.js";
  import { placesScale } from "../plateScale.js";
  import CheckoutLead from "../../parts/CheckoutLead.svelte";

  // What the limit becomes with the chosen package: "3 → 6 devices". The places
  // are drawn only while the biggest package fits them too, so choosing another
  // package never moves the ones under the finger.
  let {
    result,
    largest,
    caption,
    poster = false,
    tag = "",
    note = "",
    cells = [],
    scale = false,
    animated = false,
    t,
  }: {
    result: AddonResult;
    /** The limit after the biggest package on sale. */
    largest: number;
    caption: string;
    /** In poster print over the window's picture, with the tariff beside it. */
    poster?: boolean;
    tag?: string;
    /** On a plate: the words beside the numbers, what else is known, and bars for the places. */
    note?: string;
    cells?: readonly PlateCell[];
    scale?: boolean;
    animated?: boolean;
    t: Translate;
  } = $props();

  const frame = checkoutFrame();
  const places = $derived(
    result.kind === "devices" && Number.isInteger(result.from) && largest <= ADDON_PLACES
      ? Array.from({ length: largest }, (_, index) => {
          if (index < result.from) return "is-owned";
          return index < result.to ? "is-added" : "is-free";
        })
      : []
  );
  const unit = $derived(result.kind === "devices" ? "" : ` ${trafficUnitLabel()}`);
  const spoken = $derived(
    result.kind === "devices" ? String(result.to) : formatTrafficGb(result.to)
  );
  const length = $derived(`${result.from}${result.to}${unit}`.length);
</script>

{#snippet sum()}
  <span class="co-visually-hidden">{t("wa_co_change_was")}</span>
  <span>{formatCompactNumber(result.from)}</span>
  {#if poster}<span class="co-lead-arrow" aria-hidden="true">→</span>
  {:else}<ArrowRight size={34} aria-hidden="true" />{/if}
  <span class="co-visually-hidden">{t("wa_co_change_becomes")}</span>
  {#if frame.plate}<span>{formatCompactNumber(result.to)}{unit}</span>
  {:else}
    <AnimatedNumber
      value={result.to}
      suffix={unit}
      ariaLabel={spoken}
      locales="en"
      format={{ maximumFractionDigits: 2, useGrouping: false }}
      {animated}
    />
  {/if}
{/snippet}

{#if poster}
  <CheckoutLead
    length={length + 2}
    {tag}
    text={caption}
    heading={sum}
    note={note || tag}
    {cells}
    scale={scale && result.kind === "devices" ? placesScale(result.from, result.to) : null}
  />
{:else}
  <div class="co-result" data-kind={result.kind}>
    {#if places.length}
      <div class="co-places" aria-hidden="true">
        {#each places as place, index (index)}
          <span class={["co-place", place]}><Smartphone size={30} /></span>
        {/each}
      </div>
    {/if}
    <div class="co-result-copy">
      <b class={["co-result-sum", { "is-long": length > 9 }]}>
        {@render sum()}
      </b>
      <span class="co-result-caption">{caption}</span>
    </div>
  </div>
{/if}
