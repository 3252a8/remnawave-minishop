/**
 * Where a theme's JavaScript may draw (docs/features/theme-effects.md): the three surfaces
 * the Core keeps under the content and a layer over a part of the contract. Of the parts
 * only those a layer cannot harm are open: the shell, the menu as a whole and the blocks
 * that are cards; besides them the blocks of plugins (`plugin.<plugin>.<view>`). Fields,
 * windows and the parts of the purchase are not among them.
 */
import { THEME_PART_NAMES, THEME_PARTS, type ThemePartName, type ThemePartSpec } from "./parts";

export type ThemeEffectSurfaceName =
  "shell.background" | "home.header.surface" | "home.card.surface";

const WHOLES = ["shell", "shell.screen", "shell.header", "nav", "nav.sheet", "nav.tile"] as const;

type CardPart = {
  [Name in ThemePartName]: (typeof THEME_PARTS)[Name] extends { base: "card" } ? Name : never;
}[ThemePartName];
export type ThemeEffectPart = (typeof WHOLES)[number] | CardPart | `plugin.${string}.${string}`;

/** The parts of the registry a layer may lie on, for `theme-contract.json`. */
export function effectParts(): ThemePartName[] {
  return THEME_PART_NAMES.filter((name) => {
    const spec: ThemePartSpec = THEME_PARTS[name];
    return spec.base === "card" || (WHOLES as readonly string[]).includes(name);
  });
}
