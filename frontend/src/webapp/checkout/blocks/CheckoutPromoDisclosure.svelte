<script lang="ts">
  import { ChevronRight } from "$components/ui/icons.js";
  import CheckoutPromoRow from "../../CheckoutPromoRow.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  let {
    value = "",
    appliedCode = "",
    isError = false,
    status = "",
    onApply,
    onClear,
    onValueChange,
    t,
  }: {
    value?: string;
    appliedCode?: string;
    isError?: boolean;
    status?: string;
    onApply: () => unknown;
    onClear: () => unknown;
    onValueChange: (value: string) => void;
    t: Translate;
  } = $props();

  let open = $state(false);
  const expanded = $derived(open || Boolean(appliedCode) || Boolean(value.trim()));

  // A code that came with the window opens the row; erasing it must not close
  // the field the customer is typing in.
  function change(next: string) {
    open = true;
    onValueChange(next);
  }
  function clear() {
    open = true;
    void onClear();
  }
</script>

<div class={["co-disclosure co-promo-disclosure", { "is-open": expanded }]}>
  {#if !expanded}
    <button type="button" class="co-row-button" aria-expanded="false" onclick={() => (open = true)}>
      <span class="co-row-label is-strong">{t("wa_co_promo_label")}</span>
      <span class="co-row-value is-accent">
        {t("wa_co_promo_add")}
        <ChevronRight size={16} />
      </span>
    </button>
  {:else}
    <div class="co-disclosure-body">
      <CheckoutPromoRow
        {value}
        {appliedCode}
        {isError}
        {status}
        onApply={() => void onApply()}
        onClear={clear}
        onValueChange={change}
        {t}
      />
      {#if isError && status}
        <small class="checkout-quote-error" role="alert">{status}</small>
      {/if}
    </div>
  {/if}
</div>
