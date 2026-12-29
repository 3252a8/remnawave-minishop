/**
 * The menu's items for the parts of the cabinet that draw them outside the menu:
 * the home screen's tiles when a theme has no menu (`nav` `launcher`). The shell
 * (`webapp/WebAppShell.svelte`) provides them; a getter keeps them current.
 */
import { createContext } from "svelte";
import type { NavEntry } from "./navItems";

export type CabinetNav = {
  readonly entries: readonly NavEntry[];
  /** The menu is the home screen's tiles here (phone or computer, as it is drawn now). */
  readonly launcher: boolean;
};

const [read, provideCabinetNav, has] = createContext<CabinetNav>();
export { provideCabinetNav };

export function cabinetNav(): CabinetNav | null {
  return has() ? read() : null;
}
