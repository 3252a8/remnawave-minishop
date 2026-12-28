<script lang="ts">
  import { onDestroy } from "svelte";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { ExternalLink } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types";
  import {
    logoChannel,
    startLogoSession,
    validLogoSizes,
    type LogoSizes,
  } from "$lib/webapp/logoEditor";

  // «Change the bounds on the home screen»: the home screen in a tab of its own with the
  // draft of the theme and handles on the logo; the sizes come back to the sliders.
  let {
    at,
    prepare,
    sizes,
    onapply,
  }: {
    at: Translate;
    /** Keeps the draft for the tab and gives its address. */
    prepare: () => string;
    sizes: LogoSizes;
    onapply: (sizes: LogoSizes) => void;
  } = $props();
  let channel: BroadcastChannel | undefined;
  function openEditor() {
    const session = startLogoSession(prepare(), $state.snapshot(sizes));
    channel?.close();
    const active = new BroadcastChannel(logoChannel(session.id));
    channel = active;
    active.onmessage = ({ data }) => {
      if (data?.type !== "apply" || !validLogoSizes(data.sizes)) return;
      onapply(data.sizes);
      active.postMessage({ type: "applied" });
    };
    window.open(session.url, "_blank", "noopener");
  }
  onDestroy(() => channel?.close());
</script>

<AdminButton size="sm" data-logo-bounds onclick={openEditor}
  ><ExternalLink size={16} />{at("appearance_logo_preview")}</AdminButton
>
