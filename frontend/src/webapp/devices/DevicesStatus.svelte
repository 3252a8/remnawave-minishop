<script lang="ts">
  import type { StatusState } from "$lib/theme/devicesParams";
  import { STATUS_ICONS, type ShownStatus } from "$lib/webapp/devicesStatus";
  import MenuButtonIcon from "../MenuButtonIcon.svelte";

  // The status of the places in the form a theme chose: a line of text, a badge, a strip
  // on a tinted ground, a dot with a word, or nothing seen — then only a screen reader
  // hears it.
  let { status, state }: { status: ShownStatus; state: StatusState } = $props();
</script>

<p
  class={["devices-status", { "sr-only": status.form === "none" }]}
  data-status-form={status.form}
  data-state={state}
  role="status"
  style:--status-color={status.color || undefined}
  style:--status-ground={status.ground || undefined}
>
  {#if status.form === "dot"}<i aria-hidden="true"></i>
  {:else if status.icon}
    <span class="devices-status-icon" aria-hidden="true"
      ><MenuButtonIcon
        icon={status.icon}
        fallback={STATUS_ICONS[state]}
        size={status.form === "strip" ? 20 : 15}
      /></span
    >
  {/if}
  <span class="devices-status-text">{status.text}</span>
</p>

<style>
  .devices-status:not(:global(.sr-only)) {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
    margin: 0;
    /* As the core's line under a form: `.status-line`. */
    color: var(--status-color, var(--success-text));
    font-size: 12px;
    line-height: 1.35;
  }
  .devices-status[data-status-form="text"][data-state="reached"] {
    color: var(--status-color, var(--warning-text));
  }
  .devices-status-text {
    min-width: 0;
    overflow-wrap: break-word;
  }
  .devices-status-icon {
    display: grid;
    flex: none;
    place-items: center;
  }

  .devices-status[data-status-form="badge"] {
    width: fit-content;
    max-width: 100%;
    padding: 4px 10px 4px 8px;
    border: 1px solid color-mix(in srgb, var(--status-ground) 34%, transparent);
    border-radius: min(var(--role-radius-pill, 999px), calc(0.75em + 5px));
    background: color-mix(in srgb, var(--status-ground) 15%, transparent);
    font-weight: 700;
  }
  .devices-status[data-status-form="strip"] {
    gap: 10px;
    padding: 10px 12px;
    border-radius: var(--role-radius-tile, var(--radius));
    background: color-mix(in srgb, var(--status-ground) 15%, transparent);
    font-size: 13px;
  }
  /* The colour is the icon's and the ground's: a sentence is read in the text's own. */
  .devices-status[data-status-form="strip"] .devices-status-text {
    color: var(--text);
  }
  .devices-status[data-status-form="dot"] {
    gap: 8px;
    font-size: 13px;
    font-weight: 600;
  }
  .devices-status[data-status-form="dot"] .devices-status-text {
    color: var(--text);
  }
  .devices-status[data-status-form="dot"] > i {
    flex: none;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--status-ground);
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--status-ground) 22%, transparent);
  }
</style>
