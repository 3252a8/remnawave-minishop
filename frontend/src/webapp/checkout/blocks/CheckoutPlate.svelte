<script lang="ts">
  import type { Snippet } from "svelte";
  import { leadLetters } from "../leadPrint.js";
  import type { PlateCell } from "../plateCells.js";
  import type { PlateScale } from "../plateScale.js";
  import CheckoutMark from "./CheckoutMark.svelte";
  import CheckoutScale from "./CheckoutScale.svelte";

  // What is bought, on a plate: the name with a few words beside it, the numbers in
  // cells under it and the bars at their end.
  let {
    title = "",
    label = "",
    corner = "",
    heading,
    length = 0,
    note = "",
    cells = [],
    scale = null,
    headless = false,
  }: {
    title?: string;
    /** The owner's caption of a tariff and its sign, over the name. */
    label?: string;
    corner?: string;
    heading?: Snippet;
    /** Letters of a title drawn by `heading`. */
    length?: number;
    note?: string;
    cells?: readonly PlateCell[];
    scale?: PlateScale | null;
    /** Only the numbers: the name stands over them once for all tariffs. */
    headless?: boolean;
  } = $props();

  /** A note of more lines than this, or one beside a long name, stands under the name. */
  const NOTE = { line: 19, lines: 3, title: 12 };
  // A number stays with its unit, and a short word with the one after it.
  const words = $derived(note.replace(/(\d|(?<!\S)\p{L}) (?=\S)/gu, "$1\u00a0"));
  const letters = $derived(length || Array.from(title).length);
  const noteLines = $derived(
    note.split("\n").reduce((sum, line) => sum + Math.ceil(line.length / NOTE.line), 0)
  );
  const below = $derived(noteLines > NOTE.lines || letters > NOTE.title);
  const line = $derived(cells.filter((cell) => !cell.wide));
  const rest = $derived(cells.filter((cell) => cell.wide));
</script>

{#snippet cell(item: PlateCell)}
  <span class={["co-plate-cell", { "is-next": item.next }]}>
    <small>{item.label}</small>
    <b>{item.value}</b>
  </span>
{/snippet}

{#if !headless}
  <CheckoutMark {label} {corner} />
  <div
    class={["co-plate-head", { "is-stacked": below }]}
    style:--co-side={note && !below ? "144px" : "0px"}
  >
    <b class="co-lead-title" style:--co-chars={length || leadLetters(title)}>
      {#if heading}{@render heading()}{:else}<span>{title}</span>{/if}
    </b>
    {#if note}<span class="co-plate-note">{words}</span>{/if}
  </div>
{/if}
{#if line.length || scale}
  <div class="co-plate-cells">
    {#each line as item (item.key)}{@render cell(item)}{/each}
    {#if scale}<span class="co-plate-cell is-scale"><CheckoutScale {scale} /></span>{/if}
  </div>
{/if}
{#each rest as item (item.key)}
  <div class="co-plate-cells is-line">{@render cell(item)}</div>
{/each}
