<script lang="ts">
  import type { Snippet } from "svelte";
  import { checkoutFrame } from "../checkoutFrame.js";
  import { leadLetters } from "../leadPrint.js";
  import type { PlateScale } from "../plateScale.js";
  import type { PlateCell } from "../plateCells.js";
  import CheckoutPlate from "./CheckoutPlate.svelte";

  // What the window is about, in poster print: a tariff's name, "3 → 4" or the
  // sum of a top-up, with a tag beside it and a line of words under it. On a plate
  // the numbers of that line stand in cells.
  let {
    title = "",
    tag = "",
    label = "",
    corner = "",
    text = "",
    length = 0,
    heading,
    side,
    note = tag,
    cells = [],
    scale = null,
    children,
  }: {
    title?: string;
    tag?: string;
    /** The owner's caption and sign of the tariff: under the tag, or over the name on a plate. */
    label?: string;
    corner?: string;
    text?: string;
    /** Letters of a title drawn by `heading`: long ones take a smaller print. */
    length?: number;
    heading?: Snippet;
    side?: Snippet;
    /** On a plate: the words beside the title, by default the tag. */
    note?: string;
    cells?: readonly PlateCell[];
    scale?: PlateScale | null;
    children?: Snippet;
  } = $props();

  const frame = checkoutFrame();
  // A number and its unit stay together: "1 584.50 ₽" never leaves the sign alone.
  const line = $derived(text.replace(/(\d) (?=[\d\p{L}\p{Sc}])/gu, "$1\u00a0"));
</script>

{#if frame.plate}
  <div class="co-lead-piece is-plate">
    <div class="co-plate">
      <CheckoutPlate {title} {label} {corner} {heading} {length} {note} {cells} {scale} />
    </div>
  </div>
{:else}
  <div class="co-lead-piece" style:--co-side={tag || side ? "104px" : null}>
    <div class="co-lead-head">
      <b class="co-lead-title" style:--co-chars={length || leadLetters(title)}>
        {#if heading}{@render heading()}{:else}<span>{title}</span>{/if}
      </b>
      {#if side}{@render side()}{:else if tag}<span class="co-lead-tag"
          >{[tag, [corner, label].filter(Boolean).join(" ")].filter(Boolean).join("\n")}</span
        >{/if}
    </div>
    {#if text}<p class="co-lead-text"><span>{line}</span></p>{/if}
    {@render children?.()}
  </div>
{/if}
