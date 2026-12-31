<script lang="ts">
  import { paymentProviderDisplay, paymentProviderLabel } from "$lib/admin/paymentTable.js";

  let {
    provider,
    label = "",
    at = (_key, _params, fallback) => fallback || "",
    wrapPhrases = false,
  }: {
    provider: string | null | undefined;
    /** A more exact name than the one of the system: the terminal or the button of a method. */
    label?: string;
    at?: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    /** Wrap every label shown without a logo; needs a column wide enough for whole words. */
    wrapPhrases?: boolean;
  } = $props();

  const providerDisplay = $derived(paymentProviderDisplay(provider));
  const providerLabel = $derived(label || paymentProviderLabel(provider, at));
  const logoUrl = $derived(providerDisplay.logoUrl);
  const wraps = $derived(
    provider === "subscription_days" || provider === "promo" || (wrapPhrases && !logoUrl)
  );
  let failedLogo = $state<string>();
</script>

<span
  class={["admin-payment-provider", { "admin-payment-provider-wrap": wraps }]}
  title={providerLabel}
>
  <span class="admin-payment-provider-logo" aria-hidden="true">
    {#if logoUrl && logoUrl !== failedLogo}
      <img
        src={logoUrl}
        alt=""
        loading="lazy"
        decoding="async"
        onerror={(event) => (failedLogo = event.currentTarget.getAttribute("src") ?? undefined)}
      />
    {:else}
      {providerDisplay.fallbackEmoji}
    {/if}
  </span>
  <span class="admin-payment-provider-name">{providerLabel}</span>
</span>

<style>
  .admin-payment-provider {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
    max-width: 100%;
  }

  .admin-payment-provider-logo {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    flex: 0 0 28px;
    overflow: hidden;
    font-size: 22px;
    line-height: 1;
  }

  .admin-payment-provider-logo img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: contain;
  }

  .admin-payment-provider-name {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .admin-payment-provider-wrap {
    gap: 6px;
  }

  .admin-payment-provider-wrap .admin-payment-provider-logo {
    width: 18px;
    height: 18px;
    flex-basis: 18px;
    font-size: 15px;
  }

  .admin-payment-provider-wrap .admin-payment-provider-name {
    white-space: normal;
    overflow-wrap: anywhere;
    text-overflow: clip;
    line-height: 1.25;
  }
</style>
