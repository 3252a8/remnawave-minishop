/**
 * The colours of the theme in one of its schemes, for its small picture in «Settings»
 * (SettingsLook.svelte): the variables the shell takes in that scheme, only those the
 * picture draws with. What a style sheet of the theme sets stays the one of the page.
 */
import {
  materializeThemeEntry,
  themeEntryToInlineStyle,
  type ThemeEntry,
} from "$lib/webapp/themeStyle.js";

const DRAWN = ["--accent:", "--bg:", "--panel:", "--border:", "--text:"];

export function schemeColors(
  theme: ThemeEntry | null | undefined,
  scheme: "light" | "dark",
  primary?: string
): string {
  return themeEntryToInlineStyle(materializeThemeEntry(theme, scheme), primary)
    .split(";")
    .filter((part) => DRAWN.some((name) => part.startsWith(name)))
    .join(";");
}
