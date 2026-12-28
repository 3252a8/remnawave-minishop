<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import { Plus } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import type { HomeViewProps } from "../homeViews.js";
  import HomeMeterRow from "./HomeMeterRow.svelte";
  import { endFacts, givenFacts } from "./homeFacts.js";
  import { homeSays } from "./homeSays.js";

  // All in one card, for a home without the blocks beside it: the tariff and the term, the
  // meters, the balance and the action on one surface. What such a block says is not here:
  // without the balance the action goes up to the term, and the card is one dense row.
  let props: HomeViewProps = $props();
  const { home, action, renew, openBalanceTopup } = $derived(props);
  const says = $derived(homeSays(props));
  const { t } = $derived(home);
  const term = $derived(home.subscription.active && says.term?.word ? says.term : null);
  const meters = $derived(Boolean(says.traffic || says.premium));
  /** With little left in the card the action stands in the first row, not beside the balance. */
  const up = $derived(!says.balance || !term || !meters);
  const topup = $derived(Boolean(props.balance.enabled));
</script>

{#snippet money()}
  <div class="home-all-balance">
    <span class="home-note">{t("wa_balance_title")}</span>
    <b>{says.balance}</b>
  </div>
  {#if topup}
    <Button
      data-webapp-action="open-balance-topup"
      class="home-all-topup"
      variant="secondary"
      onclick={openBalanceTopup}
      aria-label={t("wa_balance_topup_title")}
      title={t("wa_balance_topup_title")}
    >
      <Plus size={17} />
    </Button>
  {/if}
{/snippet}

<div class="home-all">
  <div class={["home-all-head", { "has-term": Boolean(term) }]}>
    <div class="home-all-name home-pair">
      <div>
        <strong class="home-name">{says.name}</strong>
        <FactList class="home-end" items={endFacts(says)} />
        {#if says.care.state === "none"}<span class="home-note">{says.end}</span>{/if}
      </div>
      <FactList class="home-given" items={givenFacts(says, props, { meter: true })} />
      {#if says.balance && !meters}
        <div class="home-all-money">{@render money()}</div>
      {/if}
    </div>
    {#if term}
      <div class={["home-all-term", { "is-warn": says.care.soon }]}>
        <b>{term.value}</b> <span>{term.word}</span>
      </div>
    {/if}
    {#if up}{@render action(true)}{/if}
  </div>
  {#if meters}
    <div class="home-all-meters">
      {#if says.traffic}<HomeMeterRow meter={says.traffic} />{/if}
      {#if says.premium}<HomeMeterRow meter={says.premium} />{/if}
    </div>
  {/if}
  {#if says.balance && meters}
    <div class="home-all-foot">
      {@render money()}
      {#if !up}{@render action()}{/if}
    </div>
  {/if}
</div>
{@render renew()}
