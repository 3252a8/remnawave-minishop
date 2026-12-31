<script lang="ts" module>
  import type { BuilderRailIcon } from "./railIcon";

  /** One step of an editor: its icon, name and a line about its state. */
  export type BuilderRailItem = {
    id: string;
    name: string;
    line?: string;
    icon: BuilderRailIcon;
    /** The step differs from where it comes from: its line takes the accent. */
    changed?: boolean;
    /** What the line says needs the owner's attention. */
    tone?: "error" | "warning";
  };
  /** Steps under a heading; the first group usually has none. */
  export type BuilderRailGroup = { heading?: string; items: BuilderRailItem[] };
</script>

<script lang="ts">
  import { ChevronRight } from "$components/ui/icons.js";

  // The steps of an editor, one group after another. On a narrow editor the list is a
  // line to scroll; beside a computer in the preview only the icons stay.
  let {
    label,
    groups,
    current,
    errorId = null,
    compact = false,
    stacked = false,
    onselect,
  }: {
    /** The name of the list for screen readers. */
    label: string;
    groups: BuilderRailGroup[];
    current: string;
    errorId?: string | null;
    /** Only the icons, to leave room for a wide preview; a name shows under the pointer. */
    compact?: boolean;
    /** Stays a list on narrow screens too: the page opens a step in its place. */
    stacked?: boolean;
    onselect: (id: string) => void;
  } = $props();

  const headingId = $props.id();
  function keepVisible(node: HTMLElement) {
    // The chosen step stays in sight while the list is a scrolling line.
    $effect(() => {
      const chosen = node.querySelector<HTMLElement>(`[data-step="${current}"]`);
      if (!chosen || node.scrollWidth <= node.clientWidth) return;
      node.scrollTo({ left: chosen.offsetLeft - (node.clientWidth - chosen.offsetWidth) / 2 });
    });
  }
  // The edge behind which there are more steps fades out.
  let before = $state(false);
  let after = $state(false);
  function watchEdges(node: HTMLElement) {
    const look = () => {
      before = node.scrollLeft > 2;
      after = node.scrollLeft + node.clientWidth < node.scrollWidth - 2;
    };
    node.addEventListener("scroll", look, { passive: true });
    const size = new ResizeObserver(look);
    size.observe(node);
    return () => {
      node.removeEventListener("scroll", look);
      size.disconnect();
    };
  }
</script>

{#snippet entry(item: BuilderRailItem)}
  <button
    type="button"
    class={["cb-rail-item", { "has-error": errorId === item.id }]}
    data-step={item.id}
    title={compact ? [item.name, item.line].filter(Boolean).join(" · ") : undefined}
    aria-current={current === item.id ? "page" : undefined}
    onclick={() => onselect(item.id)}
  >
    <item.icon size={18} aria-hidden="true" />
    <span>{item.name}</span>
    {#if item.line}<small
        data-step-state
        class={{
          "is-changed": item.changed,
          "is-error": item.tone === "error",
          "is-warning": item.tone === "warning",
        }}>{item.line}</small
      >{/if}
    {#if stacked}<ChevronRight class="cb-rail-go" size={16} aria-hidden="true" />{/if}
  </button>
{/snippet}

<nav
  class={[
    "cb-rail",
    { "is-compact": compact, "is-stacked": stacked, "has-before": before, "has-after": after },
  ]}
  aria-label={label}
  {@attach keepVisible}
  {@attach watchEdges}
>
  {#each groups as group, index (index)}
    {#if group.heading}<p id={`${headingId}-${index}`}>{group.heading}</p>{/if}
    {#each group.items as item (item.id)}
      {@render entry(item)}
    {/each}
  {/each}
</nav>

<style>
  .cb-rail {
    display: grid;
    align-content: start;
    gap: 2px;
    min-width: 0;
    padding: 20px 12px;
    border-right: 1px solid var(--admin-border);
    overflow-y: auto;
  }
  .cb-rail p {
    margin: 16px 12px 6px;
    color: var(--admin-muted);
    font-size: 12px;
  }
  .cb-rail-item {
    display: grid;
    grid-template-columns: 20px minmax(0, 1fr);
    align-items: center;
    gap: 0 12px;
    min-height: 44px;
    padding: 8px 12px;
    border: 1px solid transparent;
    border-radius: 11px;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    font-size: 14px;
    font-weight: 600;
    text-align: left;
    cursor: pointer;
    transition: background-color 140ms ease;
  }
  .cb-rail-item :global(svg) {
    color: var(--admin-muted);
  }
  .cb-rail-item:hover {
    background: color-mix(in srgb, var(--admin-surface-2) 60%, transparent);
  }
  .cb-rail-item[aria-current] {
    background: var(--admin-surface-2);
  }
  .cb-rail-item[aria-current] :global(svg) {
    color: var(--accent);
  }
  .cb-rail-item.has-error {
    border-color: var(--danger);
  }
  .cb-rail-item:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -2px;
  }
  .cb-rail-item small {
    grid-column: 2;
    color: var(--admin-muted);
    font-size: 12px;
    font-weight: 400;
  }
  .cb-rail-item small.is-changed {
    color: color-mix(in srgb, var(--accent) 70%, var(--admin-text));
  }
  .cb-rail-item small.is-error {
    color: var(--danger-text, var(--danger));
  }
  .cb-rail-item small.is-warning {
    color: var(--warning-text);
  }
  .cb-rail-item > :global(.cb-rail-go) {
    display: none;
  }
  @media (min-width: 1180px) {
    /* The words go out where they stand, and the icons do not move. A step clips its
       words, so a row sized by the grid in a rail taller than the window would shrink
       to the step's least height and cut the line under a name of two lines. */
    .cb-rail {
      grid-template-columns: minmax(0, 1fr);
      grid-auto-rows: max-content;
      overflow-x: hidden;
    }
    .cb-rail :is(p, span, small) {
      min-width: 0;
      transition: opacity 160ms ease;
      overflow-wrap: break-word;
    }
    /* A long name takes a second line; in the narrow rail it ends with an ellipsis. */
    .cb-rail.is-compact :is(p, span, small) {
      overflow: hidden;
      opacity: 0;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .cb-rail-item {
      position: relative;
      overflow: hidden;
    }
    /* What the hidden words say in colour: this step differs. */
    .cb-rail.is-compact .cb-rail-item:has(:is(.is-changed, .is-error, .is-warning))::after {
      position: absolute;
      top: 8px;
      right: 8px;
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--accent);
      content: "";
    }
  }
  @media (min-width: 1180px) {
    .cb-rail.is-compact .cb-rail-item:has(.is-error)::after {
      background: var(--danger);
    }
    .cb-rail.is-compact .cb-rail-item:has(.is-warning)::after {
      background: var(--warning);
    }
  }
  @media (max-width: 1179px) {
    .cb-rail:not(.is-stacked) {
      position: relative;
      display: flex;
      gap: 6px;
      padding: 10px 16px;
      border-right: 0;
      border-bottom: 1px solid var(--admin-border);
      overflow: auto hidden;
      scrollbar-width: none;
      mask-image: linear-gradient(
        90deg,
        transparent,
        #000 var(--cb-fade-before, 0px),
        #000 calc(100% - var(--cb-fade-after, 0px)),
        transparent
      );
    }
    .cb-rail.has-before {
      --cb-fade-before: 40px;
    }
    .cb-rail.has-after {
      --cb-fade-after: 56px;
    }
    .cb-rail:not(.is-stacked) p {
      display: none;
    }
    .cb-rail:not(.is-stacked) .cb-rail-item {
      flex: none;
      min-height: 52px;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .cb-rail-item,
    .cb-rail :is(p, span, small) {
      transition: none;
    }
  }
</style>
