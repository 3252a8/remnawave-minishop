<script lang="ts">
  import { groupProviderInfo } from "$lib/admin/settingsSections";
  import type { PaymentProvider } from "$lib/admin/settingsPayments";

  // The logo of a payment system, or the first letters of its name. A system the panel has no
  // settings for has the name alone.
  let {
    provider,
    name = "",
    size = 32,
  }: { provider?: PaymentProvider; name?: string; size?: number } = $props();

  const info = $derived(
    provider
      ? groupProviderInfo(
          [
            provider.toggle,
            ...provider.connection,
            ...provider.rare,
            // Telegram Stars names its logo only beside its button.
            ...provider.buttons.flatMap((button) => Object.values(button.labels)),
          ].flatMap((field) => (field ? [field] : []))
        )
      : null
  );
  let failed = $state("");
  const logo = $derived(info?.logoUrl && info.logoUrl !== failed ? info.logoUrl : "");
  // The only transparent logo with dark letters: a dark theme would swallow them.
  const darkInk = $derived(logo.endsWith("/freekassa.png"));
</script>

<span
  class={["payment-mark", { "admin-provider-logo-fallback": !logo, "is-dark-ink": darkInk }]}
  style:--mark={`${size}px`}
  aria-hidden="true"
>
  {#if logo}<img src={logo} alt="" onerror={() => (failed = logo)} />
  {:else}{info?.logoFallback || (provider?.id ?? name).slice(0, 2).toUpperCase()}{/if}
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
  /* The paper of a logo does not follow the theme, like that of a QR code. */
  .is-dark-ink {
    --mark-paper: #fff;
    background: var(--mark-paper);
  }
  img {
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
</style>
