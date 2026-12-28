<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import type { HomeViewProps } from "../homeViews.js";
  import { givenFacts } from "./homeFacts.js";
  import { homeSays } from "./homeSays.js";

  // One low row: how much of the paid period is left as a small dial, the tariff and its
  // end, the number of the term, the action.
  let props: HomeViewProps = $props();
  const { home, action, renew } = $derived(props);
  const says = $derived(homeSays(props));
  /** The row is for the term: the traffic comes into it when it is spent or the owner asks. */
  const facts = $derived(
    says.care.state === "depleted" || home.visibility.regularTraffic === "visible"
      ? givenFacts({ ...says, devices: null }, props)
      : []
  );
</script>

<div class="home-line">
  <span
    class={["home-dial", { "is-warn": says.care.soon }]}
    style:--share={says.left ?? (home.subscription.active ? 1 : 0)}
    aria-hidden="true"
  ></span>
  <div class="home-line-text">
    <strong class="home-name">{says.name}</strong>
    <!-- The dial is the mark of the term. -->
    {#if says.end}<span class="home-note">{says.end}</span>{/if}
    <FactList class="home-given" items={facts} />
  </div>
  {#if says.term?.word && home.subscription.active}
    <div class={["home-line-term", { "is-warn": says.care.soon }]}>
      <b>{says.term.value}</b> <span>{says.term.word}</span>
    </div>
  {/if}
  {@render action(true)}
</div>
{@render renew()}
