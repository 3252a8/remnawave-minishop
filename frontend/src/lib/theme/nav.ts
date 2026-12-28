/**
 * The menu of the cabinet as a theme sets it (`screens.cabinet.nav` of
 * `builder.json`): its format on a phone and on a computer, how it looks
 * and the order of its items.
 *
 * The settings reach the Mini App as shell attributes (`data-nav`, `data-nav-place`,
 * `data-nav-pos`, `data-nav-active`, `data-nav-labels`, `data-nav-height`,
 * `data-nav-icon`, `data-nav-desktop`, registry in `looks.ts`) and the order as `layout.nav` of the
 * theme entry. The server mirrors this file in
 * `backend/config/theme_packages/builder_nav.py` and `config/webapp_themes_models.py`
 * (`NavLayout`); `tests/contracts/test_theme_builder_schema.py` compares them.
 */
import { BUILDER_NAV_FORMATS, type BuilderNav, type BuilderNavFormat } from "./builder";
import {
  THEME_SHELL_SETTINGS,
  type NavDesktop,
  type NavLabels,
  type NavPlace,
  type ThemeStyleChoice,
} from "./looks";

/** The sections of the core in the menu, in the core's order. */
export const NAV_CORE_ITEMS = [
  "home",
  "invite",
  "partner",
  "devices",
  "support",
  "settings",
] as const;
/** Never hidden: the home screen and the settings (the account lives there). */
export const NAV_PINNED_ITEMS = ["home", "settings"] as const;
export const NAV_ITEMS_LIMIT = 32;
/** A page of a plugin: `<plugin>:<view>`. */
const NAV_PLUGIN_ITEM = /^[a-z0-9][a-z0-9_.-]{0,63}:[a-z0-9][a-z0-9_-]{0,63}$/;

export function navItemKnown(value: unknown): value is string {
  return (
    typeof value === "string" &&
    ((NAV_CORE_ITEMS as readonly string[]).includes(value) || NAV_PLUGIN_ITEM.test(value))
  );
}

export function navItemPinned(id: string): boolean {
  return (NAV_PINNED_ITEMS as readonly string[]).includes(id);
}

/** The shell settings of the menu, as `nav_looks()` gives them. */
export function navLooks(nav: BuilderNav | undefined): Record<string, string> {
  const phone = nav?.phone || {};
  const out: Record<string, string> = {};
  if (phone.format) out.nav = phone.format;
  if (phone.place) out.nav_place = phone.place;
  if (phone.position) out.nav_pos = phone.position;
  if (phone.active) out.nav_active = phone.active;
  if (phone.labels) out.nav_labels = phone.labels;
  if (typeof phone.height === "number") out.nav_height = "own";
  if (typeof phone.icon === "number") out.nav_icon = "own";
  if (nav?.desktop?.format) out.nav_desktop = nav.desktop.format;
  return out;
}

/** The height of the menu and the size of its icons, as `nav_tokens()` gives them. */
export function navTokens(nav: BuilderNav | undefined): Record<string, string> {
  const phone = nav?.phone || {};
  const out: Record<string, string> = {};
  if (typeof phone.height === "number") out["--bottom-nav-height"] = `${phone.height}px`;
  if (typeof phone.icon === "number") out["--nav-icon"] = `${phone.icon}px`;
  return out;
}

/** An order of the menu's items and the hidden ones (`layout.nav` of the theme entry). */
export type NavArrangement = { order: string[]; hidden: string[] };

/** `layout.nav` the settings give, as `nav_layout()`; `undefined` for the core's own. */
export function navLayout(nav: BuilderNav | undefined): NavArrangement | undefined {
  const items = nav?.items || [];
  if (!items.length) return undefined;
  return {
    order: items.map((item) => item.id),
    hidden: items.filter((item) => item.hidden).map((item) => item.id),
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function knownItems(value: unknown): string[] {
  const out: string[] = [];
  if (!Array.isArray(value)) return out;
  for (const item of value)
    if (navItemKnown(item) && !out.includes(item) && out.length < NAV_ITEMS_LIMIT) out.push(item);
  return out;
}

/** `layout.nav` of a theme entry, read leniently like the server (`NavLayout`). */
export function themeNavLayout(entry: unknown): NavArrangement | null {
  const layout = isRecord(entry) && isRecord(entry.layout) ? entry.layout : null;
  const nav = layout && isRecord(layout.nav) ? layout.nav : null;
  if (!nav) return null;
  return {
    order: knownItems(nav.order),
    hidden: knownItems(nav.hidden).filter((id) => !navItemPinned(id)),
  };
}

/**
 * The items to draw, in order. `available` is what the cabinet has now, in the
 * core's order (its sections, then the pages of plugins). A theme's order comes
 * first; the items it does not list (a plugin installed later) follow in the core's
 * order; the items it lists but the cabinet does not have are left out.
 */
export function navOrder<T extends { id: string }>(
  layout: NavArrangement | null,
  available: readonly T[]
): T[] {
  if (!layout) return [...available];
  const byId = new Map(available.map((item) => [item.id, item]));
  const listed = layout.order.flatMap((id) => (byId.has(id) ? [byId.get(id) as T] : []));
  const rest = available.filter((item) => !layout.order.includes(item.id));
  return [...listed, ...rest].filter((item) => !layout.hidden.includes(item.id));
}

/** The formats of the menu the cabinet draws: on a phone and on a computer. */
export type NavFormats = { phone: BuilderNavFormat; desktop: NavDesktop };

/** The formats a theme's choice gives; without a choice, the core's own. */
export function navFormats(choice: ThemeStyleChoice): NavFormats {
  const raw = choice.nav;
  const phone = (
    (BUILDER_NAV_FORMATS as readonly string[]).includes(raw || "")
      ? raw
      : THEME_SHELL_SETTINGS.nav.default
  ) as BuilderNavFormat;
  return { phone, desktop: choice.nav_desktop || THEME_SHELL_SETTINGS.nav_desktop.default };
}

/** The settings of `screens.cabinet.nav.phone` besides the format. */
export type NavPhoneSetting = "place" | "position" | "active" | "labels" | "height" | "icon";

/**
 * The edge each format stands at without `place`; `null`: the format has no edge to
 * choose (the sheet rises from the bottom, the round button is in the corner, the tiles
 * are on the home screen).
 */
export const NAV_PLACE_OWN: Record<BuilderNavFormat, NavPlace | null> = {
  bar: "bottom",
  island: "bottom",
  seg: "top",
  sheet: null,
  fab: null,
  launcher: null,
};

/**
 * What each format of a phone draws of the settings (styles/theme-nav.css): the
 * sheet and the fan always name their items and have no height of their
 * own; the tiles mark no current item.
 */
export const NAV_PHONE_SETTINGS: Record<BuilderNavFormat, readonly NavPhoneSetting[]> = {
  bar: ["place", "active", "labels", "height", "icon"],
  island: ["place", "position", "active", "labels", "height", "icon"],
  seg: ["place", "active", "labels", "icon"],
  sheet: ["active", "icon"],
  fab: ["active", "icon"],
  launcher: ["icon"],
};

/** What each format of a computer draws of them: the current item, the icons, the bar's labels. */
export const NAV_DESKTOP_SETTINGS: Record<NavDesktop, readonly NavPhoneSetting[]> = {
  column: ["active", "icon"],
  topbar: ["active", "labels", "icon"],
  launcher: ["icon"],
};

/** The settings the menu's formats on a phone and on a computer draw. */
export function navSettingsShown(
  phone: BuilderNavFormat,
  desktop: NavDesktop
): ReadonlySet<NavPhoneSetting> {
  return new Set([...NAV_PHONE_SETTINGS[phone], ...NAV_DESKTOP_SETTINGS[desktop]]);
}

/**
 * What the labels are without a choice (`auto`) where the format has a single look for it:
 * the capsule shows icons only, the bar on top of a computer always the names. The bar and
 * the island decide by the number of the items, so there `auto` is a look of its own.
 */
const NAV_LABELS_OWN: Partial<Record<BuilderNavFormat | NavDesktop, NavLabels>> = {
  bar: "auto",
  island: "auto",
  seg: "none",
  topbar: "always",
};

/**
 * The labels to offer for the formats chosen and the one a menu without a choice has:
 * `auto` is left out where it would repeat another value in every format drawn.
 */
export function navLabelsShown(
  phone: BuilderNavFormat,
  desktop: NavDesktop
): { values: NavLabels[]; own: NavLabels } {
  const own = new Set(
    [NAV_LABELS_OWN[phone], NAV_LABELS_OWN[desktop]].filter((it) => it !== undefined)
  );
  const [only = "auto"] = own;
  const single: NavLabels = own.size === 1 ? only : "auto";
  const values = Object.keys(THEME_SHELL_SETTINGS.nav_labels.values) as NavLabels[];
  return { values: values.filter((value) => value !== "auto" || single === "auto"), own: single };
}

/** The edge the menu stands at: the theme's `place` where the format has one, else its own. */
export function navPlaceOf(format: BuilderNavFormat, place: NavPlace | undefined): NavPlace | null {
  const own = NAV_PLACE_OWN[format];
  return own && (place ?? own);
}
