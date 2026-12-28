<script lang="ts">
  import { CircleQuestionMark } from "$components/ui/icons.js";
  import { Popover } from "$components/ui/primitives.js";
  import { floatingLook, type FloatingLook } from "$lib/webapp/floatingLook.js";

  // A "?" button that opens the explanation on tap as well as on click:
  // tooltips never open on touch screens, so cabinet help uses this popover.
  type Props = {
    /** Accessible name of the button: what the explanation is about. */
    label: string;
    text: string;
    title?: string;
    /** Extra class on the button, e.g. a hook for tests. */
    class?: string;
    /** Extra class on the portaled popover. */
    contentClass?: string;
    iconSize?: number;
  };

  let {
    label,
    text,
    title = "",
    class: className = "",
    contentClass = "",
    iconSize = 16,
  }: Props = $props();

  let button = $state<HTMLElement | null>(null);
  let look = $state.raw<FloatingLook>({});
</script>

<Popover.Root
  onOpenChange={(open) => {
    if (open) look = floatingLook(button);
  }}
>
  <Popover.Trigger
    bind:ref={button}
    class={`help-popover-trigger ${className}`.trim()}
    aria-label={label}
  >
    <CircleQuestionMark size={iconSize} />
  </Popover.Trigger>
  <Popover.Portal>
    <Popover.Content
      {...look}
      class={`help-popover ${contentClass}`.trim()}
      side="top"
      sideOffset={8}
      collisionPadding={12}
    >
      {#if title}<strong>{title}</strong>{/if}
      <p>{text}</p>
    </Popover.Content>
  </Popover.Portal>
</Popover.Root>

<style>
  :global(.help-popover-trigger) {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: var(--role-space-1, 4px);
    border: 0;
    border-radius: var(--radius-inner);
    color: var(--muted);
    background: transparent;
    cursor: pointer;
  }
  :global(.help-popover-trigger:hover) {
    color: var(--accent);
  }
  :global(.help-popover) {
    z-index: 1200;
    width: min(340px, calc(100vw - 24px));
    padding: 14px;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    color: var(--text);
    background: var(--role-surface-raised, var(--panel));
    box-shadow: var(--shadow-soft);
    font-size: 13px;
    line-height: 1.5;
  }
  :global(.help-popover p) {
    margin: 0;
    color: var(--muted);
  }
  :global(.help-popover strong + p) {
    margin-top: 7px;
  }
</style>
