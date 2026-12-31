<script lang="ts">
  import { CircleQuestionMark } from "$components/ui/icons.js";
  import { Popover } from "$components/ui/primitives.js";

  type Props = {
    /** Accessible name of the button: what the explanation is about. */
    label: string;
    text: string;
  };

  let { label, text }: Props = $props();
</script>

<!-- A "?" next to a heading. A popover, because tooltips never open on touch. -->
<Popover.Root>
  <Popover.Trigger type="button" class="admin-help-button" aria-label={label}>
    <CircleQuestionMark size={14} />
  </Popover.Trigger>
  <Popover.Portal>
    <Popover.Content
      class="admin-help-content"
      side="top"
      align="start"
      sideOffset={6}
      collisionPadding={12}
    >
      {text}
    </Popover.Content>
  </Popover.Portal>
</Popover.Root>

<style>
  :global(.admin-help-button) {
    display: inline-grid;
    flex: 0 0 auto;
    place-items: center;
    width: 22px;
    height: 22px;
    padding: 0;
    border: 0;
    border-radius: 999px;
    background: transparent;
    color: var(--admin-muted);
    cursor: help;
  }
  :global(.admin-help-button:hover),
  :global(.admin-help-button[data-state="open"]) {
    color: var(--admin-text);
  }
  :global(.admin-help-button:focus-visible) {
    outline: none;
    box-shadow: 0 0 0 2px var(--admin-ring);
  }
  :global(.admin-help-content) {
    z-index: 260;
    box-sizing: border-box;
    width: min(300px, calc(100vw - 32px));
    padding: 10px 12px;
    border: 1px solid var(--admin-border);
    border-radius: 9px;
    background: var(--admin-surface);
    box-shadow: var(--shadow-popover);
    color: var(--admin-text);
    font-size: 13px;
    line-height: 1.45;
  }
</style>
