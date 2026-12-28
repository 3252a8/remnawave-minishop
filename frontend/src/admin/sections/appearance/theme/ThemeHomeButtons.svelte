<script lang="ts">
  import {
    buttonsLayoutOf,
    homeButtonsOf,
    movedButton,
    toggledButton,
    withButtonsLayout,
  } from "$lib/admin/themeHomeEditor";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import { BUTTONS_LAYOUTS, type ButtonsLayout } from "$lib/theme/composition";
  import type { HomeButton } from "$lib/theme/homeComposition";
  import type { Translate } from "$lib/webapp/types";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderOrderList, {
    type BuilderOrderLabels,
  } from "../../../builder/BuilderOrderList.svelte";
  import { BUTTONS_DRAWINGS } from "./homeDrawings";

  // «Home → Buttons»: which buttons the home screen has and how they stand. The main
  // one follows the state of the subscription and comes first; the theme orders the rest.
  let {
    at,
    builder,
    onchange,
  }: { at: Translate; builder: ThemeBuilder; onchange: (next: ThemeBuilder) => void } = $props();

  const layout = $derived(buttonsLayoutOf(builder));
  const buttons = $derived(homeButtonsOf(builder));
  const labels: BuilderOrderLabels = $derived({
    drag: (name) => at("theme_builder_home_button_drag", { button: name }),
    up: (name) => at("theme_builder_home_button_up", { button: name }),
    down: (name) => at("theme_builder_home_button_down", { button: name }),
    hide: (name) => at("theme_builder_home_button_hide", { button: name }),
    show: (name) => at("theme_builder_home_button_show", { button: name }),
    pinned: at("theme_builder_home_block_pinned"),
    moved: (block, place, total) => at("checkout_layout_moved", { block, place, total }),
  });
</script>

<section class="cb-card" data-section="home-buttons-layout">
  <h3>{at("theme_builder_home_buttons_layout")}</h3>
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="buttons"
      label={at("theme_builder_home_buttons_layout")}
      labelHidden
      value={layout}
      items={BUTTONS_LAYOUTS.map((value) => ({
        value,
        label: at(`theme_builder_home_buttons_layout_${value}`),
        hint: at(`theme_builder_home_buttons_layout_${value}_hint`),
      }))}
      onchange={(value) => onchange(withButtonsLayout(builder, value as ButtonsLayout))}
    >
      {#snippet drawing(item, pressed)}
        <BuilderDrawing shapes={BUTTONS_DRAWINGS[item.value]} active={pressed} />
      {/snippet}
    </BuilderOptionCards>
    <p class="cb-note" data-buttons-preview-note>{at("theme_builder_home_buttons_preview")}</p>
  </div>
</section>

<section class="cb-card" data-section="home-buttons">
  <h3>{at("theme_builder_home_buttons")}</h3>
  <div class="cb-card-body">
    <p class="cb-note">{at("theme_builder_home_buttons_hint")}</p>
    <BuilderOrderList
      label={at("theme_builder_home_buttons")}
      items={buttons.map((button) => ({
        key: button.type,
        name: at(`theme_builder_home_button_${button.type}`),
        note: button.hidden
          ? at("theme_builder_home_block_hidden")
          : at(`theme_builder_home_button_${button.type}_note`),
        hidden: button.hidden,
        hideable: true,
      }))}
      {labels}
      onmove={(from, to) => onchange(movedButton(builder, from, to))}
      ontoggle={(type) => onchange(toggledButton(builder, type as HomeButton))}
    />
  </div>
</section>
