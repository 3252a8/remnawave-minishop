<script lang="ts">
  import AnimatedNumber from "$components/patterns/webapp/AnimatedNumber.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import { tariffFigure, tariffPosterFigure, type CheckoutTariffFact } from "../checkoutTariffs.js";

  // Limits as big numbers with their words under them, side by side.
  let {
    facts,
    animateValues = false,
    named = false,
    lang = "ru",
    t,
  }: {
    facts: readonly CheckoutTariffFact[];
    /** Roll the digits when an add-on changes a limit. */
    animateValues?: boolean;
    /** Units stay with the numbers ("150 GB") and premium traffic has its name under it. */
    named?: boolean;
    lang?: string;
    t: Translate;
  } = $props();
</script>

<span class="co-figures">
  {#each facts as fact (fact.kind)}
    {const figure = $derived(
      named ? tariffPosterFigure(fact, t, lang) : { ...tariffFigure(fact, t, lang), unit: "" }
    )}
    <span class={["co-figure", { "is-grown": fact.grown, "is-text": Boolean(fact.valueText) }]}>
      <b>
        {#if animateValues && figure.units !== null}
          <AnimatedNumber
            value={figure.units}
            suffix={figure.unit}
            ariaLabel={figure.value}
            format={{ maximumFractionDigits: 2 }}
          />
        {:else}{figure.value}{/if}
      </b>
      <span>{figure.words}</span>
    </span>
  {/each}
</span>
