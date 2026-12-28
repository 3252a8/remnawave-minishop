<script lang="ts" module>
  export type CheckoutStripCell = {
    key: string;
    /** Small print over the value. */
    label?: string;
    /** Plain text of the value; a `value` snippet may draw it instead. */
    text?: string;
    hint?: string;
    /** A short mark in the corner, e.g. "−21%". */
    mark?: string;
    disabled?: boolean;
  };
</script>

<script lang="ts">
  import type { Snippet } from "svelte";
  import { radioGroupKeys } from "./radioGroupKeys.js";
  import { stripSpans } from "./stripSpans.js";
  import { guessedEms, measuredEms } from "./textWidth.js";

  // A choice as a strip of cells between thin lines: periods, packages, ways to
  // pay. More than four take another row, and a narrow window holds two in one.
  // Without `onSelect` it only shows its cells (the subscription on the home screen).
  let {
    cells,
    selectedKey = null,
    label,
    caption = "",
    disabled = false,
    value,
    onSelect,
  }: {
    cells: readonly CheckoutStripCell[];
    /** None is chosen when no cell has this key. */
    selectedKey?: string | null;
    label: string;
    /** Glass tiles: what is chosen here, over them instead of in every one. */
    caption?: string;
    disabled?: boolean;
    value?: Snippet<[CheckoutStripCell, number]>;
    onSelect?: (key: string) => void;
  } = $props();

  const spans = $derived(stripSpans(cells.length));
  /** One print for the whole strip, the one its longest value fits in. */
  const texts = $derived(cells.map((cell) => cell.text || ""));
  let strip = $state<HTMLElement>();
  let measured = $state<{ texts: string; ems: number } | null>(null);
  const longest = $derived(
    Math.max(
      1,
      measured?.texts === texts.join() ? measured.ems : Math.max(0, ...texts.map(guessedEms))
    )
  );
  $effect(() => {
    const shown = texts;
    const value = strip?.querySelector(".co-strip-value");
    if (!value) return;
    let gone = false;
    const measure = () => {
      if (!gone) measured = { texts: shown.join(), ems: measuredEms(shown, value) };
    };
    measure();
    // The font of the template may still be on its way.
    if (document.fonts.status === "loading") void document.fonts.ready.then(measure);
    return () => {
      gone = true;
    };
  });
  const narrow = $derived(stripSpans(cells.length, 2));
  const middle = $derived(stripSpans(cells.length, 3));
  /** A name in one word cannot take another line: four such in a row need more room. */
  const longWord = $derived(cells.some((cell) => /[^\s-]{11}/u.test(cell.text || "")));
  /** "3 months" leaves no room beside it for a mark: in a narrow cell it goes under the value. */
  const markUnder = $derived(cells.some(({ mark, label: name = "" }) => mark && name.length > 6));
</script>

{#if caption}<span class="checkout-block-caption co-strip-caption">{caption}</span>{/if}
{#snippet inside(cell: CheckoutStripCell, index: number)}
  {#if cell.label}<span class="co-strip-label">{cell.label}</span>{/if}
  {#if cell.mark}<span class="co-strip-mark">{cell.mark}</span>{/if}
  <b class="co-strip-value">
    {#if value}{@render value(cell, index)}{:else}{cell.text}{/if}
  </b>
  {#if cell.hint}<span class="co-strip-hint">{cell.hint}</span>{/if}
{/snippet}

{#if onSelect}
  <div
    class={["co-strip", { "has-long-word": longWord, "has-mark-under": markUnder }]}
    style:--co-ems={longest.toFixed(2)}
    bind:this={strip}
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
  >
    {#each cells as cell, index (cell.key)}
      <button
        type="button"
        class={["co-strip-cell", { "is-active": cell.key === selectedKey }]}
        role="radio"
        aria-checked={cell.key === selectedKey}
        disabled={disabled || cell.disabled}
        style:--co-span-wide={spans[index]}
        style:--co-span-middle={middle[index]}
        style:--co-span-narrow={narrow[index]}
        onclick={() => onSelect(cell.key)}
      >
        {@render inside(cell, index)}
      </button>
    {/each}
  </div>
{:else}
  <div
    class={["co-strip is-shown", { "has-long-word": longWord, "has-mark-under": markUnder }]}
    style:--co-ems={longest.toFixed(2)}
    bind:this={strip}
    role="list"
    aria-label={label}
  >
    {#each cells as cell, index (cell.key)}
      <div
        class="co-strip-cell"
        role="listitem"
        style:--co-span-wide={spans[index]}
        style:--co-span-middle={middle[index]}
        style:--co-span-narrow={narrow[index]}
      >
        {@render inside(cell, index)}
      </div>
    {/each}
  </div>
{/if}
