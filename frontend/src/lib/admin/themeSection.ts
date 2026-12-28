/**
 * What of `builder.json` belongs to a section of the theme editor, and taking one section
 * from another theme («Take from a theme…»).
 *
 * Tokens are one bag in the file (`style.tokens` and the two schemes), but several sections
 * set them: the logo's size is of «Home», Google's fonts of «Type». A section is reset and
 * taken with its own tokens only.
 */
import type { ThemeEntry, ThemeVariant } from "./appearanceOptions";
import { hasKeys, resetKeys, setKey, takeKeys } from "$lib/builder/edits";
import type { ThemeBuilder } from "$lib/theme/builder";
import { BUTTON_TEXT, OWN_ACCENT, builderThemeEntry, onlyScheme } from "$lib/theme/builderCompile";
import {
  ADMIN_FALLBACKS,
  COLOR_TOKENS,
  SECTION_KEYS,
  TAKEN_STYLE_KEYS,
  type ThemeSection,
} from "./themeEditor";
import { withoutBaseView } from "./themeHomeEditor";

type Values = Record<string, string>;

/** Tokens of other sections than «Colours». */
const TOKEN_SECTIONS: Record<string, ThemeSection> = {
  font_sans: "type",
  font_logo: "type",
  font_mono: "type",
  separator: "type",
  shadow_soft: "shape",
  shadow_strong: "shape",
  shadow_popover: "shape",
  // Only the theme's own CSS reads it.
  transparency: "css",
  home_logo_scale: "home",
  home_logo_scale_mobile: "home",
  home_logo_scale_desktop: "home",
  home_logo_width_mobile: "home",
  home_logo_width_desktop: "home",
};
const BAGS = ["style.tokens", "style.variants.dark.tokens", "style.variants.light.tokens"];

function tokenKeys(builder: ThemeBuilder, section: ThemeSection): string[] {
  const { tokens, variants } = builder.style || {};
  return [tokens, variants?.dark?.tokens, variants?.light?.tokens].flatMap((bag, index) =>
    Object.keys(bag || {})
      .filter((name) => (TOKEN_SECTIONS[name] || "colors") === section)
      .map((name) => `${BAGS[index]}.${name}`)
  );
}

/** Every part of the draft the section sets. */
export function sectionKeys(builder: ThemeBuilder, section: ThemeSection): string[] {
  return [...SECTION_KEYS[section], ...tokenKeys(builder, section)];
}
/** Whether the draft changes what the section sets; `baseLooks`: the looks of its base. */
export function sectionDiffers(
  builder: ThemeBuilder,
  section: ThemeSection,
  baseLooks: Readonly<Record<string, string>> = {}
): boolean {
  const draft = section === "home" ? withoutBaseView(builder, baseLooks.home_view) : builder;
  return hasKeys(draft, sectionKeys(draft, section));
}
/** The draft with the section as in its base theme. */
export function resetSection(builder: ThemeBuilder, section: ThemeSection): ThemeBuilder {
  return resetKeys(builder, sectionKeys(builder, section));
}

/** Sections one theme gives to another; «Shape and shadows» gives the whole style at once. */
export const TAKEN_SECTIONS: readonly ThemeSection[] = [
  "colors",
  "shape",
  "backdrop",
  "home",
  "nav",
  "devices",
  "bonuses",
  "support",
  "settings",
  "dialogs",
];

export type TakenTheme = { key: string; builder: ThemeBuilder };

/**
 * The draft with one section as another theme has it; the rest of the draft stays. The
 * built-in bases differ in colours, so those are compared as the two themes are drawn.
 */
export function takeSection(
  draft: ThemeBuilder,
  source: TakenTheme,
  section: ThemeSection,
  themes: readonly ThemeEntry[]
): ThemeBuilder {
  if (section === "colors") return takeColors(draft, source, themes);
  const sections: ThemeSection[] = section === "shape" ? ["shape", "type", "surface"] : [section];
  const parts = section === "shape" ? TAKEN_STYLE_KEYS : SECTION_KEYS[section];
  const tokens = sections.flatMap((id) => [
    ...tokenKeys(draft, id),
    ...tokenKeys(source.builder, id),
  ]);
  return takeKeys(draft, source.builder, [...parts, ...tokens]);
}

function takeColors(
  draft: ThemeBuilder,
  source: TakenTheme,
  themes: readonly ThemeEntry[]
): ThemeBuilder {
  const baseOf = (builder: ThemeBuilder) =>
    themes.find((theme) => theme.key === (builder.based_on || "dark"));
  const from = builderThemeEntry(source.key, source.builder, baseOf(source.builder));
  const only = onlyScheme(source.builder);
  const base = baseOf(draft);
  const plain = resetKeys(draft, [
    ...COLOR_TOKENS.map((name) => `style.tokens.${name}`),
    ...BAGS.flatMap((bag) => [BUTTON_TEXT, OWN_ACCENT].map((name) => `${bag}.${name}`)),
  ]);
  const taken = (["dark", "light"] as const).reduce((next, scheme) => {
    // A theme of one scheme gives its colours to that scheme.
    const colors = only && only !== scheme ? undefined : drawn(from, scheme);
    if (!colors) return keptColors(draft, next, scheme);
    const own = drawn(base, scheme) || {};
    // The tone too: a moved theme may draw its light scheme over the core's dark one.
    return [...COLOR_TOKENS, "color_scheme"].reduce((result, name) => {
      const fallback = ADMIN_FALLBACKS[name];
      const value = colors[name] ?? (fallback && own[name] ? colors[fallback] : undefined);
      return setKey(
        result,
        `style.variants.${scheme}.tokens.${name}`,
        value === own[name] ? undefined : value
      );
    }, next);
  }, plain);
  // The text over the accent the source does not name follows the accent here as it does there.
  const inkOf = (builder: ThemeBuilder, scheme: ThemeVariant) =>
    drawn(builderThemeEntry("", builder, base), scheme)?.accent_contrast;
  return (["dark", "light"] as const).reduce((next, scheme) => {
    const { tokens, variants } = source.builder.style || {};
    const chosen = { ...tokens, ...variants?.[scheme]?.tokens }.accent_contrast;
    const key = `style.variants.${scheme}.tokens.accent_contrast`;
    if (chosen) {
      // The one it does name is said here too where it is the base's own: left out, the base
      // would put another in its place over an accent it does not read on.
      const lost = (!only || only === scheme) && inkOf(next, scheme) !== chosen;
      return lost ? setKey(next, key, chosen) : next;
    }
    const bare = setKey(next, key, undefined);
    return inkOf(bare, scheme) === inkOf(next, scheme) ? bare : next;
  }, taken);
}

/** A scheme the source does not have stays as it was: with the colours both schemes shared. */
function keptColors(draft: ThemeBuilder, next: ThemeBuilder, scheme: ThemeVariant): ThemeBuilder {
  const shared = (draft.style?.tokens || {}) as Values;
  const own = (draft.style?.variants?.[scheme]?.tokens || {}) as Values;
  return COLOR_TOKENS.reduce(
    (result, name) =>
      shared[name] && !own[name]
        ? setKey(result, `style.variants.${scheme}.tokens.${name}`, shared[name])
        : result,
    next
  );
}

/** The values of a scheme, or nothing when the theme has none. */
function drawn(entry: unknown, scheme: ThemeVariant): Values | undefined {
  const theme = (entry || {}) as { tokens?: Values; variants?: Record<string, Values> };
  const variant = theme.variants?.[scheme];
  // ASCII and Windows 95 keep their dark scheme in the theme's own tokens.
  const implied = (theme.tokens?.color_scheme || "dark") === scheme;
  return variant || implied ? { ...theme.tokens, ...variant } : undefined;
}
