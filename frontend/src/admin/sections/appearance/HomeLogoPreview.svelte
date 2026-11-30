<script lang="ts">
  import { onDestroy } from "svelte";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { ExternalLink } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types";
  import {
    logoChannel,
    startLogoSession,
    validLogoSizes,
    type LogoMode,
  } from "$lib/webapp/logoEditor";

  let {
    at,
    prepare,
    height,
    width,
    setHeight,
    setWidth,
  }: {
    at: Translate;
    prepare: () => string;
    height: (mode: LogoMode) => number;
    width: (mode: LogoMode) => number;
    setHeight: (mode: LogoMode, value: number) => void;
    setWidth: (mode: LogoMode, value: number) => void;
  } = $props();
  let channel: BroadcastChannel | undefined;
  function openEditor() {
    const size = (mode: LogoMode) => ({ width: width(mode), height: height(mode) });
    const session = startLogoSession(prepare(), {
      mobile: size("mobile"),
      desktop: size("desktop"),
    });
    channel?.close();
    const active = new BroadcastChannel(logoChannel(session.id));
    channel = active;
    active.onmessage = ({ data }) => {
      if (data?.type !== "apply" || !validLogoSizes(data.sizes)) return;
      for (const mode of ["desktop", "mobile"] as const) {
        setWidth(mode, data.sizes[mode].width);
        setHeight(mode, data.sizes[mode].height);
      }
      active.postMessage({ type: "applied" });
    };
    window.open(session.url, "_blank", "noopener");
  }
  onDestroy(() => channel?.close());
</script>

<AdminButton variant="ghost" onclick={openEditor}
  ><ExternalLink size={16} />{at("appearance_logo_preview")}</AdminButton
>
