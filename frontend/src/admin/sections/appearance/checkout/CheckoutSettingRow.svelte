<script lang="ts">
  import type { Snippet } from "svelte";
  import { Switch } from "$components/ui/primitives.js";

  // The one grid of the template editor: the name of a setting and a short line about
  // it on the left, its control in a column of the same width on the right. On a phone
  // the control goes under the name; a yes-or-no switch keeps its place at the edge.
  let {
    label,
    settingKey,
    hint = "",
    checked,
    disabled = false,
    wide = false,
    onchange,
    children,
  }: {
    label: string;
    settingKey?: string;
    hint?: string;
    /** A switch instead of `children`: only for a plain yes or no. */
    checked?: boolean;
    disabled?: boolean;
    /** The control needs the whole width: chips, words in two languages. */
    wide?: boolean;
    onchange?: (value: boolean) => void;
    children?: Snippet;
  } = $props();
</script>

<div
  data-settings-anchor={settingKey && `settings-field:${settingKey}`}
  class={["cb-row", { "is-wide": wide, "is-switch": checked !== undefined }]}
>
  <div class="cb-row-name">
    <strong>{label}</strong>
    {#if hint}<small>{hint}</small>{/if}
  </div>
  <div class="cb-row-control">
    {#if checked !== undefined}
      <Switch.Root
        class="admin-switch-root"
        {checked}
        {disabled}
        aria-label={label}
        onCheckedChange={(value) => onchange?.(value)}
        ><Switch.Thumb class="admin-switch-thumb" /></Switch.Root
      >
    {:else}{@render children?.()}{/if}
  </div>
</div>

<style>
  .cb-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 300px;
    align-items: center;
    gap: 10px 24px;
    min-height: 60px;
    padding: 10px 20px;
  }
  .cb-row.is-wide {
    grid-template-columns: minmax(0, 1fr);
    padding-block: 14px 16px;
  }
  .cb-row-name {
    display: grid;
    gap: 2px;
    min-width: 0;
  }
  .cb-row-name strong {
    font-size: 14px;
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .cb-row-name small {
    color: var(--admin-muted);
    font-size: 12.5px;
    line-height: 1.4;
  }
  .cb-row-control {
    display: grid;
    min-width: 0;
  }
  .is-switch .cb-row-control {
    justify-items: end;
  }
  /* A finger gets more than the switch shows. */
  .cb-row :global(.admin-switch-root::before) {
    content: "";
    position: absolute;
    inset: -12px -6px;
  }
  @container cb-mid (max-width: 560px) {
    .cb-row {
      grid-template-columns: minmax(0, 1fr);
      gap: 10px;
      padding-inline: 16px;
    }
    .cb-row.is-switch {
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 16px;
    }
  }
</style>
