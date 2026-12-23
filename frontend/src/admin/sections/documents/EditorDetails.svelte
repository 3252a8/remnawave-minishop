<script lang="ts">
  import type { Snippet } from "svelte";
  import { ChevronRight } from "$components/ui/icons.js";

  // What is rarely needed waits folded at the end of a form.
  let {
    label,
    open = $bindable(false),
    children,
  }: { label: string; open?: boolean; children: Snippet } = $props();

  /** It opens at the lower edge of the window: what it holds comes into view. */
  function reveal(event: Event) {
    const details = event.currentTarget as HTMLDetailsElement;
    if (details.open) details.scrollIntoView({ block: "nearest" });
  }
</script>

<details class="editor-details" bind:open ontoggle={reveal}>
  <summary><ChevronRight size={16} aria-hidden="true" />{label}</summary>
  <div class="editor-details-body">{@render children()}</div>
</details>

<style>
  .editor-details {
    border-top: 1px solid var(--admin-border);
  }
  summary {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 48px;
    border-radius: 8px;
    color: var(--admin-text);
    font-size: 14px;
    font-weight: 600;
    list-style: none;
    cursor: pointer;
  }
  summary::-webkit-details-marker {
    display: none;
  }
  summary:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -2px;
  }
  summary > :global(svg) {
    color: var(--admin-muted);
    transition: transform 0.16s ease;
  }
  .editor-details[open] summary > :global(svg) {
    transform: rotate(90deg);
  }
  .editor-details-body {
    display: grid;
    gap: 18px;
    padding: 4px 0 8px;
  }
  @media (prefers-reduced-motion: reduce) {
    summary > :global(svg) {
      transition: none;
    }
  }
</style>
