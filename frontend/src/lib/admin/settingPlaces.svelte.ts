import type { SettingsScreenId } from "./settingsScreens";

// The Settings page knows on which screen each setting stands; the menu in the panel's sidebar
// marks the screens with unsaved changes, also while another section of the menu is open.
let places = $state.raw<ReadonlyMap<string, SettingsScreenId>>(new Map());

export function publishSettingPlaces(next: ReadonlyMap<string, SettingsScreenId>): void {
  places = next;
}

/** The screens the changed settings stand on. */
export function screensOfSettings(keys: readonly string[]): ReadonlySet<SettingsScreenId> {
  return new Set(keys.map((key) => places.get(key)).filter((screen) => screen !== undefined));
}
