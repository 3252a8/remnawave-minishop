<script lang="ts">
  import type { Option } from "./checkoutLabels";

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
</script>

<div class="cb-segmented-field">
  <span class={labelHidden ? "sr-only" : "cb-field-label"} {id}>{label}</span>
  <div class="cb-segmented" role="group" aria-labelledby={id}>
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
  .cb-segmented {
    display: flex;
    gap: 2px;
    padding: 3px;
    min-width: 0;
    border: 1px solid var(--admin-border);
    border-radius: 11px;
    background: var(--admin-bg);
  }
  .cb-segment {
    flex: 1 1 auto;
    min-width: 0;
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
    overflow: hidden;
    text-overflow: ellipsis;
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
      white-space: normal;
      overflow-wrap: anywhere;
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
