// Pure theme-derivation slice extracted from App.svelte (T2 decompose-then-type).
// Mirrors the former theme reactive blocks 1:1 so behaviour is identical; the
// shell binds the returned view and re-runs computeThemeView when its inputs change.
import {
  findThemeEntry,
  materializeThemeEntry,
  materializeThemesCatalog,
  resolveEffectiveThemeKey,
  themeBaseCssHref,
  themeCssHref,
  themeEntryToInlineStyle,
  themeHomeElementVisibility,
  themeReferralBonusFolded,
  themeReferralBonusListMode,
  themeRootClass,
} from "./themeStyle";
import type { HomeElementVisibility, ReferralBonusListMode } from "./themeStyle";
import { resolveThemePreference, THEME_PREFERENCE_DEFAULT } from "./themePreference.js";
import { themeHomeLayout, type ThemeHomeLayout } from "./homeLayout";
import { themeScreenLayout, type ThemeScreenLayout } from "./screenLayout";
import { navFormats, themeNavLayout } from "$lib/theme/nav";
import { backgroundFigures } from "$lib/theme/background";
import { hiddenPluginBlocks, type HiddenPluginBlocks } from "$lib/theme/pluginBlocks";
import {
  activeFalls,
  effectAttributes,
  FALL_STYLE_SHEET,
  themeEffects,
  type ActiveFall,
} from "$lib/theme/effects";
import { activeSignals, appearanceState } from "./appearanceSignals.svelte";
import type { ThemeNav } from "./navItems";
import {
  themeLookStyleSheets,
  themeShellAttributes,
  themeStyleChoice,
  type HomeSubscriptionView,
  type ThemeLookStyleSheet,
} from "../theme/looks";

type ThemeData = Record<string, unknown>;
type ThemeTokens = ThemeData & {
  color_scheme?: string;
  bg?: string;
};
type ThemeEntry =
  | (ThemeData & {
      key?: string;
      use_in_admin?: unknown;
      tokens?: ThemeTokens | null;
    })
  | null;

export interface ThemeView {
  themesCatalog: ThemeData;
  userThemeModeEnabled: boolean;
  resolvedThemeKey: string;
  /** Key currently forced through `?theme_preview=` (empty when not previewing). */
  previewThemeKey: string;
  effectiveThemeEntry: ThemeEntry;
  shellStyle: string;
  shellToneClass: string;
  shellThemeClass: string;
  shellThemeCssHref: string | null;
  /** The sheet a theme of the older format brought into the editor (core.base). */
  shellThemeBaseCssHref: string;
  /** `data-look-*`, `data-density`, … of a theme built from settings; empty otherwise. */
  shellLookAttributes: Record<string, string>;
  /** Looks of the theme drawn by a style sheet of their own (`lookStyleSheetHref`). */
  shellLookStyleSheets: ThemeLookStyleSheet[];
  /** The style sheet of the effect drawn now, or "": it never holds the shell back. */
  shellEffectSheet: typeof FALL_STYLE_SHEET | "";
  /** The effects drawn now, each on a layer of its own (webapp/FallLayers.svelte). */
  shellEffects: ActiveFall[];
  /** The glass figures of the background (webapp/BackgroundFigures.svelte). */
  shellFigures: string[];
  toastTheme: "dark" | "light";
  referralBonusListMode: ReferralBonusListMode;
  /** The list of tariffs of «Bonuses» folded under the row of conditions. */
  referralBonusFolded: boolean;
  homeElementVisibility: HomeElementVisibility;
  /** The home screen of a theme built from settings; `null` for the core's own. */
  homeLayout: ThemeHomeLayout | null;
  /** The order of «Bonuses» and of «Settings» a theme gives. */
  screenLayout: ThemeScreenLayout;
  /** The blocks of plugins the theme hides on each screen. */
  hiddenPlugins: HiddenPluginBlocks;
  /** The menu: its formats and the order of its items. */
  nav: ThemeNav;
  /** The view of the subscription block the theme chose; "" leaves it to the shop. */
  homeSubscriptionView: HomeSubscriptionView | "";
}

export interface ThemeViewInput {
  themePreviewDraft: ThemeData | null;
  themePreviewKey: string | null;
  /**
   * The scheme the theme editor's preview shows (the one being edited): the previewed
   * theme is drawn in it, whatever scheme the theme opens in.
   */
  themePreviewVariant?: string | null;
  data: ThemeData | null;
  user: ThemeData;
  screen: string;
  cfgThemesCatalog: ThemeData | null | undefined;
  primaryColor: string | undefined;
  themePreference?: string | null;
  systemColorScheme?: string | null;
  userThemeModeEnabled?: boolean | null;
}

export function computeThemeView({
  themePreviewDraft,
  themePreviewKey,
  themePreviewVariant = null,
  data,
  user,
  screen,
  cfgThemesCatalog,
  primaryColor,
  themePreference = THEME_PREFERENCE_DEFAULT,
  systemColorScheme = "",
  userThemeModeEnabled = true,
}: ThemeViewInput): ThemeView {
  const previewThemeAllowed = Boolean(data?.user && user?.is_admin && themePreviewKey);
  const rawThemesCatalog = (previewThemeAllowed ? themePreviewDraft?.catalog : null) ||
    data?.themes_catalog ||
    cfgThemesCatalog || { default_theme: "dark", themes: [] };
  const themesCatalog = materializeThemesCatalog(rawThemesCatalog);
  const previewThemeEntry: ThemeEntry = previewThemeAllowed
    ? themePreviewKey === "light"
      ? materializeThemeEntry(findThemeEntry(themesCatalog, "dark"), "light") ||
        findThemeEntry(themesCatalog, "light")
      : themePreviewVariant
        ? materializeThemeEntry(findThemeEntry(themesCatalog, themePreviewKey), themePreviewVariant)
        : findThemeEntry(themesCatalog, themePreviewKey)
    : null;
  const userTheme = userThemeModeEnabled
    ? resolveThemePreference({
        catalog: themesCatalog,
        preference: themePreference,
        systemScheme: systemColorScheme,
      })
    : { key: "", variant: "" };
  const userThemeSource = userTheme.key ? findThemeEntry(themesCatalog, userTheme.key) : null;
  const userThemeEntry: ThemeEntry = userThemeSource
    ? materializeThemeEntry(userThemeSource, userTheme.variant || null)
    : null;
  const resolvedThemeKey =
    previewThemeEntry?.key || userThemeEntry?.key || resolveEffectiveThemeKey(themesCatalog);
  const activeThemeEntry: ThemeEntry =
    previewThemeEntry || userThemeEntry || findThemeEntry(themesCatalog, resolvedThemeKey);
  // The admin of a theme that is not for it: «Default», in the colours the shop gave it before
  // the theme editor (`admin_theme`, the theme they became).
  const adminOwnEntry: ThemeEntry =
    findThemeEntry(themesCatalog, themesCatalog.admin_theme) ||
    findThemeEntry(themesCatalog, "dark");
  const adminFallbackTheme = adminOwnEntry
    ? resolveThemePreference({
        catalog: { ...themesCatalog, default_theme: adminOwnEntry.key },
        preference: themePreference,
        systemScheme: systemColorScheme,
      })
    : { key: "", variant: "" };
  const adminFallbackEntry = materializeThemeEntry(
    adminOwnEntry,
    adminFallbackTheme.variant || null
  );
  const effectiveThemeEntry: ThemeEntry =
    screen === "admin" && activeThemeEntry?.use_in_admin === false
      ? adminFallbackEntry || activeThemeEntry
      : activeThemeEntry;
  const tokens = (effectiveThemeEntry?.tokens as ThemeTokens | undefined) || {};
  const colorScheme = tokens.color_scheme === "light" ? "light" : "dark";
  // The theme's effects drawn now (never over the admin panel).
  const falls =
    screen === "admin"
      ? []
      : activeFalls(themeEffects(effectiveThemeEntry), appearanceState.today, activeSignals());
  const fall = falls[0] ?? null;
  return {
    themesCatalog,
    userThemeModeEnabled: Boolean(userThemeModeEnabled),
    resolvedThemeKey,
    previewThemeKey: previewThemeEntry?.key || "",
    effectiveThemeEntry,
    shellStyle: themeEntryToInlineStyle(effectiveThemeEntry, primaryColor),
    shellToneClass: colorScheme === "light" ? "theme-light" : "theme-dark",
    shellThemeClass: themeRootClass(effectiveThemeEntry),
    shellThemeCssHref: themeCssHref(effectiveThemeEntry),
    shellThemeBaseCssHref: themeBaseCssHref(effectiveThemeEntry),
    shellLookAttributes: {
      ...themeShellAttributes(effectiveThemeEntry),
      ...effectAttributes(fall),
    },
    shellEffectSheet: fall ? FALL_STYLE_SHEET : "",
    shellEffects: falls,
    shellFigures: backgroundFigures(effectiveThemeEntry),
    shellLookStyleSheets: themeLookStyleSheets(effectiveThemeEntry),
    toastTheme: colorScheme,
    referralBonusListMode: themeReferralBonusListMode(tokens),
    referralBonusFolded: themeReferralBonusFolded(tokens),
    homeElementVisibility: themeHomeElementVisibility(tokens),
    homeLayout: themeHomeLayout(effectiveThemeEntry),
    screenLayout: themeScreenLayout(effectiveThemeEntry),
    hiddenPlugins: hiddenPluginBlocks((effectiveThemeEntry?.layout as ThemeData)?.plugins),
    nav: {
      layout: themeNavLayout(effectiveThemeEntry),
      formats: navFormats(themeStyleChoice(effectiveThemeEntry)),
    },
    homeSubscriptionView: themeStyleChoice(effectiveThemeEntry).home_view || "",
  };
}
