<script lang="ts">
  import Dialog from "$components/ui/dialog.svelte";
  import { ArrowRight, Smartphone } from "$components/ui/icons.js";
  import {
    inTelegram,
    installPlatform,
    requestInstall,
    standalone,
  } from "$lib/webapp/pwaInstall.svelte";
  import type { Translate } from "$lib/webapp/types";
  let { t }: { t: Translate } = $props();
  let open = $state(false),
    busy = $state(false);
  const platform = installPlatform();
  const steps = {
    ios: ["wa_install_ios_one", "wa_install_ios_two"],
    android: ["wa_install_android_one", "wa_install_android_two"],
    desktop: ["wa_install_desktop_one", "wa_install_desktop_two"],
  }[platform];
  async function install() {
    if (busy) return;
    busy = true;
    try {
      open = !(await requestInstall());
    } finally {
      busy = false;
    }
  }
</script>

{#if !inTelegram() && !standalone()}
  <button
    type="button"
    class="settings-row"
    data-webapp-action="install-shortcut"
    disabled={busy}
    onclick={install}
    ><Smartphone size={21} /><span><strong>{t("wa_install_shortcut")}</strong></span><ArrowRight
      size={17}
    /></button
  >
{/if}
<Dialog
  {open}
  title={t("wa_install_shortcut")}
  closeLabel={t("wa_close")}
  onclose={() => (open = false)}
  class="payment-dialog-card"
  portal
  ><ol class="instructions"
    >{#each steps as step (step)}<li>{t(step)}</li>{/each}</ol
  ></Dialog
>

<style>
  .instructions {
    display: grid;
    gap: 0.8em;
    padding-inline-start: 1.5em;
    line-height: 1.5;
    margin: 0.5em 0 1em;
  }
</style>
