<script lang="ts">
  import { onDestroy } from "svelte";
  import {
    BUILDER_PREVIEW_MESSAGE,
    BUILDER_PREVIEW_READY,
    type BuilderPreviewMessage,
  } from "$lib/webapp/builderPreview.svelte";
  import { getSettingsStore } from "$lib/admin/context";
  import { shownSetting } from "$lib/admin/shownSetting";

  // The real Mini App of the shop in a frame of the same origin, drawing the draft an
  // editor sends: nothing is saved and the frame never reloads while the owner edits.
  // A computer is drawn at its own width and scaled down to the frame; so is a phone when
  // the editor gives it a width (`phoneWidth`): a narrow column shows a real phone's layout.
  // A screen wider than that is drawn as it is; the page fills the screen either way.
  let {
    title,
    src,
    message,
    device,
    screenNode,
    frameClass,
    phoneWidth = 0,
  }: {
    title: string;
    src: string;
    message: Omit<BuilderPreviewMessage, "type" | "logo">;
    device: "phone" | "desktop";
    /** The device's screen: the page is scaled to it and fills it. */
    screenNode: HTMLElement | null;
    /** The class tests and the editors' styles find the frame by. */
    frameClass: string;
    /** The phone's own width in pixels, scaled down to the frame; 0 — the frame's width. */
    phoneWidth?: number;
  } = $props();

  const DESKTOP_WIDTH = 1280;
  const settings = getSettingsStore();
  const logo = $derived(String(shownSetting(settings, "WEBAPP_LOGO_URL") || ""));
  let frame = $state<HTMLIFrameElement | null>(null);
  let ready = $state(false);
  /** The width the device is drawn at; 0 — the page simply takes the frame. */
  const ownWidth = $derived(device === "desktop" ? DESKTOP_WIDTH : phoneWidth);
  let page = $state({ width: 0, height: 0, scale: 1 });

  function send(): void {
    const target = frame?.contentWindow;
    if (!target || !ready) return;
    const payload: BuilderPreviewMessage = {
      type: BUILDER_PREVIEW_MESSAGE,
      ...$state.snapshot(message),
      logo,
    };
    target.postMessage(payload, window.location.origin);
  }

  function listen(event: MessageEvent): void {
    if (event.origin !== window.location.origin || event.source !== frame?.contentWindow) return;
    if (event.data?.type !== BUILDER_PREVIEW_READY) return;
    ready = true;
    send();
  }
  window.addEventListener("message", listen);
  onDestroy(() => window.removeEventListener("message", listen));

  $effect(() => {
    void JSON.stringify(message);
    void logo;
    send();
  });

  // The frame is a new document on the other device: it says again when it is ready.
  $effect(() => {
    void device;
    ready = false;
  });

  $effect(() => {
    const own = ownWidth;
    if (!own || !screenNode) return;
    const sizes = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (!width || !height) return;
      const scale = Math.min(1, width / own);
      page = { width: width / scale, height: height / scale, scale };
    });
    sizes.observe(screenNode);
    return () => sizes.disconnect();
  });
</script>

{#key device}
  <iframe
    class={["mini-app-frame", { "is-scaled": ownWidth }, frameClass]}
    {title}
    {src}
    data-screen={message.screen}
    style:width={ownWidth ? `${page.width || ownWidth}px` : undefined}
    style:height={ownWidth && page.height ? `${page.height}px` : undefined}
    style:transform={ownWidth ? `scale(${page.scale})` : undefined}
    bind:this={frame}
  ></iframe>
{/key}

<style>
  .mini-app-frame {
    display: block;
    width: 100%;
    height: 100%;
    border: 0;
    background: var(--admin-bg);
  }
  .mini-app-frame.is-scaled {
    transform-origin: top left;
  }
</style>
