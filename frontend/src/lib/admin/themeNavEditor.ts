/**
 * The items of the cabinet's menu in the theme editor («Navigation»): the sections
 * of the core and the pages plugins put in the menu, in the theme's order, and what
 * it writes to `builder.json` (`screens.cabinet.nav.items`). The Mini App reads them
 * in `lib/theme/nav.ts`.
 */
import { sameValue } from "$lib/builder/draft";
import type { BuilderNavItem } from "$lib/theme/builder";
import { NAV_CORE_ITEMS, navItemKnown, navItemPinned } from "$lib/theme/nav";

/** A page of a plugin in the menu: `<plugin>:<page>` and its label. */
export type MenuPluginPage = { id: string; label: string };
export type NavItemRow = { id: string; hidden: boolean; plugin: boolean; label: string };

/** Every item once: the theme's order first, then the core's sections and the plugins'. */
export function navItemRows(
  items: readonly BuilderNavItem[] | undefined,
  pages: readonly MenuPluginPage[]
): NavItemRow[] {
  const labels = new Map(pages.map((page) => [page.id, page.label]));
  const known = [...NAV_CORE_ITEMS, ...pages.map((page) => page.id)];
  const rows: NavItemRow[] = [];
  for (const item of items || []) {
    if (!navItemKnown(item.id) || rows.some((row) => row.id === item.id)) continue;
    const plugin = !(NAV_CORE_ITEMS as readonly string[]).includes(item.id);
    // A plugin's page no longer installed stays in the theme, but is not shown here.
    if (plugin && !labels.has(item.id)) continue;
    rows.push({
      id: item.id,
      hidden: Boolean(item.hidden) && !navItemPinned(item.id),
      plugin,
      label: labels.get(item.id) ?? "",
    });
  }
  for (const id of known)
    if (!rows.some((row) => row.id === id))
      rows.push({
        id,
        hidden: false,
        plugin: !(NAV_CORE_ITEMS as readonly string[]).includes(id),
        label: labels.get(id) ?? "",
      });
  return rows;
}

/**
 * What `builder.json` keeps of the rows: every item, `hidden` only where it is. The
 * items of the theme for pages not installed now are kept at the end. The menu as the core
 * draws it is written as none: a change taken back leaves nothing.
 */
export function navItemEntries(
  rows: readonly NavItemRow[],
  before: readonly BuilderNavItem[] | undefined,
  pages: readonly MenuPluginPage[] = []
): BuilderNavItem[] | undefined {
  const out: BuilderNavItem[] = rows.map(({ id, hidden }) => (hidden ? { id, hidden } : { id }));
  for (const item of before || [])
    if (navItemKnown(item.id) && !out.some((other) => other.id === item.id)) out.push(item);
  const core = navItemRows(undefined, pages).map(({ id }) => ({ id }));
  return sameValue(out, core) ? undefined : out;
}

export function movedItem(rows: readonly NavItemRow[], from: number, to: number): NavItemRow[] {
  const next = [...rows];
  if (from < 0 || from >= next.length || to < 0 || to >= next.length) return next;
  const [row] = next.splice(from, 1);
  next.splice(to, 0, row);
  return next;
}

export function toggledItem(rows: readonly NavItemRow[], id: string): NavItemRow[] {
  if (navItemPinned(id)) return [...rows];
  return rows.map((row) => (row.id === id ? { ...row, hidden: !row.hidden } : row));
}

/** The pages enabled plugins put in the menu, from the admin's list (`user_pages`). */
export function menuPluginPages(inventory: unknown): MenuPluginPage[] {
  const installations =
    inventory && typeof inventory === "object"
      ? (inventory as { installations?: unknown }).installations
      : null;
  if (!installations || typeof installations !== "object") return [];
  const out: MenuPluginPage[] = [];
  for (const raw of Object.values(installations as Record<string, unknown>)) {
    const item = (raw || {}) as { enabled?: unknown; user_pages?: unknown };
    if (item.enabled === false || !Array.isArray(item.user_pages)) continue;
    for (const page of item.user_pages as unknown[]) {
      const { id, label } = (page || {}) as { id?: unknown; label?: unknown };
      if (navItemKnown(id) && !out.some((other) => other.id === id))
        out.push({ id, label: typeof label === "string" ? label : id });
    }
  }
  return out;
}
