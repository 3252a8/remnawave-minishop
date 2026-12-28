/**
 * «Colours and logo»: the owner's values over a theme the editor does not edit.
 *
 * The server keeps the author's tokens and the owner's apart (`owner_look.py`). The window
 * edits them with the parts of the theme editor, so here the owner's side is read into the
 * shape those parts edit — `style.tokens` for what is one for the whole theme (the fonts,
 * the corners, the opacity, the logo), `style.variants.<scheme>.tokens` for the colours —
 * and written back over the author's, who may give a value for a scheme or for the theme.
 */
import type { components } from "$lib/api/openapi.generated";
import type { ThemeBuilder } from "$lib/theme/builder";
import { sameValue } from "$lib/builder/draft";
import { builtApiPath, unwrap } from "$lib/webapp/publicApi";
import type { ThemeEntry, ThemeVariant } from "./appearanceOptions";
import type { AdminApi } from "./checkoutLayoutsApi";
import { changedElsewhere } from "./themeBuilderApi";
import { COLOR_TOKENS } from "./themeEditor";

export type ThemeLook = components["schemas"]["ThemeLookOut"];
type Values = Record<string, string | number>;
type LookSide = { tokens: Values; variants: Partial<Record<ThemeVariant, Values>> };

export const LOOK_SECTIONS = ["colors", "type", "logo"] as const;
export type LookSection = (typeof LOOK_SECTIONS)[number];

/** Values that are one for both schemes, by the section that sets them. */
export const LOOK_WHOLE = {
  type: ["font_sans", "font_logo", "font_mono", "radius", "transparency"],
  logo: [
    "home_logo_scale_mobile",
    "home_logo_width_mobile",
    "home_logo_scale_desktop",
    "home_logo_width_desktop",
  ],
} as const;
const WHOLE: readonly string[] = [...LOOK_WHOLE.type, ...LOOK_WHOLE.logo];
const COLORS: readonly string[] = COLOR_TOKENS;

/** A change the window has no control for (a part of «Subscription» hidden on the older core). */
export type OtherValue = { name: string; scheme: ThemeVariant | ""; value: string | number };

function side(value: ThemeLook["own"] | ThemeLook["author"]): LookSide {
  return { tokens: value.tokens ?? {}, variants: value.variants ?? {} };
}
const isColor = (name: string) => COLORS.includes(name) || name.startsWith("--");
const cssName = (token: string) => `--${token.replaceAll("_", "-")}`;

/** A value of the theme's own beats the theme-wide one where the author set the scheme's. */
function shadowed(author: LookSide, scheme: ThemeVariant, name: string): boolean {
  return author.variants[scheme]?.[name] !== undefined;
}

/** What the owner changed, in the shape the editor's parts edit, and what has no control. */
export function lookDraft(look: ThemeLook): { builder: ThemeBuilder; others: OtherValue[] } {
  const own = side(look.own);
  const author = side(look.author);
  const [opens, ...rest] = look.schemes;
  const tokens: Values = {};
  for (const name of WHOLE) {
    const wide = own.tokens[name];
    const value =
      own.variants[opens]?.[name] ??
      (shadowed(author, opens, name) ? undefined : wide) ??
      rest.map((scheme) => own.variants[scheme]?.[name]).find((item) => item !== undefined);
    if (value !== undefined) tokens[name] = value;
  }
  const variants: Partial<Record<ThemeVariant, { tokens: Values }>> = {};
  for (const scheme of look.schemes) {
    const wide = Object.entries(own.tokens).filter(([name]) => !shadowed(author, scheme, name));
    const colors = Object.fromEntries(
      [...wide, ...Object.entries(own.variants[scheme] ?? {})].filter(([name]) => isColor(name))
    );
    if (Object.keys(colors).length) variants[scheme] = { tokens: colors };
  }
  const left = (values: Values | undefined, scheme: ThemeVariant | ""): OtherValue[] =>
    Object.entries(values ?? {})
      .filter(([name]) => !WHOLE.includes(name) && !isColor(name))
      .map(([name, value]) => ({ name, scheme, value }));
  return {
    builder: {
      schema_version: 1,
      theme_api: 2,
      style: {
        ...(Object.keys(tokens).length ? { tokens } : {}),
        ...(Object.keys(variants).length ? { variants } : {}),
      },
    } as ThemeBuilder,
    others: [
      ...left(own.tokens, ""),
      ...look.schemes.flatMap((scheme) => left(own.variants[scheme], scheme)),
    ],
  };
}

/** The owner's values as the server keeps them: over the author's in every scheme. */
export function lookValues(
  look: ThemeLook,
  builder: ThemeBuilder,
  others: readonly OtherValue[]
): LookSide {
  const author = side(look.author);
  const out: LookSide = { tokens: {}, variants: {} };
  const put = (scheme: ThemeVariant, name: string, value: string | number) => {
    out.variants[scheme] = { ...out.variants[scheme], [name]: value };
  };
  for (const [name, value] of Object.entries((builder.style?.tokens ?? {}) as Values)) {
    out.tokens[name] = value;
    // The scheme's own value of the author's would stay on top of the theme-wide one.
    for (const scheme of look.schemes) if (shadowed(author, scheme, name)) put(scheme, name, value);
  }
  for (const scheme of look.schemes) {
    const values = (builder.style?.variants?.[scheme]?.tokens ?? {}) as Values;
    for (const [name, value] of Object.entries(values)) {
      // A theme without the scheme's own list has one set of colours.
      if (author.variants[scheme]) put(scheme, name, value);
      else out.tokens[name] = value;
    }
  }
  for (const { name, scheme, value } of others) {
    if (scheme) put(scheme, name, value);
    else out.tokens[name] = value;
  }
  return out;
}

/**
 * The theme without the owner's changes, as the parts of the editor read a base: the core's
 * colours of the scheme, the theme's CSS variables over them, then what theme.json says.
 */
export function lookBase(look: ThemeLook, entry: ThemeEntry, core?: ThemeEntry): ThemeEntry {
  const author = side(look.author);
  const [opens] = look.schemes;
  const whole = Object.fromEntries(
    WHOLE.map((name) => [name, author.variants[opens]?.[name] ?? author.tokens[name]]).filter(
      ([, value]) => value !== undefined
    )
  );
  const variants = Object.fromEntries(
    look.schemes.map((scheme) => {
      const css = entry.css_variables_by_variant?.[scheme] ?? {};
      const sheet = Object.fromEntries(
        COLORS.filter((name) => css[cssName(name)]).map((name) => [name, css[cssName(name)]])
      );
      const drawn = (core?.variants as Record<string, Values> | undefined)?.[scheme] ?? {};
      return [
        scheme,
        { ...drawn, ...css, ...sheet, ...author.tokens, ...(author.variants[scheme] ?? {}) },
      ];
    })
  );
  return { key: entry.key, tokens: { ...author.tokens, ...whole }, variants };
}

/** Colours the theme's own CSS names besides the core's: they had a field on the older core. */
export function lookOwnColors(entry: ThemeEntry, scheme: ThemeVariant): string[] {
  const known = new Set(COLORS.map(cssName));
  return Object.keys(entry.css_variables_by_variant?.[scheme] ?? {}).filter(
    (name) => !known.has(name)
  );
}

/** The shop's catalogue with the theme as the owner is changing it, for a preview. */
export function lookCatalog(
  themes: readonly ThemeEntry[],
  key: string,
  look: ThemeLook,
  own: LookSide
): { default_theme: string; themes: ThemeEntry[] } {
  const author = side(look.author);
  return {
    default_theme: key,
    themes: themes.map((theme) => {
      if (theme.key !== key) return theme;
      const variants = Object.fromEntries(
        Object.entries(theme.variants ?? {}).map(([scheme, tokens]) => {
          const name = scheme as ThemeVariant;
          const { color_scheme } = tokens as { color_scheme?: string };
          return [
            scheme,
            {
              ...(color_scheme ? { color_scheme } : {}),
              ...author.variants[name],
              ...own.variants[name],
            },
          ];
        })
      );
      const { color_scheme } = (theme.tokens ?? {}) as { color_scheme?: string };
      const wide = { ...(color_scheme ? { color_scheme } : {}), ...author.tokens, ...own.tokens };
      return { ...theme, tokens: wide, variants } as ThemeEntry;
    }),
  };
}

/** How many values of a section are the owner's. */
export function ownCount(
  builder: ThemeBuilder,
  others: readonly OtherValue[],
  section?: LookSection
): number {
  const tokens = Object.keys(builder.style?.tokens ?? {});
  const colors = Object.values(builder.style?.variants ?? {}).reduce(
    (total, variant) => total + Object.keys(variant?.tokens ?? {}).length,
    0
  );
  const of = (names: readonly string[]) => tokens.filter((name) => names.includes(name)).length;
  const counts = {
    colors: colors + others.length,
    type: of(LOOK_WHOLE.type),
    logo: of(LOOK_WHOLE.logo),
  };
  return section ? counts[section] : counts.colors + counts.type + counts.logo;
}

function lookPath(key: string) {
  return builtApiPath<"/api/admin/themes/library/{key}/look">(
    `/admin/themes/library/${encodeURIComponent(key)}/look`
  );
}
export async function readThemeLook(api: AdminApi, key: string): Promise<ThemeLook> {
  return unwrap(await api(lookPath(key)));
}
export async function saveThemeLook(
  api: AdminApi,
  key: string,
  own: LookSide,
  generation: number
): Promise<number> {
  const body = { own, expected_generation: generation };
  const result = unwrap(
    await api(lookPath(key), { method: "PUT" as const, body: JSON.stringify(body) })
  );
  return result.generation;
}

/** Saves the owner's values; a change of another theme meanwhile is no reason to refuse. */
export async function saveThemeLookAfresh(
  api: AdminApi,
  key: string,
  own: LookSide,
  read: Pick<ThemeLook, "own" | "generation">
): Promise<number> {
  try {
    return await saveThemeLook(api, key, own, read.generation);
  } catch (cause) {
    if (!changedElsewhere(cause)) throw cause;
    const now = await readThemeLook(api, key);
    if (!sameValue(now.own, read.own)) throw cause;
    return await saveThemeLook(api, key, own, now.generation);
  }
}
