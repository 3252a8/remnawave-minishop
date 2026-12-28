<script lang="ts">
  import { AnimatedPrice } from "$components/patterns/webapp/index.js";
  import type { PlanView, Translate } from "$lib/webapp/types.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";

  // The line of a wide window that says what is charged. It knows every price
  // the pay button of the other windows shows: partly paid from a balance, with
  // a promo code, set by the payment provider, or plain. A window that has its
  // prices as ready texts gives `priceText`, and `partnerPrice` for an old and a
  // new one; only plans roll their digits.
  let {
    priceText = "",
    partnerPrice = null,
    promoPrice = null,
    plan = null,
    fixedText = "",
    method = "",
    animated = true,
    updateIntervalMs = 0,
    t,
  }: {
    priceText?: string;
    partnerPrice?: { base: string; discounted: string } | null;
    promoPrice?: { base: PlanView; discounted: PlanView } | null;
    plan?: PlanView | null;
    /** Words instead of an amount, where the provider sets it. */
    fixedText?: string;
    method?: string;
    animated?: boolean;
    updateIntervalMs?: number;
    t: Translate;
  } = $props();

  const until = $derived(checkoutFrame().totalUntil || "");
</script>

{#snippet amount(value: PlanView | null)}
  <AnimatedPrice plan={value} {method} {animated} {updateIntervalMs} />
{/snippet}

<div class="co-total">
  <span class="co-total-label"
    >{until ? t("wa_co_total_until", { date: until }) : t("wa_co_total")}</span
  >
  <span class={["co-total-price", { "is-text": !partnerPrice && Boolean(fixedText) }]}>
    {#if partnerPrice}
      <s>{partnerPrice.base}</s> <b>{partnerPrice.discounted}</b>
    {:else if fixedText}
      <b>{fixedText}</b>
    {:else if priceText}
      <b>{priceText}</b>
    {:else if promoPrice}
      <s>{@render amount(promoPrice.base)}</s> <b>{@render amount(promoPrice.discounted)}</b>
    {:else}
      <b>{@render amount(plan)}</b>
    {/if}
  </span>
</div>
