/** The shop's icons as an administrator chooses them: by name, one set for every window. */
import type { ComponentType, SvelteComponent } from "svelte";
import * as UiIcons from "$components/ui/icons.js";

export type IconComponent = ComponentType<SvelteComponent<Record<string, unknown>>>;

const icons = UiIcons as Record<string, unknown>;

export const ICON_NAMES: readonly string[] = Object.keys(icons)
  .filter((name) => /^[A-Z]/.test(name))
  .sort((a, b) => a.localeCompare(b));

/** The icon of a name; null for a name the set does not have. */
export function iconByName(name: unknown): IconComponent | null {
  const key = String(name || "").trim();
  return /^[A-Z]/.test(key) ? ((icons[key] as IconComponent | undefined) ?? null) : null;
}

export function findIcons(search: string): readonly string[] {
  const asked = search.trim().toLowerCase();
  return asked ? ICON_NAMES.filter((name) => name.toLowerCase().includes(asked)) : ICON_NAMES;
}
