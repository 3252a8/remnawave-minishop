/**
 * The theme entry `builder.json` gives, as the server compiles it
 * (`backend/config/theme_packages/builder.py` `compiled_fields`,
 * `builder_revisions.py` `compiled_theme`): the corners and the parts of the
 * subscription block become tokens, the rest `looks`; over the entry of the
 * built-in base, the settings win. The editor's live preview and the demo use it;
 * `builderCompile.test.ts` keeps it in step with the server's tests.
 */
import {
  BUILDER_HOME_SUBSCRIPTION_PARTS,
  type HomeSubscriptionPart,
  type ThemeBuilder,
} from "./builder";
import { COMPOSED_SCREENS } from "./screensComposition";
import { screenLayoutFields } from "./screensBuilder";
import { readsOnMainButton, shopAccentInk } from "./ink";
import { navLayout, navLooks, navTokens } from "./nav";
import { styleFiles, styleLooks, styleTokens } from "./style";
import { backgroundFields } from "./background";
import { pluginsLayout } from "./pluginBlocks";
import { effectsEntries } from "./effects";
import { homeLayoutFields, homeSubscriptionView } from "./homeComposition";
import { SPACING_NAMES } from "./composition";

/** The step of the spacing inside the blocks as the shell's density (`INNER_DENSITY`). */
export const INNER_DENSITY = { 3: "compact", 4: "regular", 5: "relaxed" } as const;

type Entry = Record<string, unknown>;

/**
 * What the colours give the sheets besides the tokens: the text of the main button, and the
 * accent for the captions of Windows 95 and ASCII. A theme that names one keeps its own:
 * `initial`, as the move of a shop's settings writes it, leaves the look as it was.
 */
export const BUTTON_TEXT = "--theme-button-text";
export const OWN_ACCENT = "--theme-accent";

/** The token that shows or hides each part of the subscription block. */
export const HOME_SUBSCRIPTION_TOKENS: Record<HomeSubscriptionPart, string> = {
  period: "home_subscription_period_visibility",
  tariff_name: "home_tariff_name_visibility",
  end: "home_subscription_end_visibility",
  regular_traffic: "home_regular_traffic_visibility",
  premium_traffic: "home_premium_traffic_visibility",
  change_tariff: "home_change_tariff_visibility",
  balance: "home_balance_visibility",
  auto_renew: "home_auto_renew_visibility",
};

/** The languages the admin is written in: the one name is written for each. */
const NAME_LANGUAGES = ["ru", "en"] as const;

function record(value: unknown): Entry {
  return value && typeof value === "object" && !Array.isArray(value) ? { ...(value as Entry) } : {};
}

/** The arrangement of the screens (`layout` of the entry), as `screen_layout()` gives it. */
export function compiledLayout(builder: ThemeBuilder): Entry | undefined {
  const cabinet = builder.screens?.cabinet;
  const layout: Entry = {};
  const home = compiledHomeLayout(builder);
  if (home) layout.home = home;
  for (const screen of COMPOSED_SCREENS) {
    const own = screenLayoutFields(cabinet, screen);
    if (own) layout[screen] = own;
  }
  const nav = navLayout(cabinet?.nav);
  if (nav) layout.nav = nav;
  const plugins = pluginsLayout(cabinet?.plugins);
  if (plugins) layout.plugins = plugins;
  // The common spacing reaches every screen without its own (`with_common_spacing()`).
  const common = commonSpacing(builder);
  if (Object.keys(common).length)
    for (const screen of ["home", ...COMPOSED_SCREENS]) {
      const entry = record(layout[screen]);
      entry.spacing = { ...common, ...record(entry.spacing) };
      layout[screen] = entry;
    }
  return Object.keys(layout).length ? layout : undefined;
}

/** The common spacing in pixels: `style.spacing` without its step inside the blocks. */
function commonSpacing(builder: ThemeBuilder): Entry {
  const spacing = builder.style?.spacing || {};
  return Object.fromEntries(
    SPACING_NAMES.filter((name) => typeof spacing[name] === "number").map((name) => [
      name,
      spacing[name],
    ])
  );
}

function compiledHomeLayout(builder: ThemeBuilder): Entry | undefined {
  return homeLayoutFields(builder.screens?.cabinet?.home);
}

export function compiledBuilderFields(builder: ThemeBuilder): {
  tokens: Entry;
  variants?: Record<string, Entry>;
  looks: Record<string, string>;
  layout?: Entry;
  background_media?: Entry;
  effects?: Entry[];
  font_files?: Entry;
  icon_files?: Entry;
} {
  const style = builder.style || {};
  const looks: Record<string, string> = {};
  for (const [name, value] of Object.entries(style.looks || {})) if (value) looks[name] = value;
  if (style.spacing?.inner !== undefined) looks.density = INNER_DENSITY[style.spacing.inner];
  if (style.motion) looks.motion = style.motion;
  if (style.haptics) looks.haptics = style.haptics;
  if (style.animate_values) looks.animate_values = style.animate_values;
  Object.assign(looks, styleLooks(style));
  const cabinet = builder.screens?.cabinet;
  Object.assign(looks, navLooks(cabinet?.nav));
  const dialogs = cabinet?.dialogs;
  if (dialogs?.place) looks.dialog_place = dialogs.place;
  if (dialogs?.dim !== undefined) looks.dialog_dim = "own";
  if (dialogs?.blur !== undefined) looks.dialog_blur = "own";
  if (dialogs?.toasts) looks.toast_place = dialogs.toasts;
  const homeView = homeSubscriptionView(cabinet?.home);
  if (homeView) looks.home_view = homeView;
  const tokens: Entry = { ...(style.tokens || {}) };
  Object.assign(tokens, styleTokens(style), navTokens(cabinet?.nav));
  // The core writes on the main button of the light scheme in white, Windows 95 in both: the
  // text over the accent the theme names takes its place, on the button as it is, where it
  // reads. A theme moved from the older format, or that is a base itself, has the button of
  // its own sheet.
  const inked = <T extends object>(bag: T): T => {
    const ink = (bag as Entry).accent_contrast;
    const accent = (bag as Entry).accent || style.tokens?.accent;
    return ink &&
      !(BUTTON_TEXT in bag) &&
      builder.based_on &&
      !builder.migrated_css &&
      readsOnMainButton(ink, accent, builder.based_on)
      ? { ...bag, [BUTTON_TEXT]: ink }
      : bag;
  };
  Object.assign(tokens, inked(tokens));
  if (dialogs?.dim !== undefined) tokens["--theme-dialog-dim"] = `${dialogs.dim}%`;
  if (dialogs?.blur !== undefined) tokens["--theme-dialog-blur"] = `${dialogs.blur}px`;
  const show = cabinet?.home?.subscription?.show || {};
  for (const part of BUILDER_HOME_SUBSCRIPTION_PARTS)
    if (show[part]) tokens[HOME_SUBSCRIPTION_TOKENS[part]] = show[part];
  if (cabinet?.bonuses?.bonus_list) tokens.referral_bonus_list = cabinet.bonuses.bonus_list;
  if (typeof cabinet?.bonuses?.folded === "boolean")
    tokens.referral_bonus_fold = cabinet.bonuses.folded ? "folded" : "open";
  const out: ReturnType<typeof compiledBuilderFields> = { tokens, looks };
  const layout = compiledLayout(builder);
  if (layout) out.layout = layout;
  const variants = Object.entries(style.variants || {});
  if (variants.length)
    out.variants = Object.fromEntries(
      variants.map(([name, value]) => [name, inked({ ...value?.tokens })])
    );
  const background = backgroundFields(style.background, style.material?.kind);
  Object.assign(out.looks, background.looks);
  Object.assign(out.tokens, background.tokens);
  if (background.background_media) out.background_media = background.background_media;
  const effects = effectsEntries(builder.effects);
  if (effects.length) out.effects = effects;
  Object.assign(out, styleFiles(style));
  return out;
}

/** The bases whose sheet draws the main button and the captions in a colour of its own. */
const WHOLE_BASES = ["windows95", "ascii"];

/**
 * The text over an accent of the theme's own. The base's was made for its own accent: where
 * it does not read on the new one, and the theme names none, the better of dark and white
 * takes its place in that scheme. Windows 95 and ASCII take the accent for their main
 * button and captions too (`--theme-accent`), with this text over it.
 */
function inkOverOwnAccent(entry: Entry, builder: ThemeBuilder): void {
  const { tokens: shared, variants: own } = builder.style || {};
  if (!builder.based_on || builder.migrated_css) return;
  const tokens = record(entry.tokens);
  const variants = record(entry.variants);
  const opens = openingScheme(builder, entry);
  for (const name of Object.keys(variants) as ("dark" | "light")[]) {
    const bag = record(variants[name]);
    // An accent set for the scheme the theme opens in is the other's too, unless the base
    // gives that one its own. Said here, it stays whichever scheme the shop opens it in later.
    const named = own?.[name]?.tokens?.accent || shared?.accent;
    const accent = named || (bag.accent ? "" : own?.[opens as "dark" | "light"]?.tokens?.accent);
    if (!accent) {
      // The other scheme's alone (`withSchemeTokens`): this one keeps what it had.
      if (Object.values(own || {}).some((item) => item?.tokens?.accent))
        variants[name] = { ...bag, [OWN_ACCENT]: "initial" };
      continue;
    }
    if (!named) bag.accent = accent;
    const chosen = own?.[name]?.tokens?.accent_contrast || shared?.accent_contrast;
    const base = chosen || bag.accent_contrast || tokens.accent_contrast;
    const ink = chosen ? "" : shopAccentInk(accent, base);
    if (ink) bag.accent_contrast = ink;
    if (WHOLE_BASES.includes(builder.based_on) && !(OWN_ACCENT in { ...tokens, ...bag }))
      Object.assign(bag, { [OWN_ACCENT]: accent, [BUTTON_TEXT]: ink || base });
    variants[name] = bag;
  }
  if (Object.keys(variants).length) entry.variants = variants;
}

/**
 * The scheme a theme of the editor opens in by its settings: its own, else its base's as the
 * core has it, whichever scheme the shop opens the built-in theme in (`active_variant`).
 */
export function openingScheme(builder: ThemeBuilder, base: unknown): string {
  const { tokens, active_variant } = record(base);
  return String(builder.style?.scheme || record(tokens).color_scheme || active_variant || "dark");
}

/** The theme entry of a theme made in the editor: its base with the settings over it. */
export function builderThemeEntry(key: string, builder: ThemeBuilder, base: unknown): Entry {
  const entry = JSON.parse(JSON.stringify(record(base))) as Entry;
  for (const field of [
    "css_file",
    "base_css_file",
    "assets_version",
    "hidden",
    "variant_alias_for",
    "css_variables",
    "css_variables_by_variant",
  ])
    delete entry[field];
  const fields = compiledBuilderFields(builder);
  entry.tokens = { ...record(entry.tokens), ...fields.tokens };
  // The layers, weakest first: the base, its scheme, the theme, the theme's scheme. A
  // token the theme sets for both schemes is no longer the base scheme's.
  const variants = Object.fromEntries(
    Object.entries(record(entry.variants)).map(([name, tokens]) => [
      name,
      Object.fromEntries(
        Object.entries(record(tokens)).filter(([token]) => !Object.hasOwn(fields.tokens, token))
      ),
    ])
  );
  for (const [name, changed] of Object.entries(fields.variants || {}))
    variants[name] = { ...record(variants[name]), ...changed };
  // A colour one scheme changes and the other leaves to the theme is said in the other: the
  // cabinet lays a scheme over the one the shop opens the theme in («Open in …»).
  const named = Object.values(variants).flatMap((tokens) => Object.keys(tokens));
  const left = Object.entries(fields.tokens).filter(([token]) => named.includes(token));
  for (const name of Object.keys(variants))
    variants[name] = { ...Object.fromEntries(left), ...variants[name] };
  if (Object.keys(variants).length) entry.variants = variants;
  inkOverOwnAccent(entry, builder);
  entry.looks = { ...record(entry.looks), ...fields.looks };
  if (fields.layout) entry.layout = fields.layout;
  else delete entry.layout;
  for (const key of ["background_media", "effects", "font_files", "icon_files"] as const)
    if (fields[key]) entry[key] = fields[key];
    else delete entry[key];
  const name = builder.name || key;
  entry.names = Object.fromEntries(NAME_LANGUAGES.map((language) => [language, name]));
  Object.assign(entry, { key, enabled: true, default: false });
  // An accent of the theme's own: the shop's main colour no longer replaces it.
  const style = builder.style || {};
  const tokenSets = [style.tokens, style.variants?.light?.tokens, style.variants?.dark?.tokens];
  if (tokenSets.some((tokens) => tokens && "accent" in tokens)) entry.use_primary_accent = false;
  if (builder.custom_css) entry.css_file = "style.css";
  if (builder.migrated_css) entry.base_css_file = "migrated.css";
  entry.active_variant = openingScheme(builder, base);
  const only = onlyScheme(builder);
  if (only) {
    // One scheme: the other one of the base goes, so the cabinet offers no choice.
    entry.variants = { [only]: record(record(entry.variants)[only]) };
    entry.active_variant = only;
  }
  return entry;
}

/** The one scheme of a theme that has one (`style.schemes`), else "". */
export function onlyScheme(builder: ThemeBuilder): "light" | "dark" | "" {
  const schemes = builder.style?.schemes;
  return schemes?.length === 1 ? schemes[0] : "";
}
