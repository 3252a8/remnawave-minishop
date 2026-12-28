<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import type { HomeViewProps } from "../homeViews.js";
  import { endFacts, givenFacts } from "./homeFacts.js";
  import { homeSays } from "./homeSays.js";

  // What is left, as rings: the term outside, the traffic inside, each with its line beside
  // them. Only one of the two known, there is one ring; it runs out with what it stands for.
  let props: HomeViewProps = $props();
  const { home, action, renew } = $derived(props);
  const says = $derived(homeSays(props));
  const active = $derived(Boolean(home.subscription.active));
  const traffic = $derived(says.traffic);
  /** Without a paid period to measure, the ring of the term is whole unless the traffic is there. */
  const term = $derived(says.left ?? (traffic ? null : active ? 1 : 0));
  /** A fact a ring stands for has its colour. */
  const end = $derived(
    endFacts(says).map((fact) =>
      says.left === null ? fact : { ...fact, color: "var(--sub-term)" }
    )
  );
  const given = $derived(
    givenFacts(says, props).map((fact, index) =>
      traffic && index === 0 ? { ...fact, color: "var(--sub-traffic)" } : fact
    )
  );
</script>

<div class="home-ring">
  <div class="home-rings">
    {#if term !== null}
      <span class={["home-arc is-term", { "is-warn": says.care.soon }]} style:--share={term}></span>
    {/if}
    {#if traffic}
      <span
        class={["home-arc is-traffic", { "is-alone": term === null }]}
        style:--share={1 - traffic.share}
      ></span>
    {/if}
    {#if says.term}
      <div
        class={["home-ring-term", { "is-warn": says.care.soon }]}
        style:--letters={says.term.value.length}
      >
        <b>{says.term.value}</b>
        {#if says.term.word}<span>{says.term.word}</span>{/if}
      </div>
    {/if}
  </div>
  <div class="home-ring-text">
    <strong class="home-name">{says.name}</strong>
    <FactList class="home-end" items={end} />
    {#if says.care.state === "none"}<span class="home-note">{says.end}</span>{/if}
    <FactList class="home-given" items={given} />
  </div>
  {@render action()}
</div>
{@render renew()}
