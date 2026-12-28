<script lang="ts" module>
  /** A row of a list of blocks. */
  export type BuilderOrderItem = {
    key: string;
    name: string;
    /** The line under the name: where it stands, or why it is not seen. */
    note?: string;
    hidden?: boolean;
    /** It can be hidden; otherwise a pin says it always stays. */
    hideable?: boolean;
    /** Not seen in the current choice (another setting draws it): pale. */
    dim?: boolean;
    /** The row opens to show its settings (`panel`). */
    expandable?: boolean;
  };
  export type BuilderOrderLabels = {
    drag: (name: string) => string;
    up: (name: string) => string;
    down: (name: string) => string;
    hide: (name: string) => string;
    show: (name: string) => string;
    /** Said by the pin of a block that cannot be hidden. */
    pinned: string;
    /** Said by the arrow that opens a row's settings. */
    expand?: (name: string) => string;
    /** Read aloud when a block has moved: «Traffic: place 3 of 7». */
    moved: (name: string, place: number, total: number) => string;
  };
</script>

<script lang="ts">
  import { tick, type Snippet } from "svelte";
  import { Sortable } from "$components/ui/index.js";
  import { ChevronDown, ChevronRight, ChevronUp, Eye, EyeOff, Pin } from "$components/ui/icons.js";

  // The order of a screen's blocks in an editor: dragged by the handle, moved by the
  // arrows or the keyboard, hidden by the eye.
  let {
    items,
    label,
    labels,
    disabled = false,
    expanded = null,
    pinnedRow = null,
    panel,
    onmove,
    ontoggle,
    onexpand = () => {},
  }: {
    items: readonly BuilderOrderItem[];
    label: string;
    labels: BuilderOrderLabels;
    disabled?: boolean;
    /** The key of the open row, as the template editor's order opens a block. */
    expanded?: string | null;
    /** A row that always stays where it is, after the list (the menu at the bottom). */
    pinnedRow?: { key: string; name: string; note: string } | null;
    /** What an open row shows under it. */
    panel?: Snippet<[BuilderOrderItem]>;
    onmove: (from: number, to: number) => void;
    ontoggle: (key: string, hidden?: boolean) => void;
    onexpand?: (key: string) => void;
  } = $props();

  let root = $state<HTMLElement | null>(null);
  let spoken = $state("");
  /** The row goes to another place of the page, and what was pressed loses the focus with it. */
  async function move(from: number, to: number, control: "handle" | "up" | "down") {
    const { key } = items[from];
    onmove(from, to);
    await tick();
    const place = items.findIndex((item) => item.key === key);
    const row = [...(root?.querySelectorAll<HTMLElement>("[data-block]") ?? [])].find(
      (node) => node.dataset.block === key
    );
    if (place < 0 || !row) return;
    spoken = labels.moved(items[place].name, place + 1, items.length);
    const arrow = (name: string) => row.querySelector<HTMLElement>(`[data-move="${name}"]`);
    const pressed =
      control === "handle"
        ? row.closest(".ui-sortable-item")?.querySelector<HTMLElement>(".ui-sortable-handle")
        : arrow(control);
    // At the edge the pressed arrow is off: the other one takes over.
    const target = pressed?.matches(":disabled")
      ? arrow(control === "up" ? "down" : "up")
      : pressed;
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({ block: "nearest" });
  }
</script>

<div class="cb-blocks" role="group" aria-label={label} bind:this={root}>
  <p class="sr-only" aria-live="polite">{spoken}</p>
  <Sortable
    items={[...items]}
    getKey={(item: BuilderOrderItem) => item.key}
    handleLabel={(item: BuilderOrderItem) => labels.drag(item.name)}
    onReorder={(from: number, to: number) => void move(from, to, "handle")}
    {disabled}
    class="cb-blocks-item"
    containerClass="cb-blocks-items"
  >
    {#snippet children(item: BuilderOrderItem, index: number)}
      <div class="cb-blocks-entry">
        <div
          class={["cb-blocks-row", { "is-hidden": item.hidden, "is-dim": item.dim }]}
          data-block={item.key}
        >
          <span class="cb-blocks-name">
            <strong>{item.name}</strong>
            {#if item.note}<small>{item.note}</small>{/if}
          </span>
          <span class="cb-blocks-actions">
            <button
              type="button"
              class="cb-blocks-icon is-quiet"
              data-move="up"
              disabled={disabled || index === 0}
              aria-label={labels.up(item.name)}
              title={labels.up(item.name)}
              onclick={() => void move(index, index - 1, "up")}><ChevronUp size={17} /></button
            >
            <button
              type="button"
              class="cb-blocks-icon is-quiet"
              data-move="down"
              disabled={disabled || index === items.length - 1}
              aria-label={labels.down(item.name)}
              title={labels.down(item.name)}
              onclick={() => void move(index, index + 1, "down")}><ChevronDown size={17} /></button
            >
            {#if item.hideable}
              <button
                type="button"
                class="cb-blocks-icon"
                data-toggle={item.key}
                aria-pressed={item.hidden}
                {disabled}
                aria-label={item.hidden ? labels.show(item.name) : labels.hide(item.name)}
                title={item.hidden ? labels.show(item.name) : labels.hide(item.name)}
                onclick={() => ontoggle(item.key, item.hidden)}
                >{#if item.hidden}<EyeOff size={17} />{:else}<Eye size={17} />{/if}</button
              >
            {:else}
              <span
                class="cb-blocks-icon is-mark"
                role="img"
                aria-label={labels.pinned}
                title={labels.pinned}><Pin size={15} /></span
              >
            {/if}
            {#if item.expandable}
              <button
                type="button"
                class="cb-blocks-icon"
                data-expand={item.key}
                aria-expanded={expanded === item.key}
                aria-label={labels.expand?.(item.name) ?? item.name}
                title={labels.expand?.(item.name) ?? item.name}
                onclick={() => onexpand(item.key)}
                >{#if expanded === item.key}<ChevronDown size={17} />{:else}<ChevronRight
                    size={17}
                  />{/if}</button
              >
            {/if}
          </span>
        </div>
        {#if item.expandable && expanded === item.key && panel}
          <div class="cb-blocks-panel" data-panel={item.key}>{@render panel(item)}</div>
        {/if}
      </div>
    {/snippet}
  </Sortable>
  {#if pinnedRow}
    <div class="cb-blocks-row is-pinned" data-block={pinnedRow.key}>
      <span class="cb-blocks-name">
        <strong>{pinnedRow.name}</strong>
        <small>{pinnedRow.note}</small>
      </span>
      <span class="cb-blocks-actions">
        <span
          class="cb-blocks-icon is-mark"
          role="img"
          aria-label={labels.pinned}
          title={labels.pinned}><Pin size={15} /></span
        >
      </span>
    </div>
  {/if}
</div>

<style>
  .cb-blocks :global(.cb-blocks-items) {
    gap: 6px;
  }
  .cb-blocks :global(.cb-blocks-item) {
    display: flex;
    align-items: flex-start;
    border-radius: 11px;
  }
  .cb-blocks :global(.cb-blocks-item > .ui-sortable-handle) {
    flex: none;
    width: 28px;
    height: 48px;
    margin-right: -28px;
    z-index: 1;
  }
  .cb-blocks-entry {
    flex: 1;
    display: grid;
    gap: 4px;
    min-width: 0;
  }
  .cb-blocks-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 12px;
    min-height: 48px;
    padding: 2px 4px 2px 34px;
    border: 1px solid var(--admin-border);
    border-radius: 11px;
    background: var(--admin-bg);
  }
  .cb-blocks-row.is-hidden .cb-blocks-name,
  .cb-blocks-row.is-dim .cb-blocks-name {
    opacity: 0.55;
  }
  .cb-blocks-row.is-pinned {
    margin-top: 6px;
    padding-left: 14px;
    background: var(--admin-surface-2, var(--admin-bg));
  }
  .cb-blocks-panel {
    display: grid;
    gap: 10px;
    padding: 10px 4px 6px 12px;
  }
  .cb-blocks-name {
    display: grid;
    gap: 2px;
    min-width: 0;
  }
  /* Beside four buttons a long name takes two lines rather than «…». */
  .cb-blocks-name strong {
    overflow-wrap: anywhere;
    font-size: 14px;
    font-weight: 600;
  }
  .cb-blocks-name small {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .cb-blocks-actions {
    display: inline-flex;
    align-items: center;
    gap: 2px;
  }
  .cb-blocks-icon {
    display: inline-grid;
    place-items: center;
    width: 36px;
    height: 36px;
    padding: 0;
    border: 0;
    border-radius: 9px;
    background: transparent;
    color: var(--admin-text);
    cursor: pointer;
  }
  .cb-blocks-icon.is-quiet,
  .cb-blocks-icon.is-mark {
    color: var(--admin-muted);
  }
  .cb-blocks-icon.is-mark {
    cursor: default;
  }
  .cb-blocks-icon:hover:not(:disabled, .is-mark) {
    background: var(--admin-surface-2);
  }
  .cb-blocks-icon:focus-visible {
    outline: 2px solid var(--admin-accent, var(--accent));
    outline-offset: 1px;
  }
  .cb-blocks-icon:disabled {
    opacity: 0.35;
    cursor: default;
  }
</style>
