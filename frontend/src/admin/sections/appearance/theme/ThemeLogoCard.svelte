<script lang="ts">
  import { getSettingsStore, getThemesStore } from "$lib/admin/context";
  import { shownSetting } from "$lib/admin/shownSetting";
  import { glassView } from "$lib/appearance/art/glass";
  import { builtinGlassName } from "$lib/appearance/art/pictures";
  import { announceShopLogo } from "$lib/webapp/shopLogo.svelte";
  import { keyValue, setKey } from "$lib/builder/edits";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { ThemeEntry } from "$lib/admin/appearanceOptions";
  import type { Translate } from "$lib/webapp/types";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { FileInput, Input } from "$components/ui/index.js";
  import { Images } from "$components/ui/icons.js";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import MediaLibraryDialog from "../media/MediaLibraryDialog.svelte";
  import type { MediaPlace } from "../media/media";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";
  import { previewCatalog, themeHomeUrl } from "$lib/admin/themeEditor";
  import { logoLimit, type LogoMode, type LogoSizes } from "$lib/webapp/logoEditor";
  import { writeThemePreviewDraft } from "$lib/webapp/themeStyle";
  import ThemeLogoBounds from "./ThemeLogoBounds.svelte";

  // The logo in the theme editor: its picture is the shop's — one for every
  // theme, the tab's icon and the app's — and is saved at once; its size on a phone and
  // on a computer is the theme's (the tokens home_logo_*, in percent of the core's), set
  // by the sliders or by the handles on the home screen itself (ThemeLogoBounds.svelte).
  let {
    at,
    builder,
    pictures,
    third,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    /** The media library: a picture of it may become the logo, the logo is shown in it. */
    pictures: CheckoutPictures;
    /**
     * A theme of somebody else's («Colours and logo»): its own sizes, the way back to them
     * and the shop's catalogue with it as it is being changed.
     */
    third?: {
      tokens: Record<string, unknown>;
      reset: string;
      catalog: (builder: ThemeBuilder) => { default_theme: string; themes: ThemeEntry[] };
    };
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  const settings = getSettingsStore();
  const themes = getThemesStore();
  const ACCEPT = ".png,.jpg,.jpeg,.webp,.svg,image/png,image/jpeg,image/webp,image/svg+xml";

  const setting = (key: string) => shownSetting(settings, key);
  const logoUrl = $derived(String(setting("WEBAPP_LOGO_URL") || ""));
  const faviconUrl = $derived(String(setting("WEBAPP_FAVICON_URL") || ""));
  const ownFavicon = $derived(
    ["1", "true", "yes", "on"].includes(String(setting("WEBAPP_FAVICON_USE_CUSTOM")).toLowerCase())
  );
  let nonce = $state(0);
  let logoSource = $state("");
  let faviconSource = $state("");
  let busy = $state(false);
  const fresh = (url: string) =>
    url && nonce && !url.startsWith("data:")
      ? `${url}${url.includes("?") ? "&" : "?"}v=${nonce}`
      : url;

  /** Values the upload saved: shown as they are; not saved, they are saved now. */
  async function saved(values: Record<string, unknown>, persisted: boolean | undefined) {
    for (const [key, value] of Object.entries(values)) {
      if (persisted === false) settings.markDirty(key, value);
      else settings.setFieldValue(key, value);
    }
    if (persisted === false) await settings.saveSettings(undefined, { only: Object.keys(values) });
    nonce = Date.now();
  }
  async function uploadLogo(source: File | string) {
    busy = true;
    try {
      const uploaded =
        typeof source === "string"
          ? await themes.uploadLogoUrl(source)
          : await themes.uploadLogoFile(source);
      if (!uploaded?.logoUrl) return;
      logoSource = "";
      await saved(
        {
          WEBAPP_LOGO_URL: uploaded.logoUrl,
          ...(uploaded.faviconUrl ? { WEBAPP_LOGO_FAVICON_URL: uploaded.faviconUrl } : {}),
        },
        uploaded.persisted
      );
      announceShopLogo(uploaded.logoUrl);
    } finally {
      busy = false;
    }
  }
  // A picture of the media library becomes the logo, or the icon of the tab, as an upload of
  // its file would: both keep their own store, addresses and sizes.
  let library = $state(false);
  let target = $state<"logo" | "icon">("logo");
  function openLibrary(to: "logo" | "icon") {
    target = to;
    library = true;
  }
  let failed = $state<"" | "logo" | "icon">("");
  const place = $derived<MediaPlace>({
    title: at(target === "icon" ? "theme_builder_logo_favicon" : "theme_builder_logo"),
    tabs: ["uploaded", "figures", "objects"],
    reasons: { pictures: at(target === "icon" ? "media_off_favicon" : "media_off_logo") },
    logo: target !== "icon",
  });
  async function fromLibrary(url: string, to: "logo" | "icon") {
    if (!url || (to === "logo" && url === logoUrl)) return;
    failed = "";
    // A glass figure is a file with a clear background; one file serves every screen.
    const glass = builtinGlassName(url);
    const view = glass && glassView(glass, { tone: "dark" });
    const source = view ? view.large : url;
    try {
      const answer = await fetch(source, { credentials: "same-origin" });
      if (!answer.ok) throw new Error(String(answer.status));
      const blob = await answer.blob();
      const file = new File([blob], source.split("/").pop()?.split("?")[0] || to, {
        type: blob.type,
      });
      await (to === "logo" ? uploadLogo(file) : uploadFavicon(file));
    } catch {
      failed = to;
    }
  }
  async function uploadFavicon(source: File | string) {
    busy = true;
    try {
      const uploaded =
        typeof source === "string"
          ? await themes.uploadFaviconUrl(source)
          : await themes.uploadFaviconFile(source);
      if (!uploaded?.faviconUrl) return;
      faviconSource = "";
      await saved(
        { WEBAPP_FAVICON_URL: uploaded.faviconUrl, WEBAPP_FAVICON_USE_CUSTOM: true },
        uploaded.persisted
      );
    } finally {
      busy = false;
    }
  }
  async function setOwnFavicon(on: boolean) {
    settings.markDirty("WEBAPP_FAVICON_USE_CUSTOM", on);
    await settings.saveSettings(undefined, { only: ["WEBAPP_FAVICON_USE_CUSTOM"] });
  }

  // The size: 50–300 % of the core's logo, the built-in theme's own without a value.
  const SIZES = [
    ["mobile", "scale"],
    ["mobile", "width"],
    ["desktop", "scale"],
    ["desktop", "width"],
  ] as const;
  type Axis = "scale" | "width";
  const tokenOf = (mode: LogoMode, axis: Axis) => `home_logo_${axis}_${mode}`;
  const base = $derived(
    themes.themesCatalog.themes?.find((theme) => theme.key === (builder.based_on || "dark"))
  );
  function percent(...values: unknown[]): number {
    const found = values.map(Number).find((value) => Number.isFinite(value) && value > 0);
    return found ?? 100;
  }
  /** What stands without a value of the theme: the base's; the width follows the height. */
  function inherited(from: ThemeBuilder, mode: LogoMode, axis: Axis): number {
    const own = third?.tokens ?? base?.tokens;
    if (axis === "width") return percent(own?.[tokenOf(mode, axis)], sizeOf(from, mode, "scale"));
    return percent(own?.[tokenOf(mode, axis)], own?.home_logo_scale);
  }
  function sizeOf(from: ThemeBuilder, mode: LogoMode, axis: Axis): number {
    const value = keyValue(from, `style.tokens.${tokenOf(mode, axis)}`);
    return percent(value, inherited(from, mode, axis));
  }
  function withSize(from: ThemeBuilder, mode: LogoMode, axis: Axis, value: number): ThemeBuilder {
    const size = logoLimit(value);
    const same = size === inherited(from, mode, axis);
    return setKey(from, `style.tokens.${tokenOf(mode, axis)}`, same ? undefined : size);
  }
  function stops(current: number) {
    const values = [50, 75, 100, 125, 150, 200, 250, 300];
    if (!values.includes(current)) values.push(current);
    return values
      .sort((a, b) => a - b)
      .map((value) => ({ value: String(value), label: `${value}%` }));
  }

  const boundsOf = (mode: LogoMode) => ({
    height: logoLimit(sizeOf(builder, mode, "scale")),
    width: logoLimit(sizeOf(builder, mode, "width")),
  });
  function applyBounds(sizes: LogoSizes) {
    let next = builder;
    for (const mode of ["mobile", "desktop"] as const) {
      next = withSize(next, mode, "scale", sizes[mode].height);
      next = withSize(next, mode, "width", sizes[mode].width);
    }
    onchange(next);
  }
  /** The draft of the theme for the tab of the home screen, as «Preview» keeps one. */
  function prepareBounds(): string {
    if (third) {
      const catalog = third.catalog(builder);
      writeThemePreviewDraft(catalog, catalog.default_theme);
      return themeHomeUrl(window.location, catalog.default_theme);
    }
    const key = "logo-draft";
    writeThemePreviewDraft(previewCatalog(themes.themesCatalog.themes || [], key, builder), key);
    return themeHomeUrl(window.location, key);
  }
</script>

<section
  class="cb-card cb-rows"
  data-section="logo"
  data-settings-anchor="settings-field:WEBAPP_LOGO_FAVICON_URL"
>
  <h3>{at("theme_builder_logo")}</h3>
  <div
    class="cb-card-body theme-logo-picture"
    data-settings-anchor="settings-field:WEBAPP_LOGO_URL"
  >
    {#if logoUrl}<img src={fresh(logoUrl)} alt={at("theme_builder_logo_current")} />{/if}
    <FileInput
      accept={ACCEPT}
      buttonLabel={at("theme_builder_logo_upload")}
      emptyLabel={at("theme_builder_logo_upload_hint")}
      disabled={busy}
      data-logo-upload
      onchange={(event) => {
        const file = event.currentTarget.files?.[0];
        event.currentTarget.value = "";
        if (file) void uploadLogo(file);
      }}
    />
    <AdminButton size="sm" disabled={busy} data-logo-library onclick={() => openLibrary("logo")}
      ><Images size={14} />{at("media_open")}</AdminButton
    >
    {#if failed === "logo"}<p class="cb-note is-error" role="alert">
        {at("media_logo_failed")}
      </p>{/if}
    <div class="theme-logo-url">
      <Input
        value={logoSource}
        placeholder="https://…"
        aria-label={at("theme_builder_logo_url")}
        oninput={(event) => (logoSource = event.currentTarget.value)}
      />
      <AdminButton
        size="sm"
        disabled={busy || !logoSource.trim()}
        onclick={() => void uploadLogo(logoSource.trim())}
        >{at("theme_builder_logo_url_load")}</AdminButton
      >
    </div>
    <p class="cb-note">{at("theme_builder_logo_shop_hint")}</p>
  </div>
  <MediaLibraryDialog
    {at}
    {pictures}
    {place}
    value={target === "icon" ? "" : logoUrl}
    open={library}
    logo={target === "icon" ? "" : logoUrl}
    onchoose={(url) => void fromLibrary(url, target)}
    onclose={() => (library = false)}
  />
  {#each SIZES as [mode, axis] (mode + axis)}
    <BuilderSettingRow
      label={at(`theme_builder_logo_${axis}_${mode}`)}
      reset={third && keyValue(builder, `style.tokens.${tokenOf(mode, axis)}`) !== undefined
        ? {
            label: third.reset,
            onclick: () => onchange(setKey(builder, `style.tokens.${tokenOf(mode, axis)}`, "")),
          }
        : undefined}
    >
      <BuilderStepSlider
        label={at(`theme_builder_logo_${axis}_${mode}`)}
        value={String(sizeOf(builder, mode, axis))}
        items={stops(sizeOf(builder, mode, axis))}
        onchange={(value) => onchange(withSize(builder, mode, axis, Number(value)))}
      />
    </BuilderSettingRow>
  {/each}
  <div class="cb-card-body theme-logo-bounds">
    <ThemeLogoBounds
      {at}
      prepare={prepareBounds}
      sizes={{ mobile: boundsOf("mobile"), desktop: boundsOf("desktop") }}
      onapply={applyBounds}
    />
    <p class="cb-note">{at("theme_builder_logo_bounds_hint")}</p>
  </div>
  <BuilderSettingRow
    settingKey="WEBAPP_FAVICON_USE_CUSTOM"
    label={at("theme_builder_logo_favicon")}
    hint={at("theme_builder_logo_favicon_hint")}
    checked={ownFavicon}
    onchange={(on) => void setOwnFavicon(on)}
  />
  {#if ownFavicon}
    <div
      class="cb-card-body theme-logo-picture"
      data-favicon
      data-settings-anchor="settings-field:WEBAPP_FAVICON_URL"
    >
      {#if faviconUrl}<img src={fresh(faviconUrl)} alt={at("theme_builder_logo_favicon")} />{/if}
      <FileInput
        accept={ACCEPT}
        buttonLabel={at("theme_builder_logo_favicon_upload")}
        emptyLabel={at("theme_builder_logo_upload_hint")}
        disabled={busy}
        onchange={(event) => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) void uploadFavicon(file);
        }}
      />
      <AdminButton size="sm" disabled={busy} data-icon-library onclick={() => openLibrary("icon")}
        ><Images size={14} />{at("media_open")}</AdminButton
      >
      {#if failed === "icon"}<p class="cb-note is-error" role="alert">
          {at("media_favicon_failed")}
        </p>{/if}
      <div class="theme-logo-url">
        <Input
          value={faviconSource}
          placeholder="https://…"
          aria-label={at("theme_builder_logo_favicon_url")}
          oninput={(event) => (faviconSource = event.currentTarget.value)}
        />
        <AdminButton
          size="sm"
          disabled={busy || !faviconSource.trim()}
          onclick={() => void uploadFavicon(faviconSource.trim())}
          >{at("theme_builder_logo_url_load")}</AdminButton
        >
      </div>
    </div>
  {/if}
</section>

<style>
  .theme-logo-picture,
  .theme-logo-bounds {
    display: grid;
    gap: 8px;
    justify-items: start;
  }
  .theme-logo-picture > :global(*) {
    justify-self: stretch;
  }
  /* The grid's own gap parts a word from what it is about. */
  .theme-logo-picture > .cb-note,
  .theme-logo-bounds > .cb-note {
    margin-top: 0;
  }
  .theme-logo-picture > img {
    justify-self: start;
  }
  .theme-logo-picture img {
    max-width: 160px;
    max-height: 64px;
    object-fit: contain;
    border-radius: 6px;
    background: color-mix(in srgb, var(--admin-text) 6%, transparent);
    padding: 6px;
  }
  .theme-logo-url {
    display: flex;
    gap: 8px;
    min-width: 0;
  }
  .theme-logo-url :global(input) {
    flex: 1;
    min-width: 0;
  }
</style>
