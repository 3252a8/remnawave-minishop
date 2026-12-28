<script lang="ts">
  import { Switch } from "$components/ui/index.js";

  let {
    checked,
    disabled = false,
    busy = false,
    ariaLabel,
    onCheckedChange,
  }: {
    checked: boolean;
    disabled?: boolean;
    /** A change is being saved: said to a screen reader, the switch keeps the focus. */
    busy?: boolean;
    ariaLabel: string;
    onCheckedChange: (checked: boolean) => void;
  } = $props();
</script>

<!-- The value is the owner's alone: a press the owner does not take leaves the switch as it is. -->
<Switch.Root
  bind:checked={() => checked, onCheckedChange}
  {disabled}
  aria-label={ariaLabel}
  aria-busy={busy || undefined}
  class="notification-preferences__switch"
>
  <Switch.Thumb class="notification-preferences__thumb" />
</Switch.Root>

<style>
  :global(.notification-preferences__switch) {
    position: relative;
    width: 42px;
    height: 24px;
    padding: 2px;
    border: 0;
    border-radius: 999px;
    background: var(--panel-3);
    cursor: pointer;
  }

  :global(.notification-preferences__switch[data-state="checked"]) {
    background: var(--accent);
    filter: brightness(1.24);
  }

  :global(.notification-preferences__switch:disabled) {
    cursor: wait;
    opacity: 0.58;
  }

  :global(.notification-preferences__thumb) {
    display: block;
    width: 20px;
    height: 20px;
    border-radius: 999px;
    /* White knob in both themes; a text-coloured knob turned near-black in light. */
    background: #fff;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
    transform: translateX(0);
    transition: transform 160ms ease;
  }

  :global(.notification-preferences__thumb[data-state="checked"]) {
    transform: translateX(18px);
  }

  /* On an accent close to white the white knob was not seen: there it is dark. */
  @supports (color: oklch(from red l c h)) {
    :global(.notification-preferences__thumb:where([data-state="checked"])) {
      background: oklch(from var(--accent) clamp(0.25, (0.9 - l) * 1000, 1) 0 0);
    }
  }

  :global(.notification-preferences__switch:focus-visible) {
    outline: 2px solid var(--accent);
    outline-offset: 3px;
  }

  @media (prefers-reduced-motion: reduce) {
    :global(.notification-preferences__switch),
    :global(.notification-preferences__thumb) {
      transition: none;
    }
  }
</style>
