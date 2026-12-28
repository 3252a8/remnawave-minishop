import { createThemeLibraryStore, type ThemeLibraryStore } from "./themeLibraryStore.svelte";
import type { ThemeCatalog, ThemeEntry, ThemeVariant, TokenMap } from "../appearanceOptions.js";
import { adminErrorMessage } from "../errors.js";
import { changedElsewhere } from "../themeBuilderApi";
import {
  buildAdminAppearanceFaviconPath,
  buildAdminAppearanceLogoPath,
  buildAdminThemesPath,
  type ApiClient,
} from "../../webapp/publicApi";
import { snapshotForPayload } from "./snapshotForPayload.svelte";

export type ThemesState = {
  generation: number;
  themesCatalog: ThemeCatalog;
  savedThemesCatalog: ThemeCatalog;
  themesDir: string;
  themesLoading: boolean;
  themesSaving: boolean;
};
type AdminApi = ApiClient["api"];
type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type ThemesStoreOptions = {
  api: AdminApi;
  apiBlob?: ApiClient["apiBlob"];
  onThemesSaved?: () => Promise<void> | void;
  flash: (message: string) => void;
  at: TranslateFn;
};
type SaveThemesOptions = { silent?: boolean };
type LogoUploadResult = { logoUrl: string; faviconUrl: string; persisted?: boolean };
type FaviconUploadResult = { faviconUrl: string; persisted?: boolean };
export type ThemesStore = ThemesState & {
  library: ThemeLibraryStore;
  loadThemes: () => Promise<void>;
  saveThemes: (options?: SaveThemesOptions) => Promise<boolean>;
  setCurrentTheme: (key: string) => void;
  setThemeVariant: (key: string, variant: string) => void;
  toggleAdminUse: (key: string, enabled: boolean) => void;
  uploadLogoFile: (file: File | null) => Promise<LogoUploadResult | null>;
  uploadLogoUrl: (url: string) => Promise<LogoUploadResult | null>;
  uploadFaviconFile: (file: File | null) => Promise<FaviconUploadResult | null>;
  uploadFaviconUrl: (url: string) => Promise<FaviconUploadResult | null>;
};

function cloneCatalog(catalog: unknown): ThemeCatalog {
  return JSON.parse(
    JSON.stringify(snapshotForPayload(catalog || { default_theme: "dark", themes: [] }))
  );
}

const HOME_LOGO_SCALE_STEP = 5;
const DEFAULT_THEME_KEY = "dark";
const THEME_VARIANTS = new Set(["dark", "light"]);
const DEFAULT_ADMIN_TOKEN_KEYS = new Set([
  "admin_bg",
  "admin_surface",
  "admin_surface_2",
  "admin_elev",
  "admin_border",
  "admin_border_strong",
  "admin_text",
  "admin_muted",
  "admin_dim",
  "admin_chart_stroke",
  "admin_chart_fill",
]);

function normalizeHomeLogoScale(scale: unknown): number {
  let nextScale = scale;
  if (String(nextScale ?? "").trim() === "") nextScale = 100;
  const numeric = Number(nextScale);
  if (!Number.isFinite(numeric)) return 100;
  const rounded = Math.round(numeric / HOME_LOGO_SCALE_STEP) * HOME_LOGO_SCALE_STEP;
  return Math.min(300, Math.max(50, rounded));
}

function normalizeThemeVariant(variant: unknown): ThemeVariant {
  const value = String(variant || "")
    .trim()
    .toLowerCase();
  return THEME_VARIANTS.has(value) ? (value as ThemeVariant) : "dark";
}

function normalizeLogoScaleTokens(tokens: unknown): TokenMap {
  if (!tokens || typeof tokens !== "object") return {};
  const nextTokens = { ...(tokens as TokenMap) };
  const legacyScale = nextTokens.home_logo_scale;
  const desktopScale = nextTokens.home_logo_scale_desktop ?? legacyScale;
  const mobileScale = nextTokens.home_logo_scale_mobile ?? legacyScale;
  delete nextTokens.home_logo_scale;
  delete nextTokens.home_logo_scale_desktop;
  delete nextTokens.home_logo_scale_mobile;
  // Keep an explicit 100%. It is an override when a package defaults to another
  // value, and dropping it makes a save silently restore the package value.
  if (desktopScale != null)
    nextTokens.home_logo_scale_desktop = normalizeHomeLogoScale(desktopScale);
  if (mobileScale != null) nextTokens.home_logo_scale_mobile = normalizeHomeLogoScale(mobileScale);
  return nextTokens;
}

function normalizeThemeCatalogEntry(theme: ThemeEntry): ThemeEntry {
  if (!theme) return theme;
  const stripTokens = (tokens: unknown): TokenMap => {
    if (!tokens || typeof tokens !== "object") return {};
    const nextTokens = { ...(tokens as TokenMap) };
    if (theme.key === DEFAULT_THEME_KEY) {
      for (const key of DEFAULT_ADMIN_TOKEN_KEYS) {
        delete nextTokens[key];
      }
    }
    return normalizeLogoScaleTokens(nextTokens);
  };
  const variants = theme.variants && typeof theme.variants === "object" ? theme.variants : {};
  return {
    ...theme,
    tokens: stripTokens(theme.tokens || {}),
    variants: Object.fromEntries(
      Object.entries(variants).map(([variant, tokens]) => [variant, stripTokens(tokens)])
    ) as Record<string, TokenMap>,
  };
}

function normalizeThemeCatalog(catalog: unknown): ThemeCatalog {
  const nextCatalog = cloneCatalog(catalog);
  nextCatalog.default_theme = nextCatalog.default_theme || DEFAULT_THEME_KEY;
  nextCatalog.themes = (nextCatalog.themes || []).map(normalizeThemeCatalogEntry);
  return nextCatalog;
}

function withCatalogState(state: ThemesStore, nextCatalog: ThemeCatalog): ThemesStore {
  return { ...state, themesCatalog: normalizeThemeCatalog(snapshotForPayload(nextCatalog)) };
}

function updateThemeInCatalog(
  catalog: ThemeCatalog,
  key: string,
  updater: (theme: ThemeEntry) => ThemeEntry
): ThemeCatalog {
  return {
    ...catalog,
    themes: (catalog.themes || []).map((theme) => (theme.key === key ? updater(theme) : theme)),
  };
}

export function createThemesStore({
  api,
  apiBlob,
  onThemesSaved,
  flash,
  at,
}: ThemesStoreOptions): ThemesStore {
  const state = $state<ThemesStore>({
    generation: 0,
    library: createThemeLibraryStore({
      api,
      apiBlob,
      at,
      flash,
      onChanged: refreshAfterLibraryChange,
    }),
    themesCatalog: { default_theme: "dark", themes: [] },
    savedThemesCatalog: { default_theme: "dark", themes: [] },
    themesDir: "",
    themesLoading: false,
    themesSaving: false,
    loadThemes,
    saveThemes,
    setCurrentTheme,
    setThemeVariant,
    toggleAdminUse,
    uploadLogoFile,
    uploadLogoUrl,
    uploadFaviconFile,
    uploadFaviconUrl,
  });

  function updateState(updater: (snapshot: ThemesStore) => ThemesStore): void {
    const next = updater(state);
    if (next === state) return;
    Object.assign(state, next);
  }

  async function loadThemes(): Promise<void> {
    updateState((s) => ({ ...s, themesLoading: true }));
    try {
      const data = await api(buildAdminThemesPath());
      if (data?.ok) {
        const catalog = normalizeThemeCatalog(data.catalog);
        updateState((s) => ({
          ...s,
          generation: data.generation || 0,
          themesCatalog: catalog,
          savedThemesCatalog: cloneCatalog(catalog),
          themesDir: String(data.themes_dir || ""),
        }));
      } else {
        flash(adminErrorMessage(data, at, at("load_failed", {}, "Failed to load data")));
      }
    } finally {
      updateState((s) => ({ ...s, themesLoading: false }));
    }
  }

  async function refreshAfterLibraryChange(): Promise<void> {
    await loadThemes();
    if (typeof onThemesSaved === "function") await onThemesSaved();
  }

  async function saveThemes(options: SaveThemesOptions = {}): Promise<boolean> {
    const silent = Boolean(options.silent);
    const catalog = normalizeThemeCatalog(snapshotForPayload(state.themesCatalog));
    updateState((s) => ({ ...s, themesCatalog: catalog, themesSaving: true }));
    try {
      const data = await api(buildAdminThemesPath(), {
        method: "PUT",
        body: JSON.stringify({ catalog, expected_generation: state.generation }),
      });
      if (data?.ok) {
        const savedCatalog = normalizeThemeCatalog(data.catalog);
        updateState((s) => ({
          ...s,
          generation: data.generation || 0,
          themesCatalog: savedCatalog,
          savedThemesCatalog: cloneCatalog(savedCatalog),
          themesDir: String(data.themes_dir || s.themesDir),
        }));
        state.library.syncGeneration(data.generation || 0);
        if (!silent) flash(at("themes_saved", {}, "Themes saved"));
        if (typeof onThemesSaved === "function") await onThemesSaved();
        return true;
      }
      await saveRefused(data);
      return false;
    } catch (cause) {
      await saveRefused(cause);
      return false;
    } finally {
      updateState((s) => ({ ...s, themesSaving: false }));
    }
  }

  /** The step did not happen: the next one must not carry it along to the server. */
  async function saveRefused(cause: unknown): Promise<void> {
    updateState((s) => ({
      ...s,
      themesCatalog: cloneCatalog(s.savedThemesCatalog),
    }));
    flash(adminErrorMessage(cause, at, at("themes_save_failed", {}, "Failed to save themes")));
    if (changedElsewhere(cause)) await state.library.refresh();
  }

  type LogoAnswer = Awaited<ReturnType<typeof sendLogo>>;
  type FaviconAnswer = Awaited<ReturnType<typeof sendFavicon>>;
  const sendLogo = (body: FormData | string) =>
    api(buildAdminAppearanceLogoPath(), { method: "POST", body });
  const sendFavicon = (body: FormData | string) =>
    api(buildAdminAppearanceFaviconPath(), { method: "POST", body });
  const fileBody = (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return body;
  };

  /** An upload of the logo or the icon: a refusal or a lost connection is said, not thrown. */
  async function uploaded<Answer extends { ok?: boolean }, Result>(
    send: () => Promise<Answer>,
    words: { done: string; failed: string },
    read: (answer: Answer & { ok: true }) => Result
  ): Promise<Result | null> {
    updateState((s) => ({ ...s, themesSaving: true }));
    try {
      const data = await send();
      if (!data?.ok) throw data;
      flash(words.done);
      return read(data as Answer & { ok: true });
    } catch (cause) {
      flash(adminErrorMessage(cause, at, words.failed));
      return null;
    } finally {
      updateState((s) => ({ ...s, themesSaving: false }));
    }
  }

  function uploadLogo(body: FormData | string): Promise<LogoUploadResult | null> {
    return uploaded(
      () => sendLogo(body),
      {
        done: at("appearance_logo_uploaded_pending", {}, "Logo uploaded and applied."),
        failed: at("appearance_logo_upload_failed", {}, "Failed to upload logo"),
      },
      (data: LogoAnswer & { ok: true }) => ({
        logoUrl: String(data.logo_url || ""),
        faviconUrl: String(data.favicon_url || ""),
        persisted: data.persisted,
      })
    );
  }
  function uploadFavicon(body: FormData | string): Promise<FaviconUploadResult | null> {
    return uploaded(
      () => sendFavicon(body),
      {
        done: at("appearance_favicon_uploaded_pending", {}, "Favicon uploaded and applied."),
        failed: at("appearance_favicon_upload_failed", {}, "Failed to upload favicon"),
      },
      (data: FaviconAnswer & { ok: true }) => ({
        faviconUrl: String(data.favicon_url || ""),
        persisted: data.persisted,
      })
    );
  }
  async function uploadLogoFile(file: File | null): Promise<LogoUploadResult | null> {
    return file ? uploadLogo(fileBody(file)) : null;
  }
  async function uploadLogoUrl(url: string): Promise<LogoUploadResult | null> {
    const sourceUrl = String(url || "").trim();
    return sourceUrl ? uploadLogo(JSON.stringify({ url: sourceUrl })) : null;
  }
  async function uploadFaviconFile(file: File | null): Promise<FaviconUploadResult | null> {
    return file ? uploadFavicon(fileBody(file)) : null;
  }
  async function uploadFaviconUrl(url: string): Promise<FaviconUploadResult | null> {
    const sourceUrl = String(url || "").trim();
    return sourceUrl ? uploadFavicon(JSON.stringify({ url: sourceUrl })) : null;
  }

  function setCurrentTheme(key: string): void {
    updateState((s) =>
      withCatalogState(s, {
        ...s.themesCatalog,
        default_theme: key,
        themes: (s.themesCatalog.themes || []).map((theme) => ({
          ...theme,
          default: theme.key === key,
        })),
      })
    );
  }

  function setThemeVariant(key: string, variant: string): void {
    const nextVariant = normalizeThemeVariant(variant);
    updateState((s) =>
      withCatalogState(
        s,
        updateThemeInCatalog(s.themesCatalog, key, (theme) => ({
          ...theme,
          active_variant: nextVariant,
        }))
      )
    );
  }

  function toggleAdminUse(key: string, enabled: boolean): void {
    updateState((s) =>
      withCatalogState(s, {
        ...s.themesCatalog,
        themes: (s.themesCatalog.themes || []).map((theme) =>
          theme.key === key ? { ...theme, use_in_admin: Boolean(enabled) } : theme
        ),
      })
    );
  }

  return state;
}
