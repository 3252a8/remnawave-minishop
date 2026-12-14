<script lang="ts">
  import AnimatedNumber from "$components/patterns/webapp/AnimatedNumber.svelte";
  import { moneyParts } from "../checkoutMoney.js";

  // A sum that rolls and reads exactly as the sums written around it.
  let {
    amount,
    currency,
    sign = true,
    animated = true,
    replaceAnimations = false,
  }: {
    amount: number;
    currency: string;
    /** With the currency after the figures. */
    sign?: boolean;
    animated?: boolean;
    replaceAnimations?: boolean;
  } = $props();

  const parts = $derived(moneyParts(amount, currency));
</script>

<!-- Russian groups thousands with the same space formatMoney uses in every language. -->
<AnimatedNumber
  value={parts.whole}
  suffix={`${parts.fraction}${sign ? parts.sign : ""}`}
  ariaLabel={sign ? parts.text : parts.figures}
  locales="ru"
  format={{ maximumFractionDigits: 0 }}
  {animated}
  {replaceAnimations}
/>
