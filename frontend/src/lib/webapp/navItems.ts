/**
 * The items of the cabinet's menu, the same for every format the menu takes
 * (`webapp/nav/*`): the sections of the core the shop has turned on, then the pages
 * of plugins, in the order a theme gives (`lib/theme/nav.ts`).
 */
import { navOrder, type NavArrangement, type NavFormats } from "$lib/theme/nav";
import type { UserNavigationItem } from "./extensionHost";

/** The icon of an item: a section of the core, or what a plugin's page names. */
export type NavIconName =
  "home" | "gift" | "handshake" | "device" | "support" | "settings" | "star" | "shield";

export type NavEntry = {
  /** `home`, `invite`, … or `<plugin>:<view>`. */
  id: string;
  label: string;
  icon: NavIconName;
  /** The screen shown is this item's. */
  current: boolean;
  /** A screen under this item is shown (the settings' own pages): marked, not current. */
  parent: boolean;
  /** Something waits there: unread answers, an account to link. */
  attention: boolean;
  select: () => void;
  plugin: boolean;
};

/** What a theme sets for the menu (`themeView.ts`). */
export type ThemeNav = { layout: NavArrangement | null; formats: NavFormats };

export type NavInput = {
  activeTab: string;
  screen: string;
  pathname: string;
  labels: Record<"home" | "invite" | "partner" | "devices" | "support" | "settings", string>;
  bonuses: boolean;
  partner: boolean;
  devices: boolean;
  support: boolean;
  supportAttention: boolean;
  settingsAttention: boolean;
  /** The settings' own pages: under it on a computer, not items of their own. */
  settingsChild: boolean;
  actions: Record<"home" | "invite" | "partner" | "devices" | "support" | "settings", () => void>;
  extensions: readonly UserNavigationItem[];
  openExtension: (path: string) => void;
};

/** The icon of each section of the core: the menu draws it, and the theme editor beside a picture of its own. */
export const CORE_NAV_ICONS = {
  home: "home",
  invite: "gift",
  partner: "handshake",
  devices: "device",
  support: "support",
  settings: "settings",
} as const satisfies Record<keyof NavInput["labels"], NavIconName>;

const PLUGIN_ICONS: Record<string, NavIconName> = {
  star: "star",
  gift: "gift",
  device: "device",
  home: "home",
  support: "support",
  settings: "settings",
  shield: "shield",
};

/** The items the cabinet has now, in the core's order. */
export function coreNavEntries(input: NavInput): NavEntry[] {
  const section = (id: keyof NavInput["labels"], attention = false): NavEntry => {
    const parent = id === "settings" && input.settingsChild;
    return {
      id,
      label: input.labels[id],
      icon: CORE_NAV_ICONS[id],
      current: input.activeTab === id && !parent,
      parent,
      attention,
      select: input.actions[id],
      plugin: false,
    };
  };
  const out: NavEntry[] = [section("home")];
  if (input.bonuses) out.push(section("invite"));
  if (input.partner) out.push(section("partner"));
  if (input.devices) out.push(section("devices"));
  if (input.support) out.push(section("support", input.supportAttention));
  out.push(section("settings", input.settingsAttention));
  for (const item of input.extensions)
    out.push({
      id: item.id,
      label: item.label,
      icon: PLUGIN_ICONS[item.icon] || "star",
      current: input.screen === "extensions" && input.pathname === item.path,
      parent: false,
      attention: false,
      select: () => input.openExtension(item.path),
      plugin: true,
    });
  return out;
}

/** The items to draw, in the theme's order. */
export function navEntries(input: NavInput, layout: NavArrangement | null): NavEntry[] {
  return navOrder(layout, coreNavEntries(input));
}
