import type { SettingsStore } from "./stores/settingsStore.svelte";

/** A setting as the admin panel shows it: the owner's edit, else what is saved. */
export function shownSetting(
  settings: Pick<SettingsStore, "settingsDirty" | "settingsSections">,
  key: string
): unknown {
  const dirty = settings.settingsDirty[key];
  if (dirty) return dirty.deleted ? "" : dirty.value;
  for (const section of settings.settingsSections)
    for (const field of section.fields) if (field.key === key) return field.value;
  return "";
}
