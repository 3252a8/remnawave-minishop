/**
 * The menu's items for the parts of the cabinet that draw them outside the menu:
 * the home screen's tiles when a theme has no menu (`nav` `launcher`). The shell
 * (`webapp/WebAppShell.svelte`) provides them; a getter keeps them current.
 */
import { getContext, setContext } from "svelte";
import type { NavEntry } from "./navItems";

const KEY = Symbol("cabinet-nav");

export type CabinetNav = {
  readonly entries: readonly NavEntry[];
  /** The menu is the home screen's tiles here (phone or computer, as it is drawn now). */
  readonly launcher: boolean;
};

export function provideCabinetNav(nav: CabinetNav): void {
  setContext(KEY, nav);
}

export function cabinetNav(): CabinetNav | null {
  return getContext<CabinetNav | undefined>(KEY) ?? null;
}
