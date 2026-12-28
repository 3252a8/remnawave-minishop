<script lang="ts">
  import type { Snippet } from "svelte";
  import { ChevronDown } from "$components/ui/icons.js";
  import type { AdminSettingField } from "$lib/admin/settingsSections";
  import { getSettingsPage } from "./settingsPage.svelte";
  import SettingRow from "./SettingRow.svelte";

  // A card of settings. What is seldom changed stays folded at its foot, with the number of
  // such settings and of the changed ones among them, so nothing hides a change.
  let {
    id,
    title = "",
    fields = [],
    rare = [],
    aside,
    children,
  }: {
    /** The card's own name: the address and the search scroll to it. */
    id: string;
    title?: string;
    fields?: AdminSettingField[];
    rare?: AdminSettingField[];
    /** Beside the heading. */
    aside?: Snippet;
    /** Before the rows. */
    children?: Snippet;
  } = $props();

  const page = getSettingsPage();
  const at = $derived(page.tools.at);
  const open = $derived(page.isOpen(id));
  const changed = $derived(rare.filter((field) => page.tools.dirty(field.key)).length);
  const moreId = $derived(`settings-rare-${id}`);
</script>

<section class="settings-card" data-settings-block={id} tabindex="-1">
  {#if title}
    <header class="settings-card-head">
      <h3>{title}</h3>
      {@render aside?.()}
    </header>
  {/if}
  {@render children?.()}
  {#each fields as field (field.key)}<SettingRow {field} />{/each}
  {#if rare.length}
    {#if open}
      <div id={moreId} class="settings-card-rare">
        {#each rare as field (field.key)}<SettingRow {field} />{/each}
      </div>
    {/if}
    <button
      type="button"
      class="settings-card-more"
      aria-expanded={open}
      aria-controls={open ? moreId : undefined}
      onclick={() => page.toggle(id)}
    >
      <ChevronDown size={16} aria-hidden="true" />
      <span>{at(open ? "settings_rare_hide" : "settings_rare_show", { count: rare.length })}</span>
      {#if changed && !open}<small>{at("settings_changed_count", { count: changed })}</small>{/if}
    </button>
  {/if}
</section>
