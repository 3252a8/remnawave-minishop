<script lang="ts">
  import {
    boundsOf,
    ownSpacingOf,
    screenSpacingValue,
    spacingSteps,
    withOwnSpacing,
    withScreenSpacingValue,
    type SpacedScreen,
  } from "$lib/admin/themeSpacing";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import { SPACING_NAMES } from "$lib/theme/composition";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";

  // A screen's «Screen» tab: the common spacing of «Spacing and motion», or the screen's
  // own when «Own spacing» is on — then its sliders, starting from what it draws now.
  let {
    at,
    builder,
    screen,
    section,
    hints,
    onchange,
    ondevice,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    screen: SpacedScreen;
    /** The card's `data-section`. */
    section: string;
    /** The prefix of the hints of the sliders. */
    hints: string;
    onchange: (next: ThemeBuilder) => void;
    /** The preview turns to the device a setting is of: the sides are a phone's. */
    ondevice?: (device: "phone" | "desktop") => void;
  } = $props();

  const own = $derived(ownSpacingOf(builder, screen));
  // Switched off and on again, the screen has the spacing it had.
  let left: typeof own;
  function toggle(on: boolean) {
    if (own) left = own;
    onchange(withOwnSpacing(builder, screen, on, left));
  }
  /** The core's point of a slider: «12 px · as in the core». */
  const coreLabel = (text: string) => at("theme_builder_spacing_core", { value: text });
</script>

<section class="cb-card cb-rows" data-section={section}>
  <h3>{at("theme_builder_home_spacing")}</h3>
  <BuilderSettingRow
    label={at("theme_builder_spacing_own")}
    hint={at("theme_builder_spacing_own_hint")}
    checked={Boolean(own)}
    onchange={toggle}
  />
  {#if own}
    {#each SPACING_NAMES as name (name)}
      {const value = $derived(screenSpacingValue(builder, screen, name))}
      <BuilderSettingRow
        label={at(`theme_builder_home_spacing_${name}`)}
        hint={at(`${hints}_${name}_hint`)}
      >
        <BuilderStepSlider
          label={at(`theme_builder_home_spacing_${name}`)}
          value={String(value)}
          items={spacingSteps(boundsOf(screen, name), value, coreLabel)}
          onchange={(next) => {
            if (name === "pad") ondevice?.("phone");
            onchange(withScreenSpacingValue(builder, screen, name, Number(next)));
          }}
        />
      </BuilderSettingRow>
    {/each}
  {/if}
</section>
