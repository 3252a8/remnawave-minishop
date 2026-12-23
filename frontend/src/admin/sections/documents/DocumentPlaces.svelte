<script lang="ts">
  import { Checkbox } from "$components/ui/index.js";
  import type { Translate } from "$lib/webapp/types.js";

  let {
    at,
    settings = $bindable(false),
    sidebar = $bindable(false),
  }: { at: Translate; settings?: boolean; sidebar?: boolean } = $props();
</script>

{#snippet place(name: string, hint: string, checked: boolean, change: (value: boolean) => void)}
  <label>
    <Checkbox {checked} ariaLabel={name} onCheckedChange={change} />
    <span><strong>{name}</strong><small>{hint}</small></span>
  </label>
{/snippet}

<div class="document-places" role="group" aria-label={at("documents_visibility")}>
  {@render place(
    at("documents_show_in_settings"),
    at("documents_show_in_settings_hint"),
    settings,
    (value) => (settings = value)
  )}
  {@render place(
    at("documents_show_in_sidebar"),
    at("documents_show_in_sidebar_hint"),
    sidebar,
    (value) => (sidebar = value)
  )}
</div>

<style>
  .document-places {
    display: grid;
    gap: 4px;
  }
  label {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    min-height: 44px;
    padding: 6px 0;
    cursor: pointer;
  }
  span {
    display: grid;
    gap: 2px;
  }
  strong {
    font-size: 14px;
    font-weight: 600;
    line-height: 1.3;
  }
  small {
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.4;
  }
</style>
