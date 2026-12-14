<script lang="ts">
  import TariffLimitFacts from "$components/patterns/webapp/TariffLimitFacts.svelte";
  import type { TariffLimitFact } from "$lib/webapp/tariffs.js";
  import type { Translate } from "$lib/webapp/types.js";

  let {
    view = "list",
    title = "",
    facts = [],
    animateValues = false,
    t,
  }: {
    view?: string;
    title?: string;
    facts?: TariffLimitFact[];
    /** Roll the digits when an add-on changes a limit. */
    animateValues?: boolean;
    t: Translate;
  } = $props();
</script>

{#if facts.length && view === "inline"}
  <div class="co-limits-inline">
    {#if title}<b>{title}</b>{/if}
    <TariffLimitFacts
      compact
      inline
      facts={facts.filter((fact) => fact.known && !fact.unavailable)}
      {animateValues}
      {t}
    />
  </div>
{:else if facts.length && view !== "hidden"}
  <div class="co-limits-list">
    <TariffLimitFacts {facts} {animateValues} {t} />
  </div>
{/if}
