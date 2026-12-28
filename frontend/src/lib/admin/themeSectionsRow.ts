/**
 * «Sections as tiles» of the home screen in the theme editor. The owner shows it with any
 * menu; on a device without a menu (`launcher`) it is the only way to the sections, so it
 * is there whatever the row says and cannot be hidden.
 */
import { keyValue } from "$lib/builder/edits";
import type { ThemeBuilder } from "$lib/theme/builder";
import { THEME_SHELL_SETTINGS } from "$lib/theme/looks";
import type { HomeList } from "./themeHomeEditor";

export type Device = "phone" | "desktop";

/** The devices where the cabinet has no menu. */
export function devicesWithoutMenu(
  builder: ThemeBuilder,
  baseLooks: Record<string, string> = {}
): Device[] {
  const format = (device: Device, name: "nav" | "nav_desktop") =>
    keyValue(builder, `screens.cabinet.nav.${device}.format`) ??
    baseLooks[name] ??
    THEME_SHELL_SETTINGS[name].default;
  const out: Device[] = [];
  if (format("phone", "nav") === "launcher") out.push("phone");
  if (format("desktop", "nav_desktop") === "launcher") out.push("desktop");
  return out;
}

/** The devices a list lays out: the phone's is a computer's too without one of its own. */
export function devicesOf(list: HomeList, desktopOn: boolean): Device[] {
  if (list === "desktop") return ["desktop"];
  return desktopOn ? ["phone"] : ["phone", "desktop"];
}
