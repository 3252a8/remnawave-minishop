<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import type { HomeViewProps } from "../homeViews.js";
  import HomeMeterRow from "./HomeMeterRow.svelte";
  import { endFacts, givenFacts } from "./homeFacts.js";
  import { homeSays } from "./homeSays.js";

  // One large figure, the term, as high as the words beside it: the tariff, its end and what
  // it gives. The bar of the traffic stands under them, where no block beside the card has it.
  let props: HomeViewProps = $props();
  const { home, action, renew } = $derived(props);
  const says = $derived(homeSays(props));
  const { t } = $derived(home);
  /** A word instead of a number: the end of the subscription, or its name when the term is hidden. */
  const word = $derived(
    says.care.state === "ended" ? t("wa_home_ended") : says.term ? "" : says.name
  );
  const value = $derived(says.term?.value ?? "");
  const longest = $derived(Math.max(...(word || value).split(/\s+/).map((part) => part.length)));
  /** «Expired» is said large: the day is left to say. */
  const end = $derived(says.care.state === "ended" ? says.day : says.end);
</script>

<div class={["home-large", { "is-word": Boolean(word) }]} style:--letters={longest}>
  <div class={["home-large-figure", { "is-warn": says.care.soon }]}>
    <b>{word || value}</b>
    {#if !word && says.term?.word}<span>{says.term.word}</span>{/if}
  </div>
  <div class="home-large-text home-pair">
    <div>
      {#if word !== says.name}<strong class="home-name">{says.name}</strong>{/if}
      <FactList class="home-end" items={endFacts(says, end)} />
      {#if says.care.state === "none"}<span class="home-note">{says.end}</span>{/if}
    </div>
    <FactList class="home-given" items={givenFacts(says, props, { meter: true })} />
  </div>
  {@render action(true)}
  {#if says.traffic}<HomeMeterRow meter={says.traffic} />{/if}
</div>
{@render renew()}
