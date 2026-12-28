<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import { X } from "$components/ui/icons.js";
  import type { HomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import type { Translate } from "$lib/webapp/types";

  let {
    dismissals,
    bannerKey,
    t,
    label,
    disabled = false,
  }: {
    dismissals: HomeBannerDismissals;
    bannerKey: string;
    t: Translate;
    label?: string;
    disabled?: boolean;
  } = $props();
  let busy = $state(false);
  let failed = $state(false);

  async function dismiss() {
    busy = true;
    failed = false;
    try {
      await dismissals.dismiss(bannerKey);
    } catch {
      failed = true;
    } finally {
      busy = false;
    }
  }
</script>

<div class="home-banner-dismissal">
  <Button
    type="button"
    variant="ghost"
    size="icon"
    class="home-banner-close"
    aria-label={label || t("wa_home_banner_dismiss")}
    title={label || t("wa_home_banner_dismiss")}
    disabled={disabled || busy}
    onclick={dismiss}><X size={18} /></Button
  >
  {#if failed}<small role="alert">{t("wa_home_banner_dismiss_error")}</small>{/if}
</div>

<style>
  .home-banner-dismissal {
    position: absolute;
    inset-block-start: 0;
    inset-inline-end: 0;
    z-index: 1;
  }
  small {
    position: absolute;
    inset-block-start: 100%;
    inset-inline-end: 4px;
    width: max-content;
    max-width: 13rem;
    padding: 6px 8px;
    border: 1px solid var(--border);
    border-radius: var(--role-radius-tile, var(--radius));
    background: var(--role-surface-raised, var(--panel));
    color: var(--text);
  }
</style>
