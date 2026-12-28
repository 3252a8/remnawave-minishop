<script lang="ts">
  import { formatMoney } from "$lib/webapp/formatters.js";
  import type { Translate } from "$lib/webapp/types.js";
  import CheckoutLead from "../../parts/CheckoutLead.svelte";
  import CheckoutMoney from "./CheckoutMoney.svelte";

  // The sum of a top-up in poster print, and what the balance becomes with it.
  let {
    balance,
    amount,
    payable = true,
    currency = "RUB",
    animated = false,
    t,
  }: {
    balance: number;
    amount: number;
    /** A sum out of range adds nothing: the line then names the balance as it is. */
    payable?: boolean;
    currency?: string;
    animated?: boolean;
    t: Translate;
  } = $props();

  const now = $derived(formatMoney(balance, currency));
  const after = $derived(formatMoney(balance + amount, currency));
  const cells = $derived([
    { key: "now", label: t("wa_co_topup_current"), value: now },
    ...(payable ? [{ key: "after", label: t("wa_co_topup_becomes"), value: after }] : []),
  ]);
</script>

{#snippet sum()}<CheckoutMoney {amount} {currency} {animated} />{/snippet}

<CheckoutLead
  length={formatMoney(amount, currency).length}
  tag={t("wa_co_topup_sum")}
  text={payable ? t("wa_co_topup_from_to", { now, after }) : t("wa_co_topup_only_now", { now })}
  heading={sum}
  note={t("wa_co_topup_sum_long")}
  {cells}
/>
