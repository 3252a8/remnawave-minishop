<script lang="ts">
  import type { Snippet } from "svelte";
  import type { Option } from "./options";

  // Choice cards with a small drawing of the result: how a checkout window opens
  // on a phone or a computer, how a block looks, or whose design a screen takes
  // (the caller draws the last two).
  let {
    label,
    labelHidden = false,
    kind,
    value,
    items,
    disabled = false,
    drawing,
    onchange,
  }: {
    label: string;
    /** The heading above already says it: only screen readers get the name. */
    labelHidden?: boolean;
    /** What is chosen: the cards of a few kinds are laid out their own way. */
    kind: string;
    /** Nothing is pressed while it matches no item. */
    value: string;
    items: Option[];
    disabled?: boolean;
    /** Gets the item and whether it is the pressed one. */
    drawing?: Snippet<[Option, boolean]>;
    onchange: (value: string) => void;
  } = $props();
  const id = $props.id();
</script>

<div class="cb-options-field">
  <span class={labelHidden ? "sr-only" : "cb-field-label"} {id}>{label}</span>
  <div
    class="cb-options"
    data-kind={kind}
    data-count={kind === "source" || kind === "icon" ? undefined : items.length}
    role="group"
    aria-labelledby={id}
  >
    {#each items as item (item.value)}
      {const pressed = $derived(value === item.value)}
      <button
        type="button"
        class="cb-option"
        data-value={item.value}
        aria-pressed={pressed}
        {disabled}
        onclick={() => onchange(item.value)}
      >
        <span class="cb-drawing" aria-hidden="true">
          {#if drawing}
            {@render drawing(item, pressed)}
          {/if}
        </span>
        <span class="cb-option-copy">
          <strong>{item.label}</strong>
          {#if item.hint}<small>{item.hint}</small>{/if}
        </span>
      </button>
    {/each}
  </div>
</div>

<style>
  .cb-options-field {
    position: relative;
    display: grid;
    gap: 8px;
    min-width: 0;
    container-type: inline-size;
  }
  .cb-field-label {
    font-size: 13px;
    font-weight: 600;
    color: var(--admin-text);
  }
  .cb-options {
    display: grid;
    grid-auto-columns: minmax(0, 1fr);
    grid-auto-rows: 1fr;
    grid-auto-flow: column;
    gap: 10px;
  }
  .cb-option {
    display: flex;
    flex-direction: column;
    min-width: 0;
    padding: 0;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 13px;
    background: var(--admin-surface);
    color: var(--admin-text);
    font: inherit;
    text-align: center;
    cursor: pointer;
    transition:
      border-color 160ms ease,
      box-shadow 160ms ease;
  }
  .cb-option:hover:not(:disabled):not([aria-pressed="true"]) {
    border-color: var(--admin-border-strong);
  }
  /* The second pixel is a shadow: a pressed card keeps its size. */
  .cb-option[aria-pressed="true"] {
    border-color: var(--accent);
    box-shadow: 0 0 0 1px var(--accent);
  }
  .cb-option:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 3px;
  }
  .cb-option:disabled {
    cursor: default;
  }
  .cb-option:disabled:not([aria-pressed="true"]) {
    opacity: 0.6;
  }
  .cb-drawing {
    display: flex;
    flex: none;
    align-items: center;
    justify-content: center;
    padding: 9px 10px;
    background: var(--admin-bg);
  }
  .cb-option-copy {
    display: grid;
    flex: 1;
    align-content: center;
    gap: 2px;
    min-height: 38px;
    padding: 8px;
  }
  .cb-option strong {
    font-size: 12.5px;
    font-weight: 600;
    line-height: 1.3;
  }
  .cb-option small {
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.35;
  }
  /* Six cards are too narrow for their names in one row. */
  .cb-options[data-count="6"] {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    grid-auto-flow: row;
  }
  /* Seven do not fit one row with their names: four, then three of the same width in
     the middle under them (eight columns, two for a card). */
  .cb-options[data-count="7"] {
    grid-template-columns: repeat(8, minmax(0, 1fr));
    grid-auto-flow: row;
  }
  .cb-options[data-count="7"] > .cb-option {
    grid-column: span 2;
  }
  .cb-options[data-count="7"] > .cb-option:nth-child(5) {
    grid-column: 2 / span 2;
  }
  /* Eight: two rows of four (the formats of the menu). */
  .cb-options[data-count="8"] {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    grid-auto-flow: row;
  }
  /* Nine: three rows of three; ten: two rows of five (the fonts of a role). */
  .cb-options[data-count="9"] {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    grid-auto-flow: row;
  }
  .cb-options[data-count="10"] {
    grid-template-columns: repeat(5, minmax(0, 1fr));
    grid-auto-flow: row;
  }
  /* Two in a row, and the odd last card takes the whole row: no empty places. */
  @container (max-width: 559px) {
    .cb-options[data-count]:not([data-count="3"]) {
      grid-template-columns: repeat(2, minmax(0, 1fr));
      grid-auto-flow: row;
    }
    .cb-options[data-count="7"] > .cb-option:nth-child(n) {
      grid-column: auto;
    }
    .cb-options[data-count]:not([data-count="3"]) > .cb-option:last-child:nth-child(odd) {
      grid-column: 1 / -1;
    }
  }
  @container (max-width: 419px) {
    .cb-options[data-count="3"] {
      grid-template-columns: repeat(2, minmax(0, 1fr));
      grid-auto-flow: row;
    }
    .cb-options[data-count="3"] > .cb-option:last-child {
      grid-column: 1 / -1;
    }
  }

  /* Whose design a screen takes: a miniature of the whole window and a sentence. */
  /* Small pictures stand side by side at one width, however few there are. */
  .cb-options[data-kind="icon"] {
    grid-template-columns: repeat(auto-fill, minmax(104px, 1fr));
    grid-auto-flow: row;
  }
  .cb-options[data-kind="source"] {
    grid-template-columns: repeat(auto-fit, minmax(min(170px, 100%), 1fr));
    grid-auto-flow: row;
  }
  .cb-options[data-kind="source"] .cb-option {
    text-align: left;
  }
  .cb-options[data-kind="source"] .cb-option-copy {
    align-content: start;
    padding: 10px 12px 12px;
  }
  .cb-options[data-kind="source"] .cb-drawing {
    align-items: flex-start;
    height: 112px;
    padding: 10px 0 0;
    overflow: hidden;
  }
  .cb-options[data-kind="source"] .cb-drawing > :global(.cb-thumb) {
    flex: none;
    transform: scale(0.61);
    transform-origin: top center;
  }
  @container (max-width: 419px) {
    .cb-options[data-kind="source"] {
      grid-template-columns: minmax(0, 1fr);
    }
    .cb-options[data-kind="source"] .cb-option {
      flex-direction: row;
    }
    .cb-options[data-kind="source"] .cb-drawing {
      width: 92px;
      height: 92px;
    }
    .cb-options[data-kind="source"] .cb-drawing > :global(.cb-thumb) {
      transform: scale(0.5);
    }
    .cb-options[data-kind="source"] .cb-option-copy {
      align-content: center;
    }
  }
</style>
