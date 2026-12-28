<script lang="ts">
  import { getSettingsStore, getThemesStore } from "$lib/admin/context";
  import { AdminEmptyState } from "$components/patterns/admin/index.js";
  import { onMount } from "svelte";
  import { captureThemePreview } from "$lib/admin/captureThemePreview";
  import { localizedThemeName, writeThemePreviewDraft } from "$lib/webapp/themeStyle";
  import { DEFAULT_THEME_KEY } from "$lib/admin/appearanceOptions";
  import type { ThemeCatalog, ThemeEntry } from "$lib/admin/appearanceOptions";
  import "./AppearanceSection.css";
  import AppearanceLibrary from "./appearance/AppearanceLibrary.svelte";
  import HomeBannersPanel from "./appearance/HomeBannersPanel.svelte";
  import CheckoutLayoutsPanel from "./appearance/checkout/CheckoutLayoutsPanel.svelte";
  import type { SettingsSavedPayload } from "$lib/admin/stores/settingsStore";

  // «Appearance»: the settings and the logo, the library of themes, the checkout
  // templates and the banners, each group with its own actions. A setting of the look
  // has one place — the theme editor («Customize» on a card).
  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  let {
    at,
    currentLang = "ru",
    onSettingsSaved = () => {},
  }: {
    at: TranslateFn;
    currentLang?: string;
    onSettingsSaved?: (payload: SettingsSavedPayload) => void | Promise<void>;
  } = $props();

  const settingsStore = getSettingsStore();
  const themesStore = getThemesStore();

  const themesCatalog: ThemeCatalog = $derived(themesStore.themesCatalog);
  // A save reloads both lists; the section stays on screen meanwhile, or an open
  // checkout template editor would close and lose its changes.
  const firstLoad = $derived(
    (themesStore.themesLoading && !themesCatalog.themes?.length) ||
      (settingsStore.settingsLoading && !settingsStore.settingsSections.length)
  );
  const visibleThemes: ThemeEntry[] = $derived(
    (themesCatalog.themes || []).filter((theme) => !theme.hidden && !theme.variant_alias_for)
  );

  function themeTitle(theme: ThemeEntry): string {
    return localizedThemeName(theme, currentLang) || "—";
  }

  function clonePreviewCatalog(catalog: ThemeCatalog = themesCatalog): ThemeCatalog {
    return JSON.parse(JSON.stringify(catalog || { default_theme: DEFAULT_THEME_KEY, themes: [] }));
  }

  function themePreviewUrl(themeKey: string): string {
    const url = new URL(window.location.href);
    const docsRuntimeIndex = url.pathname.indexOf("/demo/runtime");
    if (docsRuntimeIndex >= 0) {
      url.pathname = `${url.pathname.slice(0, docsRuntimeIndex)}/demo/runtime/app/`;
    } else {
      const adminPathIndex = url.pathname.lastIndexOf("/admin");
      const basePath = adminPathIndex >= 0 ? url.pathname.slice(0, adminPathIndex) : "";
      url.pathname = `${basePath}/home`;
    }
    url.searchParams.set("theme_preview", themeKey);
    url.searchParams.delete("screen");
    url.searchParams.delete("admin_section");
    url.hash = "";
    return url.toString();
  }

  function previewTheme(event: MouseEvent, theme: ThemeEntry): void {
    event.stopPropagation();
    writeThemePreviewDraft(clonePreviewCatalog(), theme.key);
    window.open(themePreviewUrl(theme.key), "_blank", "noopener");
  }

  async function captureTheme(theme: ThemeEntry): Promise<void> {
    writeThemePreviewDraft(clonePreviewCatalog(), theme.key);
    const image = await captureThemePreview(themePreviewUrl(theme.key));
    await themesStore.library.uploadPreview(theme.key, image);
  }

  onMount(() => {
    themesStore.loadThemes();
    // The logo of the theme editor and the checkout templates read the shop's settings.
    settingsStore.loadSettings();
  });
</script>

{#if firstLoad}
  <AdminEmptyState>{at("loading", {}, "Loading…")}</AdminEmptyState>
{:else}
  <AppearanceLibrary
    {currentLang}
    {at}
    themes={visibleThemes}
    {themeTitle}
    saving={themesStore.themesSaving}
    onpreview={previewTheme}
    oncapture={captureTheme}
    {onSettingsSaved}
  />
  <CheckoutLayoutsPanel {at} {currentLang} {onSettingsSaved} />
  <HomeBannersPanel
    {at}
    {currentLang}
    homeUrl={() => themePreviewUrl(themesCatalog.default_theme || DEFAULT_THEME_KEY)}
  />
{/if}
