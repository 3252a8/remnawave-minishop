import {
  SETTINGS_SCREEN_GROUPS,
  settingsScreenKey,
  type SettingsScreenId,
} from "$lib/admin/settingsScreens";
import type { Translate } from "$lib/webapp/types";
import type { AdminSectionDescriptor } from "./sections/registry";
import { SCREEN_ICONS } from "./sections/settings/screenIcons";

/** A screen of the Settings page, or a section of the panel that stands in its menu. */
export type SettingsMenuItem = {
  key: string;
  label: string;
  hint: string;
  icon: unknown;
  screen?: SettingsScreenId;
  section?: AdminSectionDescriptor;
};
export type SettingsMenuGroup = { id: string; label: string; items: SettingsMenuItem[] };

const GROUP_IDS: ReadonlySet<string> = new Set(SETTINGS_SCREEN_GROUPS.map(({ id }) => id));

/** Whether the section has left the main menu for the menu of the settings. */
export function standsInSettings(section: AdminSectionDescriptor | undefined): boolean {
  return Boolean(
    section?.settingsPath || (section?.settingsGroup && GROUP_IDS.has(section.settingsGroup))
  );
}

/** The menu of the settings: the sidebar and the list of screens on a phone draw the same one. */
export function settingsMenu(
  at: Translate,
  sections: readonly AdminSectionDescriptor[]
): SettingsMenuGroup[] {
  return SETTINGS_SCREEN_GROUPS.map(({ id, screens }) => ({
    id,
    label: at(`settings_group_${id}`),
    items: [
      ...screens.map((screen): SettingsMenuItem => ({
        key: `screen:${screen}`,
        label: at(settingsScreenKey(screen)),
        hint: at(`${settingsScreenKey(screen)}_hint`),
        icon: SCREEN_ICONS[screen],
        screen,
      })),
      ...sections
        .filter((section) => section.settingsGroup === id)
        .sort((left, right) => left.order - right.order || left.id.localeCompare(right.id))
        .map((section): SettingsMenuItem => ({
          key: `section:${section.id}`,
          label: at(section.i18nKey, {}, section.fallbackLabel),
          hint: at(section.subtitleI18nKey, {}, section.fallbackSubtitle),
          icon: section.icon,
          section,
        })),
    ],
  })).filter((group) => group.items.length);
}
