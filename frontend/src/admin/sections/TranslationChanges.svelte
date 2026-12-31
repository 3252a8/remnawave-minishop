<script lang="ts">
  import type { TranslationsStore } from "$lib/admin/stores/translationsStore";
  import type { Translate } from "$lib/webapp/types";
  import UnsavedChanges from "../UnsavedChanges.svelte";

  // The changed texts of every language, listed in the panel's header beside the Save. It is
  // drawn outside the section: the store is handed over.
  let {
    at,
    store,
    onopen,
  }: { at: Translate; store: TranslationsStore; onopen: (id: string) => void } = $props();

  const items = $derived(
    Object.entries(store.translationsDirty).map(([id, change]) => {
      const language = store.translationLanguages.find((item) => item.code === change.lang);
      const text = change.deleted ? at("translations_change_reset") : change.value;
      return { id, name: change.key, detail: `${language?.label || change.lang}: ${text}` };
    })
  );
  function undo(id: string): void {
    const change = store.translationsDirty[id];
    if (change) store.clearDirty(change.lang, change.key);
  }
</script>

<UnsavedChanges
  {at}
  {items}
  {onopen}
  onundo={undo}
  onundoall={() => Object.keys(store.translationsDirty).forEach(undo)}
/>
