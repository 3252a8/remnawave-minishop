<script lang="ts">
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import {
    drawnPicture,
    PICTURE_SIDES,
    PICTURE_SIZE,
    PICTURE_STRENGTH,
    type BlockPicture,
    type PictureSide,
  } from "$lib/theme/blockPicture";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";
  import ThemeMediaPicker from "./ThemeMediaPicker.svelte";

  // «Picture in the block» under «Outline» in the opened row of «Order», on every screen:
  // off by default; with a picture chosen, its side, size and strength (blockPicture.ts).
  // Another picture keeps the side; the size and the strength are those of its kind.
  let {
    at,
    block,
    value,
    pictures,
    onchange,
  }: {
    at: Translate;
    /** The name of the block, for the window of the library. */
    block: string;
    value: BlockPicture | undefined;
    pictures: CheckoutPictures;
    onchange: (next: BlockPicture | undefined) => void;
  } = $props();

  const drawn = $derived(value ? drawnPicture(value) : null);
  const put = (patch: Partial<BlockPicture>) => value && onchange({ ...value, ...patch });
  function choose(source: string) {
    if (!source) onchange(undefined);
    else onchange({ source, ...(value?.side ? { side: value.side } : {}) });
  }
  /** The stops of a slider, with the value of a theme between them. */
  function stops(range: { min: number; max: number; step: number }, unit: string, now: number) {
    const values = [now];
    for (let stop = range.min; stop <= range.max; stop += range.step)
      if (stop !== now) values.push(stop);
    return values
      .sort((a, b) => a - b)
      .map((stop) => ({ value: String(stop), label: `${stop} ${unit}` }));
  }
</script>

<div class="theme-picture" data-block-picture-row={value ? "on" : "off"}>
  <BuilderSettingRow
    label={at("theme_builder_picture")}
    hint={at("theme_builder_picture_hint")}
    wide
  >
    <ThemeMediaPicker
      {at}
      label={block}
      value={value?.source || ""}
      none={at("theme_builder_picture_none")}
      {pictures}
      kind="block"
      onchange={choose}
    />
  </BuilderSettingRow>
  {#if drawn}
    <BuilderSettingRow label={at("theme_builder_picture_side")}>
      <BuilderSegmented
        label={at("theme_builder_picture_side")}
        labelHidden
        value={drawn.side}
        items={PICTURE_SIDES.map((side) => ({
          value: side,
          label: at(`theme_builder_picture_side_${side}`),
        }))}
        onchange={(side) => put({ side: side as PictureSide })}
      />
    </BuilderSettingRow>
    <BuilderSettingRow label={at("theme_builder_picture_size")}>
      <BuilderStepSlider
        label={at("theme_builder_picture_size")}
        value={String(drawn.size)}
        items={stops(PICTURE_SIZE, "px", drawn.size)}
        onchange={(size) => put({ size: Number(size) })}
      />
    </BuilderSettingRow>
    <BuilderSettingRow label={at("theme_builder_picture_strength")}>
      <BuilderStepSlider
        label={at("theme_builder_picture_strength")}
        value={String(drawn.strength)}
        items={stops(PICTURE_STRENGTH, "%", drawn.strength)}
        onchange={(strength) => put({ strength: Number(strength) })}
      />
    </BuilderSettingRow>
  {/if}
</div>

<style>
  .theme-picture {
    display: grid;
  }
</style>
