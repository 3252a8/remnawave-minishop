<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import type { HomeViewProps } from "../homeViews.js";
  import { ticketShape } from "../ticketShape.js";
  import { endFacts, givenFacts } from "./homeFacts.js";
  import { homeSays } from "./homeSays.js";

  // A ticket: what is bought on its body, the term on the stub to tear off. When it is time
  // to pay the stub is the place of the action. The notches of the tear are the card's own
  // outline (ticketShape.ts).
  let props: HomeViewProps = $props();
  const { home, action, renew } = $derived(props);
  const says = $derived(homeSays(props));
  const { t } = $derived(home);
  const pays = $derived(["renew", "choose"].includes(says.care.action ?? "") && says.care.main);
  const stub = $derived(Boolean(says.term) || pays);
</script>

<div class={["home-ticket", { "has-stub": stub, "is-paying": pays }]} {@attach ticketShape}>
  <div class="home-ticket-body">
    <div>
      <strong class="home-name">{says.name}</strong>
      <FactList class="home-end" items={endFacts(says)} />
      {#if says.care.state === "none"}<span class="home-note">{says.end}</span>{/if}
    </div>
    <FactList items={givenFacts(says, props)} />
    {#if !pays}{@render action()}{/if}
    {@render renew()}
  </div>
  {#if stub}
    <div class={["home-ticket-stub", { "is-warn": says.care.soon }]}>
      {#if says.term}
        <div class="home-ticket-term" style:--letters={says.term.value.length}>
          <b>{says.term.value}</b>
          <span>{says.term.word || t("wa_sub_term_forever")}</span>
        </div>
      {/if}
      {#if pays}{@render action()}{/if}
    </div>
  {/if}
</div>
