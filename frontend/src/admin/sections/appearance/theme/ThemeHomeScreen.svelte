<script lang="ts">
  import { alignOf, withAlign } from "$lib/admin/themeHomeEditor";
  import { screenFull } from "$lib/admin/themeDrawnBlocks.svelte";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import { SCREEN_ALIGNS, type ScreenAlign } from "$lib/theme/composition";
  import type { Translate } from "$lib/webapp/types";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import { ALIGN_DRAWINGS } from "./homeDrawings";
  import ThemeScreenSpacing from "./ThemeScreenSpacing.svelte";

  // «Home → Screen»: where the blocks stand and how much air is between them, at the
  // sides and above them — in pixels.
  let {
    at,
    builder,
    onchange,
    ondevice,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    onchange: (next: ThemeBuilder) => void;
    /** The preview turns to the device a setting is of. */
    ondevice?: (device: "phone" | "desktop") => void;
  } = $props();
</script>

<section class="cb-card" data-section="home-align">
  <h3>{at("theme_builder_home_align")}</h3>
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="align"
      label={at("theme_builder_home_align")}
      labelHidden
      value={alignOf(builder)}
      items={SCREEN_ALIGNS.map((value) => ({
        value,
        label: at(`theme_builder_home_align_${value}`),
        hint: at(`theme_builder_home_align_${value}_hint`),
      }))}
      onchange={(value) => onchange(withAlign(builder, value as ScreenAlign))}
    >
      {#snippet drawing(item, pressed)}
        <BuilderDrawing shapes={ALIGN_DRAWINGS[item.value]} active={pressed} />
      {/snippet}
    </BuilderOptionCards>
    {#if screenFull()}
      <p class="cb-note" role="status" data-align-full>{at("theme_builder_align_full")}</p>
    {/if}
  </div>
</section>

<ThemeScreenSpacing
  {at}
  {builder}
  screen="home"
  section="home-spacing"
  hints="theme_builder_home_spacing"
  {onchange}
  {ondevice}
/>
