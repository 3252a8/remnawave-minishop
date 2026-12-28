/** Maps JSON theme token keys to CSS custom properties used by the Mini App shell. */

import { THEME_CSS_LAYERS_QUERY } from "../theme/layers";
import { backgroundMediaStyle } from "$lib/theme/background";
import { DEMO_SHEET_PREFIX, demoThemeSheetHref } from "./demoThemeSheets";
import { THEME_FONTS, type ThemeFontId } from "$lib/theme/styleSettings";
import { themeFontFaces, themeIconStyle } from "$lib/theme/style";
import { shopAccentInk } from "$lib/theme/ink";
import { themeStyleChoice } from "$lib/theme/looks";

type ThemeTokens = Record<string, unknown>;

export interface ThemeEntry extends Record<string, unknown> {
  key?: string;
  tokens?: ThemeTokens | null;
  variants?: Record<string, ThemeTokens | null> | null;
  active_variant?: string | null;
  css_file?: string | null;
  /** The sheet a theme of the older format brought into the editor, served in core.base. */
  base_css_file?: string | null;
  names?: Record<string, string> | null;
  assets_version?: unknown;
}

export interface ThemesCatalog extends Record<string, unknown> {
  default_theme?: string;
  themes?: ThemeEntry[];
}

interface ThemePreviewDraft extends Record<string, unknown> {
  preview_key?: unknown;
  catalog?: unknown;
  expires_at?: unknown;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function asRecord(value: unknown): Record<string, unknown> {
  return isRecord(value) ? value : {};
}

function asThemeEntries(value: unknown): ThemeEntry[] {
  return Array.isArray(value) ? value.filter(isRecord) : [];
}

const TOKEN_TO_CSS_VAR: Record<string, string> = {
  accent: "--accent",
  bg: "--bg",
  panel: "--panel",
  panel_2: "--panel-2",
  panel_3: "--panel-3",
  border: "--border",
  border_strong: "--border-strong",
  text: "--text",
  muted: "--muted",
  dim: "--dim",
  separator: "--separator",
  danger: "--danger",
  danger_text: "--danger-text",
  danger_soft: "--danger-soft",
  danger_border: "--danger-border",
  success: "--success",
  success_text: "--success-text",
  success_soft: "--success-soft",
  success_border: "--success-border",
  warning: "--warning",
  warning_text: "--warning-text",
  warning_soft: "--warning-soft",
  warning_border: "--warning-border",
  info: "--info",
  info_text: "--info-text",
  info_soft: "--info-soft",
  info_border: "--info-border",
  blue: "--blue",
  radius: "--radius",
  accent_contrast: "--accent-contrast",
  surface_sheen: "--surface-sheen",
  surface_sheen_soft: "--surface-sheen-soft",
  surface_hover: "--surface-hover",
  surface_muted: "--surface-muted",
  surface_subtle: "--surface-subtle",
  surface_subtle_border: "--surface-subtle-border",
  overlay_scrim: "--overlay-scrim",
  nav_bg: "--nav-bg",
  rail_bg: "--rail-bg",
  shadow_soft: "--shadow-soft",
  shadow_strong: "--shadow-strong",
  shadow_popover: "--shadow-popover",
  inset_highlight: "--inset-highlight",
  font_sans: "--font-sans",
  font_logo: "--font-logo",
  font_mono: "--font-mono",
  transparency: "--theme-transparency",
  home_logo_width_mobile: "--home-logo-width-mobile",
  home_logo_width_desktop: "--home-logo-width-desktop",
  home_logo_scale: "--home-logo-scale",
  home_logo_scale_desktop: "--home-logo-scale-desktop",
  home_logo_scale_mobile: "--home-logo-scale-mobile",
  admin_bg: "--admin-bg",
  admin_surface: "--admin-surface",
  admin_surface_2: "--admin-surface-2",
  admin_elev: "--admin-elev",
  admin_border: "--admin-border",
  admin_border_strong: "--admin-border-strong",
  admin_text: "--admin-text",
  admin_muted: "--admin-muted",
  admin_dim: "--admin-dim",
  admin_chart_stroke: "--admin-chart-stroke",
  admin_chart_fill: "--admin-chart-fill",
};

const ADMIN_TOKEN_FALLBACKS: Record<string, string> = {
  admin_bg: "bg",
  admin_surface: "panel",
  admin_surface_2: "panel_2",
  admin_elev: "panel_3",
  admin_border: "border",
  admin_border_strong: "border_strong",
  admin_text: "text",
  admin_muted: "muted",
  admin_dim: "dim",
};

const LOGO_SCALE_TOKEN_KEYS = new Set([
  "home_logo_width_mobile",
  "home_logo_width_desktop",
  "home_logo_scale",
  "home_logo_scale_desktop",
  "home_logo_scale_mobile",
]);
// Tokens whose value is plain text that has to reach CSS as a quoted string,
// so `content: var(--separator)` keeps working. Unlike the other tokens an
// empty string is meaningful: it removes the rendered separator.
const CSS_STRING_TOKEN_KEYS = new Set(["separator"]);
const PERCENTAGE_TOKEN_KEYS = new Set(["transparency"]);
const THEME_VARIANTS = new Set(["dark", "light"]);
const GOOGLE_FONT_LINK_ID = "webapp-theme-google-fonts";

/** How the Mini App renders the referral bonus list. */
/** plain and collapsed leave the tariffs closed; expanded opens them; list shows all at once. */
export type ReferralBonusListMode = "plain" | "collapsed" | "expanded" | "list";

/** Generic visibility policy shared by configurable Home screen elements. */
export type ThemeElementVisibilityMode = "auto" | "hidden" | "visible";
export const HOME_ELEMENT_VISIBILITY_TOKEN_BY_KEY = {
  subscriptionPeriod: "home_subscription_period_visibility",
  tariffName: "home_tariff_name_visibility",
  subscriptionEnd: "home_subscription_end_visibility",
  regularTraffic: "home_regular_traffic_visibility",
  premiumTraffic: "home_premium_traffic_visibility",
  changeTariff: "home_change_tariff_visibility",
  balance: "home_balance_visibility",
  autoRenew: "home_auto_renew_visibility",
} as const;
export type HomeElementKey = keyof typeof HOME_ELEMENT_VISIBILITY_TOKEN_BY_KEY;
export type HomeElementVisibility = Record<HomeElementKey, ThemeElementVisibilityMode>;

const THEME_ELEMENT_VISIBILITY_MODES = new Set<string>(["auto", "hidden", "visible"]);
export const DEFAULT_HOME_ELEMENT_VISIBILITY: HomeElementVisibility = Object.freeze({
  subscriptionPeriod: "auto",
  tariffName: "auto",
  subscriptionEnd: "auto",
  regularTraffic: "auto",
  premiumTraffic: "auto",
  changeTariff: "auto",
  balance: "auto",
  autoRenew: "auto",
});

const REFERRAL_BONUS_LIST_MODES = new Set<string>(["plain", "collapsed", "expanded", "list"]);
const SYSTEM_FONT_FAMILIES = new Set([
  "-apple-system",
  "blinkmacsystemfont",
  "system-ui",
  "ui-sans-serif",
  "ui-monospace",
  "sfmono-regular",
  "segoe ui",
  "arial",
  "helvetica",
  "sans-serif",
  "serif",
  "monospace",
  "consolas",
  "menlo",
  "monaco",
  "var(--font-mono)",
]);
const GOOGLE_FONT_SINGLE_WEIGHT_FAMILIES = new Set(["press start 2p"]);

export const THEME_PREVIEW_STORAGE_KEY = "rw_webapp_theme_preview_v1";
export const THEME_PREVIEW_TTL_MS = 10 * 60 * 1000;

/**
 * The theme can expand individual tariff details. The appearance setting
 * controls the disclosure around the entire list independently.
 */
/** «Bonuses»: the list of tariffs folded under the row of conditions, as the core does. */
export function themeReferralBonusFolded(tokens: ThemeTokens | null | undefined): boolean {
  return asRecord(tokens).referral_bonus_fold !== "open";
}

export function themeReferralBonusListMode(
  tokens: ThemeTokens | null | undefined
): ReferralBonusListMode {
  const value = String(asRecord(tokens).referral_bonus_list || "")
    .trim()
    .toLowerCase();
  return REFERRAL_BONUS_LIST_MODES.has(value) ? (value as ReferralBonusListMode) : "plain";
}

function themeElementVisibilityMode(value: unknown): ThemeElementVisibilityMode {
  const normalized = String(value || "")
    .trim()
    .toLowerCase();
  return THEME_ELEMENT_VISIBILITY_MODES.has(normalized)
    ? (normalized as ThemeElementVisibilityMode)
    : "auto";
}

/** Resolve every configurable Home element from one uniform theme-token policy. */
export function themeHomeElementVisibility(
  tokens: ThemeTokens | null | undefined
): HomeElementVisibility {
  const source = asRecord(tokens);
  return Object.fromEntries(
    Object.entries(HOME_ELEMENT_VISIBILITY_TOKEN_BY_KEY).map(([key, token]) => [
      key,
      themeElementVisibilityMode(source[token]),
    ])
  ) as HomeElementVisibility;
}

/**
 * Apply a theme visibility mode without bypassing backend capabilities.
 * `visible` can override a presentation heuristic, while `available` still
 * prevents an action or data block from appearing when it cannot work.
 */
export function themeHomeElementIsVisible(
  mode: ThemeElementVisibilityMode,
  autoVisible: boolean,
  available: boolean = autoVisible
): boolean {
  if (mode === "hidden") return false;
  if (mode === "visible") return available;
  return autoVisible;
}

function hasControlCharacter(value: string): boolean {
  for (const char of value) {
    const code = char.codePointAt(0) ?? 0;
    if (code < 0x20 || code === 0x7f) return true;
  }
  return false;
}

export function themeTokensToInlineStyle(
  tokens: ThemeTokens | null | undefined,
  primaryFallback: string | undefined = "#00fe7a",
  options: { fallbackAccent?: boolean } = {}
): string {
  const t = asRecord(tokens);
  const parts: string[] = [];
  const useFallbackAccent = options.fallbackAccent !== false;
  const accent = t.accent || (useFallbackAccent ? primaryFallback || "#00fe7a" : "");
  if (accent) parts.push(`--accent:${accent}`);
  for (const [key, cssVar] of Object.entries(TOKEN_TO_CSS_VAR)) {
    if (key === "accent") continue;
    let value = t[key];
    if (CSS_STRING_TOKEN_KEYS.has(key)) {
      if (typeof value === "string" && !hasControlCharacter(value)) {
        parts.push(`${cssVar}:${JSON.stringify(value)}`);
      }
      continue;
    }
    if ((value === undefined || value === null || value === "") && ADMIN_TOKEN_FALLBACKS[key]) {
      value = t[ADMIN_TOKEN_FALLBACKS[key]];
    }
    if (value === undefined || value === null || value === "") continue;
    if (LOGO_SCALE_TOKEN_KEYS.has(key)) {
      const scale = Number(value);
      if (!Number.isFinite(scale) || scale <= 0) continue;
      parts.push(`${cssVar}:${scale / 100}`);
      continue;
    }
    if (PERCENTAGE_TOKEN_KEYS.has(key)) {
      const percentage = Number(value);
      if (!Number.isFinite(percentage)) continue;
      parts.push(`${cssVar}:${Math.min(100, Math.max(0, percentage)) / 100}`);
      continue;
    }
    parts.push(`${cssVar}:${String(value)}`);
  }
  for (const [key, value] of Object.entries(t)) {
    if (key.startsWith("--") && value !== undefined && value !== null && value !== "") {
      parts.push(`${key}:${String(value)}`);
    }
  }
  return parts.join(";");
}

export function findThemeEntry(
  themesCatalog: ThemesCatalog | null | undefined,
  key: unknown
): ThemeEntry | null {
  const themes = asThemeEntries(themesCatalog?.themes);
  const normalizedKey = String(key || "");
  return themes.find((entry) => entry && entry.key === normalizedKey) || null;
}

function normalizeThemeVariant(variant: unknown): string {
  const value = String(variant || "")
    .trim()
    .toLowerCase();
  return THEME_VARIANTS.has(value) ? value : "";
}

export function resolveThemeEntryTokens(
  theme: ThemeEntry | null | undefined,
  variant: string | null = null
): ThemeTokens {
  const base = asRecord(theme?.tokens);
  const activeVariant =
    normalizeThemeVariant(variant) ||
    normalizeThemeVariant(theme?.active_variant) ||
    normalizeThemeVariant(base.color_scheme);
  const variants = asRecord(theme?.variants);
  const own = variants[activeVariant];
  if (!activeVariant || !isRecord(own)) return { ...base };
  // The tokens come with the values of the scheme the theme opens in. A colour of the admin
  // set for that scheme alone is not the other's: the cabinet's colour of its own is.
  const others = Object.keys(variants).filter((name) => name !== activeVariant);
  const kept = Object.entries(base).flatMap(([name, value]) => {
    const foreign =
      name.startsWith("admin_") &&
      !(name in own) &&
      others.some((other) => asRecord(variants[other])[name] === value);
    if (!foreign) return [[name, value]];
    // The chart has no colour of the cabinet to take: it goes back to its own, over the value
    // the first frame has set.
    return name in ADMIN_TOKEN_FALLBACKS ? [] : [[name, "initial"]];
  });
  return { ...Object.fromEntries(kept), ...own };
}

export function materializeThemeEntry(
  theme: unknown,
  variant: string | null = null
): ThemeEntry | null {
  if (!isRecord(theme)) return null;
  const tokens = resolveThemeEntryTokens(theme, variant);
  const activeVariant =
    normalizeThemeVariant(variant) ||
    normalizeThemeVariant(theme.active_variant) ||
    normalizeThemeVariant(tokens.color_scheme) ||
    "";
  return {
    ...theme,
    active_variant: String(activeVariant || theme.active_variant || ""),
    tokens,
  };
}

/**
 * What a scheme of a theme drawn from settings leaves to the whole theme, said in it, as
 * `theme_scheme_tokens` of the server says it: below a scheme lies over the tokens of the one
 * the theme opens in. The server's answer has it already and comes out as it is; the theme
 * the editor previews comes from its settings (`builderThemeEntry`).
 */
function withSchemeTokens(theme: ThemeEntry): ThemeEntry {
  const whole = asRecord(theme.tokens);
  const variants = asRecord(theme.variants);
  const opens =
    normalizeThemeVariant(theme.active_variant) || normalizeThemeVariant(whole.color_scheme);
  const first = variants[opens];
  if (!isRecord(first)) return theme;
  const settings =
    Object.keys(asRecord(theme.looks)).some((name) => name !== "home_view") ||
    Object.values(variants).some((own) =>
      ["--theme-accent", "--theme-button-text"].some((name) => name in asRecord(own))
    );
  if (!settings) return theme;
  const named = Object.fromEntries(
    Object.keys(first).flatMap((name) => {
      if (name in whole) return whole[name] === first[name] ? [] : [[name, whole[name]]];
      // The admin's colours are left out below, for the cabinet's.
      return name.startsWith("admin_") ? [] : [[name, null]];
    })
  );
  return {
    ...theme,
    variants: Object.fromEntries(
      Object.entries(variants).map(([name, own]) => [
        name,
        name === opens ? own : { ...named, ...asRecord(own) },
      ])
    ) as ThemeEntry["variants"],
  };
}

export function materializeThemesCatalog(catalog: unknown): ThemesCatalog {
  const source = asRecord(catalog);
  return {
    ...source,
    default_theme: String(source.default_theme || "dark"),
    themes: asThemeEntries(source.themes)
      .map((theme) => materializeThemeEntry(withSchemeTokens(theme)))
      .filter((theme): theme is ThemeEntry => Boolean(theme)),
  };
}

export function resolveEffectiveThemeKey(themesCatalog: ThemesCatalog | null | undefined): string {
  const themes = asThemeEntries(themesCatalog?.themes);
  const byKey = (k: string) => themes.find((entry) => entry.key === k);
  const def = themesCatalog?.default_theme || themes[0]?.key || "dark";
  return byKey(def) ? def : themes[0]?.key || "dark";
}

export function themePresetClass(tokens: ThemeTokens | null | undefined): string {
  const preset = String(tokens?.style_preset || "")
    .trim()
    .toLowerCase();
  if (!preset || preset === "none") return "";
  if (preset === "win95" || preset === "windows95") return "theme-preset-win95";
  return "";
}

export function themeVariantClass(theme: ThemeEntry | null | undefined): string {
  const variant = String(theme?.active_variant || theme?.tokens?.color_scheme || "")
    .trim()
    .toLowerCase();
  return variant === "light" || variant === "dark" ? `theme-variant-${variant}` : "";
}

export function themeKeyClass(key: unknown): string {
  const safe = String(key || "")
    .trim()
    .toLowerCase()
    .replace(/[^A-Za-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return safe ? `theme-key-${safe}` : "";
}

export function themeCssClass(cssFile: unknown): string {
  const filename = String(cssFile || "")
    .replace(/\\/g, "/")
    .split("/")
    .filter(Boolean)
    .pop();
  const slug = String(filename || "")
    .replace(/\.css$/i, "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return slug ? `theme-css-${slug}` : "";
}

export function themeRootClass(theme: ThemeEntry | null | undefined): string {
  return [
    themeKeyClass(theme?.key),
    themeVariantClass(theme),
    // Also the sheet a theme of the older format brought into the editor.
    themeCssClass(theme?.css_file || theme?.base_css_file),
    themePresetClass(theme?.tokens),
  ]
    .filter(Boolean)
    .join(" ");
}

/** The themes the core comes with. */
const BUILT_IN_THEMES = new Set(["dark", "light", "windows95", "ascii"]);

/**
 * The text over the shop's main colour in a theme built from settings, whose fills are of
 * the accent itself. The built-in themes and the ones without settings (a shop's «Compact
 * home» is a mark on them) keep the core's own, whatever colour the shop has.
 */
function shopInk(theme: ThemeEntry | null | undefined, primary: string | undefined): string {
  if (theme?.use_primary_accent === false || BUILT_IN_THEMES.has(theme?.key ?? "")) return "";
  if (!Object.keys(asRecord(theme?.looks)).some((name) => name !== "home_view")) return "";
  const tokens = asRecord(theme?.tokens);
  // The owner chose the text over the accent: it stays.
  if (tokens["--theme-button-text"]) return "";
  const ink = shopAccentInk(tokens.accent || primary, tokens.accent_contrast);
  return ink && `--accent-contrast:${ink}`;
}

export function themeEntryToInlineStyle(
  theme: ThemeEntry | null | undefined,
  primaryFallback: string | undefined = "#00fe7a"
): string {
  const materialized = materializeThemeEntry(theme);
  // A file theme can supply a different accent per variant in its stylesheet, and so do
  // the looks of Windows 95 and ASCII. Never shadow it with the shop's fallback when the
  // author opted out.
  const ownSheet =
    materialized?.css_file ||
    ["win95", "ascii"].includes(String((materialized?.looks as ThemeTokens | null)?.surface));
  const style = themeTokensToInlineStyle(materialized?.tokens, primaryFallback, {
    fallbackAccent: !ownSheet || materialized?.use_primary_accent !== false,
  });
  const ink = shopInk(materialized, primaryFallback);
  // The background's pictures of the media library: as the first frame sets them.
  const media = backgroundMediaStyle(theme);
  // The masks of the menu's own icons (style.icons.set).
  const icons = themeIconStyle(theme);
  return [style, ink, media, icons].filter(Boolean).join(";");
}

function stripQuotes(value: unknown): string {
  return String(value || "")
    .trim()
    .replace(/^["']|["']$/g, "")
    .trim();
}

export function firstFontFamily(fontStack: unknown): string {
  const first = String(fontStack || "")
    .split(",")
    .map(stripQuotes)
    .find(Boolean);
  return first || "";
}

function shouldLoadGoogleFont(family: unknown): boolean {
  const normalized = String(family || "")
    .trim()
    .toLowerCase();
  return Boolean(
    normalized &&
    !normalized.startsWith("var(") &&
    !normalized.startsWith("ui-") &&
    !SYSTEM_FONT_FAMILIES.has(normalized)
  );
}

export function googleFontFamiliesFromTokens(tokens: ThemeTokens | null | undefined): string[] {
  const families = [
    firstFontFamily(tokens?.font_sans),
    firstFontFamily(tokens?.font_logo),
    firstFontFamily(tokens?.font_mono),
  ].filter(shouldLoadGoogleFont);
  return Array.from(new Set(families));
}

/** The Google families of the fonts a theme chose by roles (`styleSettings.ts` THEME_FONTS). */
export function themeRoleFontFamilies(theme: unknown): string[] {
  const choice: Record<string, string> = themeStyleChoice(theme);
  const out: string[] = [];
  for (const role of ["font_ui", "font_display", "font_button", "font_menu"]) {
    const id = choice[role];
    if (id && Object.hasOwn(THEME_FONTS, id)) out.push(THEME_FONTS[id as ThemeFontId].google);
  }
  return out;
}

export function googleFontsHrefForTheme(theme: ThemeEntry | null | undefined): string {
  const materialized = materializeThemeEntry(theme);
  const families = [
    ...new Set([
      ...googleFontFamiliesFromTokens(materialized?.tokens),
      ...themeRoleFontFamilies(materialized),
    ]),
  ];
  if (!families.length) return "";
  const query = families
    .map((family) => {
      const encodedFamily = encodeURIComponent(family).replace(/%20/g, "+");
      const normalizedFamily = String(family || "")
        .trim()
        .toLowerCase();
      if (GOOGLE_FONT_SINGLE_WEIGHT_FAMILIES.has(normalizedFamily)) {
        return `family=${encodedFamily}`;
      }
      return `family=${encodedFamily}:wght@400;500;600;700;800`;
    })
    .join("&");
  return `https://fonts.googleapis.com/css2?${query}&display=swap`;
}

const FONT_FACES_STYLE_ID = "webapp-theme-font-files";

/** The `@font-face` of the theme's own fonts by role, kept in one `<style>` of the head. */
export function syncThemeFontFiles(theme: ThemeEntry | null | undefined): void {
  if (typeof document === "undefined") return;
  const css = themeFontFaces(theme);
  let style = document.getElementById(FONT_FACES_STYLE_ID);
  if (!css) {
    style?.remove();
    return;
  }
  if (!style) {
    style = document.createElement("style");
    style.id = FONT_FACES_STYLE_ID;
    document.head.appendChild(style);
  }
  if (style.textContent !== css) style.textContent = css;
}

export function syncThemeGoogleFonts(theme: ThemeEntry | null | undefined): void {
  if (typeof document === "undefined") return;
  const href = googleFontsHrefForTheme(theme);
  let link = document.getElementById(GOOGLE_FONT_LINK_ID);
  if (!href) {
    link?.remove();
    return;
  }
  if (!link) {
    link = document.createElement("link");
    link.id = GOOGLE_FONT_LINK_ID;
    link.setAttribute("rel", "stylesheet");
    document.head.appendChild(link);
  }
  if (link.getAttribute("href") !== href) {
    link.setAttribute("href", href);
  }
}

export function readThemePreviewDraft(previewKey = ""): ThemePreviewDraft | null {
  if (typeof window === "undefined" || !previewKey) return null;
  try {
    const requestedKey = String(previewKey || "").trim();
    const raw = window.localStorage?.getItem(THEME_PREVIEW_STORAGE_KEY);
    if (!raw) return null;
    const parsed = asRecord(JSON.parse(raw));
    if (!Object.keys(parsed).length) return null;
    const storedKey = String(parsed.preview_key || "").trim();
    if (storedKey && requestedKey && storedKey !== requestedKey) return null;
    if (Number(parsed.expires_at || 0) < Date.now()) {
      window.localStorage?.removeItem(THEME_PREVIEW_STORAGE_KEY);
      return null;
    }
    if (!parsed.catalog || typeof parsed.catalog !== "object") return null;
    return parsed;
  } catch {
    return null;
  }
}

export function writeThemePreviewDraft(catalog: unknown, previewKey = ""): void {
  if (typeof window === "undefined" || !catalog) return;
  try {
    window.localStorage?.setItem(
      THEME_PREVIEW_STORAGE_KEY,
      JSON.stringify({
        preview_key: previewKey || "",
        catalog,
        expires_at: Date.now() + THEME_PREVIEW_TTL_MS,
      })
    );
  } catch {
    // Preview is best-effort; opening the persisted theme should still work.
  }
}

function encodeThemeCssPath(path: unknown): string {
  return String(path || "")
    .replace(/\\/g, "/")
    .split("/")
    .filter(Boolean)
    .map(encodeURIComponent)
    .join("/");
}

function themeAssetsVersion(theme: ThemeEntry | null | undefined): string {
  const version = Number(theme?.assets_version || 0);
  return Number.isFinite(version) && version > 0 ? String(Math.floor(version)) : "";
}

/**
 * The address of the sheet a theme of the older format brought into the editor
 * (`base_css_file`, `migrated.css`): the server serves it in core.base, under the
 * editor's parameters.
 */
export function themeBaseCssHref(theme: ThemeEntry | null | undefined): string {
  const kept = String((theme as { base_css_url?: unknown } | null | undefined)?.base_css_url || "");
  if (kept.startsWith(DEMO_SHEET_PREFIX)) return demoThemeSheetHref(kept);
  return theme?.base_css_file ? themeCssHref(theme, "base_css_file") : "";
}

export function themeCssHref(
  theme: ThemeEntry | null | undefined,
  field: "css_file" | "base_css_file" = "css_file"
): string {
  // The demo keeps an installed package's sheet in its own storage (demoThemeSheets.ts);
  // the server never gives such a name.
  const kept = String((theme as { css_url?: unknown } | null | undefined)?.css_url || "");
  if (field === "css_file" && kept.startsWith(DEMO_SHEET_PREFIX)) return demoThemeSheetHref(kept);
  const cssFile = String(theme?.[field] || "").trim();
  if (!cssFile) return "";
  if (/^(?:https?:)?\/\//i.test(cssFile) || cssFile.startsWith("data:")) return "";
  const version = themeAssetsVersion(theme);
  if (cssFile.startsWith("/")) {
    if (!version) return cssFile;
    return `${cssFile}${cssFile.includes("?") ? "&" : "?"}v=${encodeURIComponent(version)}`;
  }
  const normalizedCssFile = cssFile.replace(/\\/g, "/").split("/").filter(Boolean).join("/");
  const key = String(theme?.key || "")
    .trim()
    .replace(/[^A-Za-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  const themedPath =
    key && normalizedCssFile.split("/")[0] !== key
      ? `${key}/${normalizedCssFile}`
      : normalizedCssFile;
  const encoded = encodeThemeCssPath(themedPath);
  if (!encoded) return "";
  const href = `/webapp-theme-css/${encoded}`;
  // The server serves the sheet in its cascade layer; the marker keeps copies
  // cached before that apart. Same address as the server's first frame.
  return version
    ? `${href}?v=${encodeURIComponent(version)}&${THEME_CSS_LAYERS_QUERY}`
    : `${href}?${THEME_CSS_LAYERS_QUERY}`;
}

export function localizedThemeName(theme: ThemeEntry | null | undefined, lang = "en"): string {
  const names = theme?.names || {};
  const key = String(lang || "")
    .trim()
    .toLowerCase();
  const base = key.split("-")[0];
  return names[key] || names[base] || names.en || theme?.key || "";
}
