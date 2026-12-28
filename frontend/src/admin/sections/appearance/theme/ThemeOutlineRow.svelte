<script lang="ts">
  import { ColorInput } from "$components/ui/index.js";
  import { OUTLINE_HALO, OUTLINE_WIDTH, type BlockOutline } from "$lib/theme/blockOutline";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";

  // «Outline» of a block in the opened row of «Order», on every screen: off by default;
  // on, it is at once the accent, 2 px, a halo of 3 px and the tint (blockOutline.ts).
  let {
    at,
    value,
    onchange,
  }: {
    at: Translate;
    value: BlockOutline | undefined;
    onchange: (next: BlockOutline | undefined) => void;
  } = $props();

  // Switched off and on again, or its own colour left and chosen again: as the owner had it.
  let left: BlockOutline = {};
  let leftColor = "#ff6b8b";
  function toggle(on: boolean) {
    if (value) left = value;
    onchange(on ? left : undefined);
  }
  function setColor(choice: string) {
    if (value?.color) leftColor = value.color;
    put({ color: choice === "own" ? leftColor : undefined });
  }
  const put = (patch: BlockOutline) => onchange({ ...value, ...patch });
  const steps = (bounds: { min: number; max: number }) =>
    Array.from({ length: bounds.max - bounds.min + 1 }, (_, index) => {
      const step = String(bounds.min + index);
      return { value: step, label: `${step} px` };
    });
</script>

<div class="theme-outline" data-block-outline={value ? "on" : "off"}>
  <BuilderSettingRow
    label={at("theme_builder_outline")}
    hint={at("theme_builder_outline_hint")}
    checked={Boolean(value)}
    onchange={toggle}
  />
  {#if value}
    <BuilderSettingRow label={at("theme_builder_outline_color")}>
      <BuilderSegmented
        label={at("theme_builder_outline_color")}
        labelHidden
        value={value.color ? "own" : "accent"}
        items={[
          { value: "accent", label: at("theme_builder_outline_accent") },
          { value: "own", label: at("theme_builder_outline_own") },
        ]}
        onchange={setColor}
      />
      {#if value.color}
        <ColorInput
          value={value.color}
          translate={at}
          ariaLabel={at("theme_builder_outline_color")}
          oninput={(event) =>
            /^#[0-9a-fA-F]{6}$/.test(event.currentTarget.value) &&
            put({ color: event.currentTarget.value.toLowerCase() })}
        />
      {/if}
    </BuilderSettingRow>
    <BuilderSettingRow label={at("theme_builder_outline_width")}>
      <BuilderStepSlider
        label={at("theme_builder_outline_width")}
        value={String(value.width ?? OUTLINE_WIDTH.core)}
        items={steps(OUTLINE_WIDTH)}
        onchange={(width) => put({ width: Number(width) })}
      />
    </BuilderSettingRow>
    <BuilderSettingRow label={at("theme_builder_outline_halo")}>
      <BuilderStepSlider
        label={at("theme_builder_outline_halo")}
        value={String(value.halo ?? OUTLINE_HALO.core)}
        items={steps(OUTLINE_HALO)}
        onchange={(halo) => put({ halo: Number(halo) })}
      />
    </BuilderSettingRow>
    <BuilderSettingRow
      label={at("theme_builder_outline_tint")}
      checked={value.tint !== false}
      onchange={(on) => put({ tint: on ? undefined : false })}
    />
  {/if}
</div>

<style>
  .theme-outline {
    display: grid;
  }
</style>
