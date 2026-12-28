<script lang="ts">
  import { onMount } from "svelte";
  import AdminButton from "$components/patterns/admin/AdminButton.svelte";
  import {
    DIALOG_SCALES,
    dialogSample,
    dialogsChoice,
    dialogsScale,
    dialogsStops,
    openDialogSample,
    watchDialogSample,
    withDialogsChoice,
    withDialogsScale,
  } from "$lib/admin/themeDialogsEditor.svelte";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import { THEME_SHELL_SETTINGS } from "$lib/theme/looks";
  import type { Translate } from "$lib/webapp/types";
  import type { Shape } from "../../../builder/drawing";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";
  import ThemeToastPlace from "./ThemeToastPlace.svelte";

  // «Windows and notices»: where the windows of the cabinet open, how dark and blurred the
  // screen under them grows, where the short notices appear (ThemeToastPlace). The purchase
  // windows follow their template. The samples show them in the preview.
  let {
    at,
    builder,
    baseLooks = {},
    ondevice,
    onshow,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    baseLooks?: Record<string, string>;
    /** A choice shows on one of the devices only: the preview takes it. */
    ondevice?: (device: "phone" | "desktop") => void;
    /** A sample was asked for: the preview comes in sight. */
    onshow?: () => void;
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  onMount(watchDialogSample);

  const screen: Shape = ["ghost", 22, 4, 76, 70, 8];
  const DRAWINGS: Record<string, Shape[]> = {
    center: [screen, ["on", 32, 24, 56, 30, 6]],
    sheet: [screen, ["on", 22, 40, 76, 34, 8]],
    page: [
      ["on", 22, 4, 76, 70, 8],
      ["text", 32, 14, 40, 6],
    ],
  };
</script>

<section class="cb-card" data-section="dialogs-sample">
  <div class="cb-card-body">
    <p class="cb-note">{at("theme_builder_dialogs_note")}</p>
    <AdminButton
      data-dialog-sample=""
      aria-pressed={dialogSample.open}
      onclick={() => {
        if (dialogSample.open) {
          dialogSample.open = false;
          return;
        }
        openDialogSample();
        onshow?.();
      }}
    >
      {dialogSample.open
        ? at("theme_builder_dialogs_sample_close")
        : at("theme_builder_dialogs_sample")}
    </AdminButton>
  </div>
</section>
<section class="cb-card" data-section="dialogs-place">
  <h3>{at("theme_builder_dialogs_place")}</h3>
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="place"
      label={at("theme_builder_dialogs_place")}
      labelHidden
      value={dialogsChoice(builder, "place", baseLooks)}
      items={Object.keys(THEME_SHELL_SETTINGS.dialog_place.values).map((value) => ({
        value,
        label: at(`theme_builder_dialogs_place_${value}`),
      }))}
      onchange={(value) => {
        onchange(withDialogsChoice(builder, "place", value, baseLooks));
        // A window shows only on a window.
        openDialogSample();
      }}
    >
      {#snippet drawing(item, pressed)}
        <BuilderDrawing shapes={DRAWINGS[item.value] || []} active={pressed} />
      {/snippet}
    </BuilderOptionCards>
  </div>
</section>
<!-- The shade and the blur under a window: exact values, the core's marked. A window over
     the whole screen has nothing under it. -->
{#if dialogsChoice(builder, "place", baseLooks) !== "page"}
  <section class="cb-card cb-rows" data-section="dialogs-shade">
    <h3>{at("theme_builder_dialogs_shade")}</h3>
    {#each DIALOG_SCALES as [field] (field)}
      {const value = $derived(dialogsScale(builder, field))}
      <BuilderSettingRow
        label={at(`theme_builder_dialogs_${field}`)}
        hint={at(`theme_builder_dialogs_${field}_hint`)}
      >
        <BuilderStepSlider
          label={at(`theme_builder_dialogs_${field}`)}
          value={String(value)}
          items={dialogsStops(field, value, (text) =>
            at("theme_builder_dialogs_core", { value: text })
          )}
          onchange={(next) => {
            onchange(withDialogsScale(builder, field, Number(next)));
            openDialogSample();
          }}
        />
      </BuilderSettingRow>
    {/each}
  </section>
{/if}
<ThemeToastPlace {at} {builder} {baseLooks} {ondevice} {onshow} {onchange} />
