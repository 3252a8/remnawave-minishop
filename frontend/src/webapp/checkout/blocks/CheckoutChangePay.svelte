<script lang="ts">
  import { ArrowRight } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import { priceLabel } from "$lib/webapp/tariffs.js";
  import type { TariffChangeAction, Translate } from "$lib/webapp/types.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import { priceMethod } from "../checkoutTariffs.js";
  import CheckoutTotal from "./CheckoutTotal.svelte";

  // The last block of a tariff change: what is paid for the chosen way and the
  // button. It stands inside the window, so it knows whether that is a wide one.
  let {
    action,
    tariff,
    method = "",
    view = "inline",
    disabled = false,
    animated = true,
    t,
    onPay,
  }: {
    action: TariffChangeAction;
    /** The new tariff: the window shows it, the button says it to a screen reader. */
    tariff: string;
    method?: string;
    view?: string;
    disabled?: boolean;
    animated?: boolean;
    t: Translate;
    onPay: () => void;
  } = $props();

  const frame = checkoutFrame();
  const paying = $derived(action.kind === "payment");
  const total = $derived(frame.wide && paying);
  const apart = $derived(Boolean(frame.priceApart) && paying && !total);
  const shownMethod = $derived(priceMethod(action, method));
  const price = $derived(priceLabel(action, shownMethod));
  // Only a difference is added to what is already paid; a package or a period has its own price.
  const difference = $derived(action.mode === "paid_diff");
  const text = $derived.by(() => {
    if (!paying) return t("wa_co_change_go");
    if (total || apart) return t(difference ? "wa_co_change_paid" : "wa_pay");
    return difference ? t("wa_tariff_change_pay_diff", { price }) : `${t("wa_pay")} ${price}`;
  });
  /** Starts with the words on the button, so it can be called by them. */
  const name = $derived.by(() => {
    if (!paying) return t("wa_co_change_apply", { tariff });
    return t(difference ? "wa_co_change_pay" : "wa_co_change_buy", { price, tariff });
  });
</script>

{#if total}<CheckoutTotal plan={action} method={shownMethod} {animated} {t} />{/if}
<Button
  class="wide bottom-action payment-submit-button"
  aria-label={name}
  onclick={onPay}
  {disabled}
>
  {text}
  {#if apart}<b class="co-pay-price">{price}</b>{/if}
  {#if view !== "bar" && !frame.wide}<ArrowRight size={17} />{/if}
</Button>
