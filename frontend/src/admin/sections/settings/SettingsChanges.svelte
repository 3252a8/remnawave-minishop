<script lang="ts">
  import UnsavedChanges from "../../UnsavedChanges.svelte";
  import type { SettingsPage } from "./settingsPage.svelte";

  // The changes of every screen of the settings. On the page the list is in the panel's header,
  // where the context of the page does not reach: the page is handed over.
  let { page, onjump }: { page: SettingsPage; onjump: (key: string) => void } = $props();

  const tools = $derived(page.tools);
  const items = $derived(
    Object.keys(tools.store.settingsDirty).map((key) => {
      const field = tools.field(key);
      return { id: key, name: field ? tools.label(field) : key, detail: page.pathOf(key) };
    })
  );
</script>

<UnsavedChanges
  at={tools.at}
  {items}
  extra={Number(tools.store.extraDirtyCount || 0)}
  onopen={onjump}
  onundo={tools.store.clearDirty}
  onundoall={tools.store.discardChanges}
/>
