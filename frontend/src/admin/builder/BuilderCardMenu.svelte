<script lang="ts">
  import type { Snippet } from "svelte";
  import { Popover } from "$components/ui/primitives.js";
  import { Ellipsis } from "$components/ui/icons.js";
  import { AdminButton } from "$components/patterns/admin/index.js";

  // «⋮» of a card of a library (themes, checkout templates): the actions besides the
  // card's own buttons. `children` gets `close` to call before an action runs.
  let {
    label,
    title,
    open = $bindable(false),
    children,
  }: {
    /** The trigger's and the menu's accessible name, with the card's name. */
    label: string;
    title: string;
    open?: boolean;
    children: Snippet<[() => void]>;
  } = $props();
  const close = () => (open = false);
</script>

<Popover.Root bind:open>
  <Popover.Trigger>
    {#snippet child({ props })}
      <AdminButton {...props} size="icon" variant="ghost" aria-label={label} {title}
        ><Ellipsis size={16} /></AdminButton
      >
    {/snippet}
  </Popover.Trigger>
  <Popover.Portal>
    <Popover.Content
      class="cb-card-menu"
      align="end"
      sideOffset={6}
      collisionPadding={12}
      aria-label={label}
    >
      {@render children(close)}
    </Popover.Content>
  </Popover.Portal>
</Popover.Root>

<style>
  :global(.cb-card-menu) {
    z-index: 60;
    display: grid;
    gap: 2px;
    min-width: 200px;
    max-width: calc(100vw - 24px);
    padding: 6px;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--panel-2);
    box-shadow: var(--shadow-popover);
  }
  :global(.cb-card-menu .cb-card-menu-item) {
    width: 100%;
    justify-content: flex-start;
    white-space: nowrap;
  }
  :global(.cb-card-menu .cb-card-menu-danger) {
    margin-top: 4px;
  }
  :global(.cb-card-menu .cb-card-menu-note) {
    margin: 0;
    padding: 4px 8px;
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.4;
    white-space: normal;
  }
</style>
