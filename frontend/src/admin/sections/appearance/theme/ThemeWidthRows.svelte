<script lang="ts">
  import type { DeviceWidth, RowWidths } from "$lib/admin/themeBlockWidths";
  import { BLOCK_WIDTHS, type BlockWidth } from "$lib/theme/composition";
  import { PHONE_WIDTHS, type PhoneWidth } from "$lib/theme/phoneWidths";
  import type { Translate } from "$lib/webapp/types";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import { WIDTH_DRAWINGS } from "./homeDrawings";

  // The width of a block in «Order» of any screen: a row for a phone, a row for a computer,
  // each only in a list that stands there. The pressed card is what the screen draws, and a
  // choice shows itself: the preview turns to its device. Beside a block left alone in part
  // of its row, one press puts the next block.
  let {
    at,
    widths,
    note = "",
    partners = {},
    onpartner = () => {},
    onchange,
    ondevice,
  }: {
    at: Translate;
    widths: RowWidths;
    /** Why there is nothing to choose for a phone or at all: said instead of the choice. */
    note?: string;
    /** What may take the empty place beside the block, by device: its name to offer. */
    partners?: { phone?: string; desktop?: string };
    onpartner?: (device: "phone" | "desktop") => void;
    onchange: (choice: DeviceWidth) => void;
    ondevice?: (device: "phone" | "desktop") => void;
  } = $props();
  const id = $props.id();

  function choose(choice: DeviceWidth) {
    ondevice?.(choice.device);
    // The pressed card again changes nothing: the theme stays as it was.
    if (choice.width !== widths[choice.device]) onchange(choice);
  }
</script>

{#snippet cards(
  device: "phone" | "desktop",
  offered: readonly BlockWidth[],
  pick: (value: string) => void
)}
  <BuilderOptionCards
    kind={device === "phone" ? "phone-width" : "width"}
    label={at(`theme_builder_width_on_${device}`)}
    value={String(widths[device])}
    items={offered.map((width) => ({
      value: String(width),
      label: at(`theme_builder_home_width_${width}`),
    }))}
    onchange={pick}
  >
    {#snippet drawing(option, pressed)}
      <BuilderDrawing shapes={WIDTH_DRAWINGS[option.value]} active={pressed} />
    {/snippet}
  </BuilderOptionCards>
  {#if partners[device]}
    <p class="cb-change" data-row-partner={device}>
      <span>{at("theme_builder_width_free")}</span>
      <button
        type="button"
        onclick={() => {
          ondevice?.(device);
          onpartner(device);
        }}>{at("theme_builder_width_partner", { block: partners[device] })}</button
      >
    </p>
  {/if}
{/snippet}

<div class="theme-widths" role="group" aria-labelledby={id} data-widths>
  <strong {id}>{at("theme_builder_home_width")}</strong>
  {#if note}
    <p class="cb-note" data-width-note>{note}</p>
  {/if}
  {#if !note && widths.phone}
    {@render cards("phone", PHONE_WIDTHS, (value) =>
      choose({ device: "phone", width: Number(value) as PhoneWidth })
    )}
  {/if}
  {#if widths.desktop}
    {@render cards("desktop", BLOCK_WIDTHS, (value) =>
      choose({ device: "desktop", width: Number(value) as BlockWidth })
    )}
  {/if}
</div>

<style>
  .theme-widths {
    display: grid;
    gap: 10px;
    min-width: 0;
  }
  .theme-widths > strong {
    font-size: 13px;
    font-weight: 600;
  }
  /* Under the heading «Width» the devices are its lines. */
  .theme-widths :global(.cb-field-label) {
    color: var(--admin-muted);
    font-weight: 500;
  }
</style>
