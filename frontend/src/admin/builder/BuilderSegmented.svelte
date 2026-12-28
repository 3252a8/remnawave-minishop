<script lang="ts">
  import type { Option } from "./options";
  import { columnsFor } from "./segmentColumns";

  // A row of mutually exclusive choices (2–5 short words). AdminSelect hides the
  // other options behind a click; here all of them stay visible, like the mockup.
  let {
    label,
    value,
    items,
    disabled = false,
    labelHidden = false,
    onchange,
  }: {
    label: string;
    value: string;
    items: Option[];
    disabled?: boolean;
    /** A setting row already shows the name. */
    labelHidden?: boolean;
    onchange: (value: string) => void;
  } = $props();
  const id = $props.id();

  /**
   * The columns when the row has no room: even rows, never one choice alone on the last
   * (5 → 3 + 2, not 4 + 1). 0 — one row, as it fits.
   */
  let cols = $state(0);
  let row = $state<HTMLElement | null>(null);
  /** The width a choice needs: its words, its padding and its border. */
  function needs(segment: HTMLElement): number {
    const range = document.createRange();
    range.selectNodeContents(segment);
    const css = getComputedStyle(segment);
    const frame =
      parseFloat(css.paddingLeft) +
      parseFloat(css.paddingRight) +
      parseFloat(css.borderLeftWidth) +
      parseFloat(css.borderRightWidth);
    return Math.ceil(range.getBoundingClientRect().width + frame);
  }
  function arrange() {
    if (!row) return;
    const segments = [...row.querySelectorAll<HTMLElement>(".cb-segment")];
    const css = getComputedStyle(row);
    const room = row.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
    // Five and more on a phone: three to a row at most (four go two and two, below).
    const phone = segments.length > 4 && window.matchMedia("(max-width: 540px)").matches;
    const next = columnsFor(segments.map(needs), room, phone ? 3 : segments.length);
    if (next !== cols) cols = next;
  }
  $effect(() => {
    if (!row) return;
    void items.length;
    arrange();
    const observer = new ResizeObserver(() => arrange());
    observer.observe(row);
    return () => observer.disconnect();
  });
</script>

<div class="cb-segmented-field">
  <span class={labelHidden ? "sr-only" : "cb-field-label"} {id}>{label}</span>
  <div
    class={["cb-segmented", { "is-grid": cols > 0, "is-column": cols === 1 }]}
    style:--cb-cols={cols || undefined}
    role="group"
    aria-labelledby={id}
    bind:this={row}
  >
    {#each items as item (item.value)}
      <button
        type="button"
        class="cb-segment"
        aria-pressed={value === item.value}
        {disabled}
        onclick={() => onchange(item.value)}>{item.label}</button
      >
    {/each}
  </div>
</div>

<style>
  .cb-segmented-field {
    display: grid;
    gap: 8px;
    min-width: 0;
  }
  .cb-field-label {
    font-size: 13px;
    font-weight: 600;
    color: var(--admin-text);
  }
  /* A choice is never cut: when the row has no room the segments wrap. */
  .cb-segmented {
    display: flex;
    flex-wrap: wrap;
    gap: 2px;
    padding: 3px;
    min-width: 0;
    border: 1px solid var(--admin-border);
    border-radius: 11px;
    background: var(--admin-bg);
  }
  /* No room for one row: even columns (`columnsFor`). */
  .cb-segmented.is-grid {
    display: grid;
    grid-template-columns: repeat(var(--cb-cols), minmax(0, 1fr));
  }
  /* One to a row and still too long: only here the words wrap. Anywhere else a wrapped
     choice would be measured narrower than it needs. */
  .cb-segmented.is-column .cb-segment {
    min-width: 0;
    padding-block: 4px;
    white-space: normal;
    overflow-wrap: anywhere;
  }
  .cb-segment {
    flex: 1 0 auto;
    min-width: max-content;
    min-height: 32px;
    padding: 0 8px;
    border: 1px solid transparent;
    border-radius: 8px;
    background: transparent;
    color: var(--admin-muted);
    font: inherit;
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
    cursor: pointer;
    transition:
      background-color 160ms ease,
      color 160ms ease,
      border-color 160ms ease;
  }
  .cb-segment:hover:not(:disabled) {
    color: var(--admin-text);
  }
  .cb-segment[aria-pressed="true"] {
    border-color: var(--admin-border-strong);
    background: var(--admin-surface-2);
    color: var(--admin-text);
  }
  .cb-segment:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 1px;
  }
  .cb-segment:disabled {
    cursor: default;
  }
  .cb-segment:disabled:not([aria-pressed="true"]) {
    opacity: 0.55;
  }
  @media (max-width: 360px) {
    .cb-segment {
      font-size: 12.5px;
    }
  }
  @media (max-width: 540px) {
    .cb-segment {
      min-height: 44px;
      padding: 4px;
    }
    /* Four or more choices go two per row; fewer stay in one row. */
    .cb-segmented:has(> .cb-segment:nth-child(4)) {
      flex-wrap: wrap;
    }
    .cb-segmented:has(> .cb-segment:nth-child(4)) .cb-segment {
      flex-basis: calc(50% - 2px);
    }
  }
</style>
