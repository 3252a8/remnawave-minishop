<script lang="ts">
  import { formatMoney } from "$lib/webapp/formatters.js";
  import { isStarsPaymentMethod, type BillingPlan } from "$lib/webapp/tariffs.js";

  // A price in a list of choices: plain text that reads as AnimatedPrice does.
  // Rolling digits cost a hundred elements each, so only the sum to pay rolls.
  let { plan = null, method = "" }: { plan?: BillingPlan | null; method?: string } = $props();

  const stars = $derived(isStarsPaymentMethod(method) && Number(plan?.stars_price || 0) > 0);
  const text = $derived(
    stars
      ? `${Number(plan?.stars_price).toLocaleString()} ⭐`
      : formatMoney(Number(plan?.price || 0), String(plan?.currency || "RUB").toUpperCase())
  );
</script>

<span class="animated-price is-still">{text}</span>
