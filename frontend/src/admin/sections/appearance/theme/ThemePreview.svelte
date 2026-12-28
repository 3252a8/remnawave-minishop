<script lang="ts">
  import { onMount } from "svelte";
  import { watchDrawnBlocks } from "$lib/admin/themeDrawnBlocks.svelte";
  import type { Snippet } from "svelte";
  import type { Translate } from "$lib/webapp/types";
  import type { BuilderPreviewMessage } from "$lib/webapp/builderPreview.svelte";
  import { heroPreview, PREVIEW_SWITCH_STATES } from "$lib/admin/themeHeroEditor.svelte";
  import type { PreviewCustomerState } from "$lib/webapp/previewCustomer";
  import { AdminSelect } from "$components/patterns/admin/index.js";
  import BuilderPreviewPane from "../../../builder/BuilderPreviewPane.svelte";
  import MiniAppFrame from "../../../builder/MiniAppFrame.svelte";

  // The real Mini App of the shop drawing the theme editor's draft (MiniAppFrame).
  let {
    at,
    src,
    message,
    device = $bindable<"phone" | "desktop">("phone"),
    large,
    top,
  }: {
    at: Translate;
    src: string;
    message: Omit<BuilderPreviewMessage, "type" | "logo">;
    device?: "phone" | "desktop";
    large?: { on: boolean; toggle: () => void };
    /** Above the devices: what the open section offers to see (the open menu). */
    top?: Snippet;
  } = $props();
  onMount(watchDrawnBlocks);

  let screenNode = $state<HTMLElement | null>(null);
  /** A phone of 390 logical pixels, scaled down to the column: the cabinet as on a real one. */
  const PHONE_WIDTH = 390;

  const labels = $derived({
    device: at("theme_builder_preview_device"),
    phone: at("theme_builder_preview_phone"),
    desktop: at("theme_builder_preview_desktop"),
    note: at("theme_builder_preview_note"),
    large: at("theme_builder_preview_large"),
    back: at("theme_builder_preview_back"),
  });
</script>

<!-- The state of the customer the preview shows: from any section, saved nowhere. -->
{#snippet tools()}
  <div class="theme-preview-state" data-preview-state>
    <AdminSelect
      ariaLabel={at("theme_builder_preview_state")}
      value={heroPreview.state || "demo"}
      items={PREVIEW_SWITCH_STATES.map((state) => ({
        value: state || "demo",
        label: at(`theme_builder_preview_state_${state || "demo"}`),
      }))}
      onValueChange={(value: string) =>
        (heroPreview.state = value === "demo" ? "" : (value as PreviewCustomerState))}
    />
  </div>
{/snippet}

<BuilderPreviewPane {labels} bind:device fill bind:screenNode {large} {top} {tools}>
  {#snippet screen(shownOn)}
    <MiniAppFrame
      title={at("theme_builder_preview_title")}
      {src}
      {message}
      device={shownOn}
      {screenNode}
      frameClass="theme-preview-frame"
      phoneWidth={PHONE_WIDTH}
    />
  {/snippet}
</BuilderPreviewPane>

<style>
  /* Left of the devices, as wide as the column lets it. */
  .theme-preview-state {
    grid-row: 1;
    grid-column: 1;
    justify-self: start;
    min-width: 0;
    max-width: 100%;
  }
</style>
