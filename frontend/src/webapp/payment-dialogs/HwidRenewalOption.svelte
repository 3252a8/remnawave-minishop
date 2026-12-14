<script lang="ts">
  import Checkbox from "$components/ui/checkbox.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import type { CheckoutRenewalOption } from "./CheckoutPeriodOptions.svelte";

  // Renewing extra devices together with the subscription. It costs money and
  // is on by default, so every window that charges for it draws this option.
  let {
    option = null,
    unavailableNote = "",
    checked = $bindable(true),
    t = (key) => key,
  }: {
    option?: CheckoutRenewalOption | null;
    unavailableNote?: string;
    checked?: boolean;
    t?: Translate;
  } = $props();
</script>

{#if option}
  <label class="hwid-renewal-option">
    <Checkbox
      {checked}
      ariaLabel={t("wa_hwid_devices_renewal_checkbox_aria")}
      onCheckedChange={(value) => (checked = value)}
    />
    <span>
      <strong>{option.label}</strong>
      <small>{option.hint}</small>
      {#if option.bonusLabel}
        <small class="hwid-traffic-bonus">{option.bonusLabel}</small>
      {/if}
      {#if option.warning}
        <small class="hwid-renewal-warning">{option.warning}</small>
      {/if}
    </span>
  </label>
{:else if unavailableNote}
  <div class="subscription-purchase-description">
    <p>{unavailableNote}</p>
  </div>
{/if}
