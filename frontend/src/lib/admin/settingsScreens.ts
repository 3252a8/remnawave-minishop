import {
  normalizeSettingsPath,
  settingsPathMatches,
  settingsPathToken,
  type SettingsPath,
} from "./settingsPath";

/**
 * The map of the settings: the screens, their groups in the menu and their tabs. The panel's
 * sidebar draws the menu from it before the settings themselves are loaded, so this module
 * knows nothing of the manifest; where each setting stands is in `settingsLayout.ts`.
 */
export const SETTINGS_SCREEN_IDS = [
  "general",
  "payments",
  "login-methods",
  "connection",
  "notifications",
  "support",
  "programs",
  "menu",
  "remnawave",
  "access",
  "data",
] as const;
export type SettingsScreenId = (typeof SETTINGS_SCREEN_IDS)[number];

/**
 * The groups of the menu. A section of the panel joins one with `settingsGroup` in the
 * registry: it keeps its address and its own page, and stands after the screens of the group.
 */
export const SETTINGS_SCREEN_GROUPS: readonly {
  id: string;
  screens: readonly SettingsScreenId[];
}[] = [
  { id: "shop", screens: ["general", "payments", "login-methods", "connection"] },
  { id: "customers", screens: ["notifications", "support", "programs", "menu"] },
  { id: "look", screens: [] },
  { id: "server", screens: ["remnawave", "access", "data"] },
];

/** Tabs of a screen, the first one is open by default. */
export const SETTINGS_SCREEN_TABS: Partial<Record<SettingsScreenId, readonly string[]>> = {
  payments: ["providers", "order", "balance"],
  notifications: ["clients", "admins"],
  programs: ["referral", "partner"],
  menu: ["buttons", "bot"],
  access: ["access", "protection"],
  data: ["archives", "schedule"],
};

export type SettingsSpot = {
  screen: SettingsScreenId;
  tab?: string;
  /** The card to scroll to. */
  group?: string;
};

/** Screens that joined another one: links and bookmarks still lead to their settings. */
const JOINED_SCREENS: Record<string, SettingsSpot> = {
  "menu-buttons": { screen: "menu", tab: "buttons" },
  bot: { screen: "menu", tab: "bot" },
  journal: { screen: "notifications", tab: "admins" },
  email: { screen: "remnawave", group: "smtp" },
  operation: { screen: "general", group: "maintenance" },
  protection: { screen: "access", tab: "protection" },
};

/** The program an address names: `/settings/partner`, `/settings/marketing/partner`. */
export function settingsProgram(path: SettingsPath): string | undefined {
  const named = settingsPathToken(path[0]) === "marketing" ? path[1] : path[0];
  return SETTINGS_SCREEN_TABS.programs?.find((id) => settingsPathMatches(named, id));
}

/** What the first part of an address names when it names a screen. */
export function settingsScreenSpot(segment: unknown): SettingsSpot | undefined {
  const screen = SETTINGS_SCREEN_IDS.find((id) => settingsPathMatches(segment, id));
  if (screen) return { screen };
  const joined = Object.keys(JOINED_SCREENS).find((id) => settingsPathMatches(segment, id));
  return joined ? JOINED_SCREENS[joined] : undefined;
}

/**
 * The screen an address opens, as far as its words say. An address of a former section needs
 * the manifest to be read: the page puts the present one in its place when it opens.
 */
export function settingsScreenOfPath(path: unknown): SettingsScreenId | undefined {
  const segments = normalizeSettingsPath(path);
  if (!segments.length) return undefined;
  if (settingsProgram(segments)) return "programs";
  return settingsScreenSpot(segments[0])?.screen;
}

export const settingsScreenKey = (screen: SettingsScreenId) =>
  `settings_screen_${screen.replace(/-/g, "_")}`;
