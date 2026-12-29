/** The same named icons are available in the picker and in the cabinet. */
import type { Component } from "svelte";
import * as UiIcons from "./icons.js";

export type IconComponent = Component<{ size?: number; class?: string; "aria-hidden"?: "true" }>;

const icons: Readonly<Record<string, IconComponent>> = UiIcons;

export const ICON_NAMES: readonly string[] = Object.keys(icons)
  .filter((name) => /^[A-Z]/.test(name))
  .sort((a, b) => a.localeCompare(b));

/** The icon of a name; null for a name the set does not have. */
export function iconByName(name: unknown): IconComponent | null {
  const key = String(name || "").trim();
  return /^[A-Z]/.test(key) && Object.hasOwn(icons, key) ? icons[key] : null;
}

export function findIcons(search: string): readonly string[] {
  const asked = search.trim().toLowerCase();
  return asked ? ICON_NAMES.filter((name) => name.toLowerCase().includes(asked)) : ICON_NAMES;
}
