<script lang="ts">
  import { groupProviderInfo } from "$lib/admin/settingsSections";
  import type { PaymentProvider } from "$lib/admin/settingsPayments";

  // The logo of a payment system, or the first letters of its name.
  let { provider, size = 32 }: { provider: PaymentProvider; size?: number } = $props();

  const info = $derived(
    groupProviderInfo(
      [provider.toggle, ...provider.connection, ...provider.rare].flatMap((field) =>
        field ? [field] : []
      )
    )
  );
  let failed = $state("");
  const logo = $derived(info?.logoUrl && info.logoUrl !== failed ? info.logoUrl : "");
</script>

<span
  class={["payment-mark", { "admin-provider-logo-fallback": !logo }]}
  style:--mark={`${size}px`}
  aria-hidden="true"
>
  {#if logo}<img src={logo} alt="" onerror={() => (failed = logo)} />
  {:else}{info?.logoFallback || provider.id.slice(0, 2).toUpperCase()}{/if}
</span>

<style>
  .payment-mark {
    display: grid;
    flex: none;
    place-items: center;
    width: var(--mark);
    height: var(--mark);
    overflow: hidden;
    border-radius: 28%;
    background: var(--admin-surface-2);
    color: var(--admin-text);
    font-size: calc(var(--mark) * 0.34);
    font-weight: 700;
  }
  img {
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
</style>
