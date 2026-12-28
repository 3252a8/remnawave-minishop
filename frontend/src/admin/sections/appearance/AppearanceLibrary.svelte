<script lang="ts">
  import { onMount, tick } from "svelte";
  import { getAdminApi, getThemesStore } from "$lib/admin/context";
  import { adminLoadErrorMessage } from "$lib/admin/errors";
  import { changedElsewhere, createBuilderThemeAfresh } from "$lib/admin/themeBuilderApi";
  import { copiedName } from "$lib/builder/draft";
  import { BUILDER_NAME_LIMIT, type BuilderBase } from "$lib/theme/builder";
  import { lazyScreen } from "$lib/webapp/lazyScreen.svelte";
  import ThemeCreateDialog from "./theme/ThemeCreateDialog.svelte";
  import { CHECKOUT_EDITOR_SETTING_KEYS } from "$lib/admin/checkoutStoreSettings.svelte";
  import {
    clearSettingsSearchTarget,
    focusSettingsBlock,
    focusSettingsSearchTarget,
    settingsSearchTargetKey,
  } from "$lib/admin/settingsSearchTarget";
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminListToolbar,
  } from "$components/patterns/admin/index.js";
  import { Button, Checkbox, Dialog, FileInput, Input } from "$components/ui/index.js";
  import {
    Check,
    ExternalLink,
    Eye,
    FileText,
    Megaphone,
    Palette,
    Plus,
    Settings,
    ShoppingCart,
    Sliders,
    Download,
    RefreshCw,
  } from "$components/ui/icons.js";
  import { packageDescription, type ThemeEntry } from "$lib/admin/appearanceOptions";
  import type { ThemeInstallation } from "$lib/admin/stores/themeLibraryStore.svelte";
  import type { SettingsSavedPayload } from "$lib/admin/stores/settingsStore";
  import type { ThemeSection } from "$lib/admin/themeEditor";
  import { saveThemeLook, type LookSection } from "$lib/admin/themeLook";
  import AppearanceGeneral from "./AppearanceGeneral.svelte";
  import AppearanceThemePreview from "./AppearanceThemePreview.svelte";
  import AppearanceImportDialog from "./AppearanceImportDialog.svelte";
  import AppearanceEffectsSettings from "./AppearanceEffectsSettings.svelte";
  import AppearanceCompatReport from "./AppearanceCompatReport.svelte";
  import AppearanceThemeMenu from "./AppearanceThemeMenu.svelte";
  import ThemeMigrateDialog from "./ThemeMigrateDialog.svelte";
  import {
    clearThemeReportRequest,
    hasThemeCompatReport,
    themeReportRequest,
    themeCompatLabel,
    themeCompatOutcome,
    themeCompatVariant,
  } from "$lib/admin/themeCompat";
  import BuilderConfirm from "../../builder/BuilderConfirm.svelte";
  import BuilderLibraryCard from "../../builder/BuilderLibraryCard.svelte";
  import BuilderLibraryToolbar from "../../builder/BuilderLibraryToolbar.svelte";
  import "./AppearanceLibrary.css";
  type LibraryTheme = {
    entry: ThemeEntry;
    key: string;
    title: string;
    source: string;
    imported: boolean;
    installation?: ThemeInstallation;
  };
  let {
    at,
    themes,
    currentLang = "ru",
    themeTitle,
    saving = false,
    onpreview,
    oncapture,
    onSettingsSaved,
  }: {
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    themes: ThemeEntry[];
    currentLang?: string;
    themeTitle: (theme: ThemeEntry) => string;
    saving?: boolean;
    onpreview: (event: MouseEvent, theme: ThemeEntry) => void;
    oncapture: (theme: ThemeEntry) => Promise<void>;
    onSettingsSaved: (payload: SettingsSavedPayload) => void | Promise<void>;
  } = $props();
  const store = getThemesStore();
  const library = store.library;
  const demo =
    typeof window !== "undefined" && window.location.pathname.startsWith("/demo/runtime/");
  const active = $derived(store.savedThemesCatalog.default_theme);
  let query = $state("");
  let importOpen = $state(false);
  let repository = $state("");
  let repositoryRef = $state("");
  let repositorySubdir = $state("");
  let removal = $state<LibraryTheme | null>(null);
  // A theme that got the editor's settings with an update: the owner's earlier colours.
  let lookReset = $state<LibraryTheme | null>(null);
  let exportTheme = $state<LibraryTheme | null>(null);
  let newKey = $state("");
  let includeOverrides = $state(true);
  let guideOpen = $state(false);
  let addCardDragging = $state(false);
  let reportKey = $state("");
  // «Move into the editor» of a theme of the older format (./ThemeMigrateDialog.svelte).
  let migrateKey = $state("");
  // The theme editor (./theme): heavier than the library, loaded when it opens.
  const api = getAdminApi();
  const editorParts = lazyScreen(() =>
    import("./theme/themeEditorParts").then((module) => ({ default: module }))
  );
  const ThemeEditor = $derived(editorParts.component?.ThemeEditor);
  const ThemeLookEditor = $derived(editorParts.component?.ThemeLookEditor);
  // «Colours and logo» of a theme of somebody else's (./theme/ThemeLookEditor.svelte).
  let lookKey = $state("");
  let lookStart = $state<LookSection>("colors");
  let editingKey = $state("");
  /** The theme made or saved in the editor since it was opened: its card gets a new picture. */
  let savedKey = "";
  let createOpen = $state(false);
  let createBusy = $state(false);
  let createFailure = $state("");
  $effect(() => {
    if (editingKey || createOpen || lookKey) editorParts.load();
  });
  // The groups of the page, each with its own actions; the buttons on top lead to them.
  const GROUPS = [
    { id: "appearance-settings", name: "general", icon: Settings },
    { id: "appearance-themes", name: "themes", icon: Palette },
    { id: "appearance-checkout", name: "checkout", icon: ShoppingCart },
    { id: "appearance-banners", name: "banners", icon: Megaphone },
  ];
  /**
   * The picture of a theme's card after its editor is closed, not on each save: an upload
   * makes a new state of the catalogue, and the open editor would save against the old one.
   * Without it the card keeps what it had, and «Save preview» of its menu is still there.
   */
  async function pictureSaved() {
    const theme = catalog.find((item) => item.key === savedKey);
    savedKey = "";
    if (theme) await oncapture(theme.entry).catch(() => undefined);
  }
  let generalOpen = $state(false);
  // The rows of the logo and the tab's icon (./theme/ThemeLogoCard.svelte).
  const LOGO_SETTING_KEYS = [
    "WEBAPP_LOGO_URL",
    "WEBAPP_LOGO_FAVICON_URL",
    "WEBAPP_FAVICON_USE_CUSTOM",
    "WEBAPP_FAVICON_URL",
  ];
  async function jumpTo(id: string) {
    if (id === "appearance-settings") generalOpen = true;
    await tick();
    const group = document.getElementById(id);
    if (group) focusSettingsBlock(group);
    group?.scrollIntoView({ block: "start" });
  }
  let editingSection = $state<ThemeSection>("about");
  /** The setting of the logo an editor opens at; empty for its first row. */
  let editingSetting = $state("");
  function edit(key: string, section: ThemeSection = "about", setting = "") {
    editingSection = section;
    editingSetting = setting;
    editingKey = key;
  }
  /** Built-in bases and themes made in the editor open in the editor. */
  function editable(key: string): boolean {
    if (["dark", "windows95", "ascii"].includes(key)) return true;
    return library.installations.some(
      (item) => item.key === key && item.source?.kind === "builder"
    );
  }
  /**
   * An installed theme with the editor's settings (a ZIP or a repository) is copied into
   * the editor: the original stays as it is and keeps its updates.
   */
  function copyable(key: string): boolean {
    return (
      !editable(key) && library.installations.some((item) => item.key === key && item.has_builder)
    );
  }
  function openLook(key: string, section: LookSection = "colors", setting = "") {
    lookStart = section;
    editingSetting = setting;
    lookKey = key;
  }
  async function dropLook() {
    const key = lookReset?.key;
    lookReset = null;
    if (!key) return;
    try {
      await saveThemeLook(api, key, { tokens: {}, variants: {} }, library.generation);
      library.notify(at("theme_look_dropped"));
    } catch (cause) {
      library.notify(
        at(
          changedElsewhere(cause) ? "theme_builder_changed_elsewhere" : "theme_builder_save_failed"
        )
      );
    }
    await library.refresh();
  }
  /** The logo of the active theme: where that theme is set up, never another one's. */
  function openLogo(setting = "") {
    const theme = catalog.find((item) => item.key === active);
    if (editable(active)) edit(active, "home", setting);
    else if (theme && migratable(theme) && library.writable) openLook(active, "logo", setting);
    else {
      void jumpTo("appearance-themes");
      library.notify(at("appearance_logo_in_copy", { theme: theme?.title || active }));
    }
  }
  /** The JavaScript of a theme, for the editor: a copy's own waits for a consent. */
  function scriptOf(key: string): "" | "on" | "off" {
    const item = library.installations.find((entry) => entry.key === key);
    if (!item?.metadata?.effects) return "";
    return item.effects_enabled ? "on" : "off";
  }
  async function copyTheme(theme: LibraryTheme) {
    if (createBusy) return;
    createBusy = true;
    try {
      const wrap = (name: string) => at("theme_builder_copy_name", { name });
      const name = copiedName(theme.title, wrap, BUILDER_NAME_LIMIT);
      const created = await createBuilderThemeAfresh(api, null, name, library, theme.key);
      await library.refresh();
      edit(created.key);
      savedKey = created.key;
      library.notify(at("theme_builder_copied", { theme: theme.title }));
    } catch (cause) {
      const failed = at("theme_builder_copy_failed", { theme: theme.title });
      library.notify(adminLoadErrorMessage(cause, at, failed));
    } finally {
      createBusy = false;
    }
  }
  /** Where a theme came from, by the kind of its source. */
  function sourceLabel(installation: LibraryTheme["installation"]): string {
    const source = installation?.source;
    if (!source)
      return at(
        installation?.protected ? "appearance_demo_bundled" : "appearance_legacy",
        {},
        "Installed on server"
      );
    if (source.kind === "builder") {
      const original = source.copied_from
        ? themes.find((theme) => theme.key === source.copied_from)
        : null;
      return source.copied_from
        ? at("appearance_source_copy", {
            theme: (original && themeTitle(original)) || source.copied_from,
          })
        : at("appearance_source_editor");
    }
    if (source.kind === "archive") return at("appearance_source_zip", { label: source.label });
    return at("appearance_source_repository", { label: source.label });
  }
  async function createTheme(base: BuilderBase, name: string) {
    if (createBusy) return;
    createBusy = true;
    createFailure = "";
    try {
      const created = await createBuilderThemeAfresh(api, base, name, library);
      await library.refresh();
      createOpen = false;
      edit(created.key);
      savedKey = created.key;
    } catch (cause) {
      createFailure = adminLoadErrorMessage(cause, at, at("theme_builder_create_failed"));
    } finally {
      createBusy = false;
    }
  }
  const blocked = $derived(library.busy || saving || !library.writable);
  const catalog = $derived<LibraryTheme[]>(
    themes.map((theme) => {
      const installation = library.installations.find((item) => item.key === theme.key);
      return {
        entry: theme,
        key: theme.key,
        title: themeTitle(theme),
        imported: installation?.managed || false,
        source: sourceLabel(installation),
        installation,
      };
    })
  );
  const reported = $derived(catalog.find((theme) => theme.key === reportKey) || null);
  const migrating = $derived(catalog.find((theme) => theme.key === migrateKey) || null);
  /**
   * A theme of somebody else's without the editor's settings, installed or put on the
   * server: its colours and logo change in place, the editor can take it as a new theme.
   */
  function migratable(theme: LibraryTheme): boolean {
    const item = theme.installation;
    return Boolean(item && !item.protected && !item.has_builder && item.source?.kind !== "builder");
  }
  const filtered = $derived(
    catalog.filter((theme) =>
      (theme.title + " " + theme.key).toLowerCase().includes(query.toLowerCase())
    )
  );
  /** What the settings search found is on this page, or the logo's in the theme editor. */
  async function revealSearched(loaded: Promise<void>, mounted: () => boolean) {
    const key = settingsSearchTargetKey();
    if (!key || CHECKOUT_EDITOR_SETTING_KEYS.includes(key)) return;
    if (LOGO_SETTING_KEYS.includes(key)) {
      // Which editor sets up the logo is known once the installed themes are.
      await loaded;
      if (!mounted()) return;
      clearSettingsSearchTarget(key);
      openLogo(key);
      return;
    }
    if (key !== "WEBAPP_DEFAULT_THEME") generalOpen = true;
    await tick();
    if (focusSettingsSearchTarget(key)) clearSettingsSearchTarget(key);
  }
  onMount(() => {
    const loaded = library.load();
    if (typeof window !== "undefined") reportKey = themeReportRequest(window.location);
    let mounted = true;
    void revealSearched(loaded, () => mounted);
    return () => (mounted = false);
  });
  // The section may mount twice while it loads: the request leaves the address
  // only once its report is open.
  $effect(() => {
    if (reported && typeof window !== "undefined")
      clearThemeReportRequest(window.location, window.history);
  });
  async function activate(theme: LibraryTheme) {
    if (blocked) return;
    store.setCurrentTheme(theme.key);
    if (await store.saveThemes()) {
      library.notify(
        at("appearance_demo_active_notice", { theme: theme.title }, "{theme} is now active.")
      );
      await library.load();
    }
  }
  function openImport(url = "", ref = "", subdir = "") {
    // A refusal of another step (a theme not removed) is no report about this import.
    void library.cancel();
    repository = url;
    repositoryRef = ref;
    repositorySubdir = subdir;
    importOpen = true;
  }
  async function inspectThemeFile(file?: File): Promise<void> {
    if (!file || blocked) return;
    openImport();
    await library.inspect(file);
  }
</script>

<div class="appearance-library">
  {#if demo}<div class="demo-banner">
      <span
        ><span class="demo-dot"></span>{at(
          "appearance_demo_label",
          {},
          "Interactive concept"
        )}</span
      ><small
        >{at(
          "appearance_demo_local",
          {},
          "Changes in this demo are not saved to the server"
        )}</small
      >
    </div>{/if}
  {#if library.error}<p class="import-error" role="alert">{library.error}</p>{/if}
  {#if !library.writable}<p class="appearance-settings-note">
      {at(
        "appearance_read_only",
        {},
        "Theme storage is read-only. Check the volume permissions on the server."
      )}
    </p>{/if}
  <nav class="appearance-jumps" aria-label={at("appearance_nav")}>
    {#each GROUPS as { id, name, icon: Icon } (id)}
      <AdminButton onclick={() => void jumpTo(id)}
        ><Icon size={16} />{at(`appearance_nav_${name}`)}</AdminButton
      >
    {/each}
  </nav>
  <AppearanceGeneral {at} bind:open={generalOpen} onlogo={() => openLogo()} {onSettingsSaved} />
  <section
    data-settings-anchor="settings-field:WEBAPP_DEFAULT_THEME"
    class="library-section"
    id="appearance-themes"
  >
    <BuilderLibraryToolbar
      size="sm"
      class="library-title"
      title={at("appearance_demo_library", {}, "Theme library")}
      count={catalog.length}
    >
      {#snippet bar()}
        <AdminListToolbar class="appearance-action-bar">
          {#snippet actions()}
            <AdminButton
              size="sm"
              variant="primary"
              disabled={blocked}
              onclick={() => {
                openImport();
              }}><Plus size={15} />{at("appearance_demo_add", {}, "Add themes")}</AdminButton
            >
            <AdminButton
              size="sm"
              disabled={blocked}
              data-theme-create
              onclick={() => {
                createFailure = "";
                createOpen = true;
              }}><Sliders size={14} />{at("theme_builder_create")}</AdminButton
            >
            <AdminButton
              size="sm"
              disabled={blocked}
              onclick={() => library.exportThemes(catalog.map((theme) => theme.key))}
              ><Download size={14} />{at(
                "appearance_export_collection",
                {},
                "Download collection"
              )}</AdminButton
            >
            <AdminButton
              size="sm"
              onclick={() => {
                guideOpen = true;
              }}
              ><FileText size={15} />{at(
                "appearance_demo_author_guide",
                {},
                "Create a theme"
              )}</AdminButton
            >
            <AdminButton size="sm" disabled={blocked} onclick={library.refresh}
              ><RefreshCw size={14} />{at("btn_refresh", {}, "Refresh")}</AdminButton
            >
          {/snippet}
        </AdminListToolbar>
      {/snippet}
      {#snippet search()}
        <Input
          class="input"
          value={query}
          oninput={(event) => {
            query = event.currentTarget.value;
          }}
          placeholder={at("appearance_demo_search", {}, "Search themes")}
          aria-label={at("appearance_demo_search", {}, "Search themes")}
        />
      {/snippet}
      {#snippet actions()}
        <Button
          variant="outline"
          size="sm"
          href="https://minishop.minidoc.cc/awesome-minishop/#themes"
          target="_blank"
          rel="noopener noreferrer"
        >
          {at("appearance_community_catalog", {}, "Themes in Awesome Minishop")}
          <ExternalLink size={14} aria-hidden="true" />
        </Button>
      {/snippet}
    </BuilderLibraryToolbar>
    <div class="theme-library-grid">
      {#each filtered as theme (theme.key)}
        <BuilderLibraryCard
          size="sm"
          class={["library-theme-card", active === theme.key && "active"]}
          attributes={{ "data-theme-key": theme.key }}
          title={theme.title}
          description={packageDescription(theme.installation?.metadata?.description, currentLang) ||
            (theme.key === "dark"
              ? at(
                  "appearance_demo_desc_default",
                  {},
                  "The original look. Your colors, fonts and details."
                )
              : theme.key === "windows95"
                ? at(
                    "appearance_demo_desc_windows",
                    {},
                    "Familiar windows, sharp edges and a nostalgic desktop."
                  )
                : theme.key === "ascii"
                  ? at(
                      "appearance_demo_desc_ascii",
                      {},
                      "Monospace type and a clean terminal aesthetic."
                    )
                  : at(
                      "appearance_demo_desc_imported",
                      {},
                      "A custom theme. Check its appearance in the preview."
                    ))}
          source={theme.source}
          active={active === theme.key}
          activeLabel={at("appearance_demo_active", {}, "Active")}
        >
          {#snippet preview()}
            <AppearanceThemePreview
              url={theme.installation?.preview_url || ""}
              themeKey={theme.key}
              title={theme.title}
              {at}
            />
          {/snippet}
          {#snippet badge()}
            {#if theme.installation?.version}
              <AdminBadge>{theme.installation.version}</AdminBadge>
            {/if}
          {/snippet}
          <!-- A badge only where an update took something from the theme. -->
          {#if hasThemeCompatReport(theme.installation?.compat)}
            {const compat = $derived(theme.installation?.compat)}
            <div class="theme-compat" data-level={compat?.level}>
              {#if compat && themeCompatOutcome(compat) === "broken"}<AdminBadge
                  variant={themeCompatVariant(compat)}
                  wrap>{themeCompatLabel(at, compat)}</AdminBadge
                >{/if}<AdminButton
                size="sm"
                variant="ghost"
                aria-label={at("appearance_compat_report_named", { theme: theme.title })}
                onclick={() => {
                  reportKey = theme.key;
                }}><FileText size={14} />{at("appearance_compat_report")}</AdminButton
              >
            </div>
          {/if}
          {#if theme.installation?.metadata?.effects}
            <div class="theme-card-effects">
              <AppearanceEffectsSettings item={theme.installation} {at} />
            </div>
          {/if}
          {#snippet actions()}
            <div class="theme-card-actions cb-card-actions">
              <div class="cb-card-main">
                <AdminButton
                  size="icon"
                  onclick={(event) => onpreview(event, theme.entry)}
                  title={at("appearance_demo_preview", {}, "Preview")}
                  aria-label={at(
                    "appearance_demo_preview_named",
                    { theme: theme.title },
                    "Preview {theme}"
                  )}><Eye size={15} /></AdminButton
                ><AdminButton
                  size="sm"
                  class="theme-card-primary"
                  variant={active === theme.key ? "ghost" : "default"}
                  disabled={blocked || active === theme.key}
                  onclick={() => activate(theme)}
                  >{#if active === theme.key}<Check size={14} />{at(
                      "appearance_demo_selected",
                      {},
                      "Selected"
                    )}{:else}{at("appearance_demo_activate", {}, "Activate")}{/if}</AdminButton
                >
              </div>
              <div class="cb-card-tools">
                {#if editable(theme.key) || copyable(theme.key)}<AdminButton
                    size="sm"
                    class="theme-card-tool"
                    data-theme-tune
                    data-theme-copy={copyable(theme.key) || undefined}
                    title={at(copyable(theme.key) ? "theme_builder_copy" : "theme_builder_tune")}
                    aria-label={at(
                      copyable(theme.key) ? "theme_builder_copy_named" : "theme_builder_tune_named",
                      { theme: theme.title }
                    )}
                    disabled={blocked || createBusy}
                    onclick={() => (copyable(theme.key) ? void copyTheme(theme) : edit(theme.key))}
                    ><Sliders size={14} /><span class="theme-card-tool-label"
                      >{at("theme_builder_tune")}</span
                    ></AdminButton
                  >{:else if migratable(theme) && library.writable}<AdminButton
                    size="sm"
                    class="theme-card-tool"
                    data-theme-look-open
                    title={at("theme_look_open")}
                    aria-label={at("theme_look_open_named", { theme: theme.title })}
                    disabled={blocked}
                    onclick={() => openLook(theme.key)}
                    ><Palette size={14} /><span class="theme-card-tool-label"
                      >{at("theme_look_open")}</span
                    ></AdminButton
                  >{/if}
                <AppearanceThemeMenu
                  {at}
                  title={theme.title}
                  themeKey={theme.key}
                  source={theme.source}
                  installation={theme.installation}
                  imported={theme.imported}
                  active={active === theme.key}
                  useInAdmin={theme.entry.use_in_admin !== false}
                  schemes={Object.keys(theme.entry.variants || {})}
                  scheme={String(
                    theme.entry.active_variant || theme.entry.tokens?.color_scheme || "dark"
                  )}
                  {blocked}
                  oncapture={() => oncapture(theme.entry)}
                  onexport={() => {
                    newKey = theme.key;
                    includeOverrides = true;
                    exportTheme = theme;
                  }}
                  onupdate={() =>
                    openImport(
                      theme.installation?.source?.url,
                      theme.installation?.source?.ref,
                      theme.installation?.source?.subdir
                    )}
                  onmigrate={migratable(theme) && library.writable
                    ? () => (migrateKey = theme.key)
                    : undefined}
                  onresetlook={theme.installation?.has_hidden_look && library.writable
                    ? () => (lookReset = theme)
                    : undefined}
                  onremove={() => {
                    removal = theme;
                  }}
                />
              </div>
            </div>
          {/snippet}
        </BuilderLibraryCard>
      {/each}
      {#if !query}<div
          class={["theme-add-card", { dragging: addCardDragging }]}
          role="button"
          tabindex={blocked ? -1 : 0}
          aria-disabled={blocked}
          aria-label={at("appearance_demo_drop", {}, "Drop an archive here")}
          onclick={() => {
            if (!blocked) openImport();
          }}
          onkeydown={(event) => {
            if (!blocked && (event.key === "Enter" || event.key === " ")) {
              event.preventDefault();
              openImport();
            }
          }}
          ondragover={(event) => {
            event.preventDefault();
            if (!blocked) addCardDragging = true;
          }}
          ondragleave={() => {
            addCardDragging = false;
          }}
          ondrop={(event) => {
            event.preventDefault();
            event.stopPropagation();
            addCardDragging = false;
            if (event.dataTransfer?.files.length === 1) {
              void inspectThemeFile(event.dataTransfer.files[0]);
            }
          }}
        >
          <FileInput
            class="theme-add-file-input"
            accept=".zip,application/zip,application/x-zip-compressed"
            tabindex={-1}
            aria-hidden="true"
            onchange={(event) => {
              void inspectThemeFile(event.currentTarget.files?.[0]);
              event.currentTarget.value = "";
            }}
          /><span class="add-symbol"><Plus size={25} /></span><strong
            >{at("appearance_demo_your_theme", {}, "Room for your idea")}</strong
          ><span
            >{at(
              "appearance_demo_your_theme_hint",
              {},
              "Upload a ZIP or connect a repository with a whole collection."
            )}</span
          ><span class="add-card-link"
            >{at("appearance_demo_add", {}, "Add themes")} <Plus size={14} /></span
          >
        </div>{/if}
    </div>
    {#if !filtered.length}<AdminEmptyState
        >{at(
          "appearance_demo_not_found",
          {},
          "No themes found. Try another name."
        )}</AdminEmptyState
      >{/if}
  </section>
</div>
{#if reported}
  <AppearanceCompatReport
    {at}
    themeKey={reported.key}
    title={reported.title}
    version={reported.installation?.version || ""}
    onmigrate={migratable(reported) && library.writable
      ? () => {
          migrateKey = reported.key;
          reportKey = "";
        }
      : undefined}
    onclose={() => {
      reportKey = "";
    }}
  />
{/if}
{#if migrating}
  <ThemeMigrateDialog
    {at}
    {api}
    themeKey={migrating.key}
    title={migrating.title}
    {library}
    names={catalog.map((theme) => theme.title)}
    onmigrated={async (key) => {
      migrateKey = "";
      await library.refresh();
      edit(key);
      savedKey = key;
    }}
    onclose={() => (migrateKey = "")}
  />
{/if}
<ThemeCreateDialog
  {at}
  open={createOpen}
  {themes}
  {themeTitle}
  busy={createBusy}
  failure={createFailure}
  oncreate={(base, name) => void createTheme(base, name)}
  onclose={() => (createOpen = false)}
/>
{#if ThemeEditor && editingKey}
  <ThemeEditor
    {at}
    {api}
    themeKey={editingKey}
    start={editingSection}
    setting={editingSetting}
    {themes}
    {themeTitle}
    {currentLang}
    {editable}
    script={scriptOf(editingKey)}
    compat={library.installations.find((item) => item.key === editingKey)?.compat}
    onclose={() => {
      editingKey = "";
      void pictureSaved();
    }}
    onsaved={async (key) => {
      await library.refresh();
      editingKey = savedKey = key;
    }}
    onrollback={(key) => library.mutate(key, "rollback")}
    onexport={(key, unsaved) => {
      if (unsaved) library.notify(at("theme_builder_export_saved"));
      void library.exportThemes([key]);
    }}
  />
{/if}
{#if ThemeLookEditor && lookKey}
  <ThemeLookEditor
    {at}
    {api}
    themeKey={lookKey}
    start={lookStart}
    setting={editingSetting}
    {themes}
    {themeTitle}
    onclose={() => (lookKey = "")}
    onsaved={() => library.refresh()}
  />
{/if}
<AppearanceImportDialog
  {currentLang}
  {at}
  open={importOpen}
  initialRepository={repository}
  initialRef={repositoryRef}
  initialSubdir={repositorySubdir}
  onclose={() => {
    importOpen = false;
  }}
/>

<Dialog
  open={Boolean(removal)}
  title={at("appearance_demo_remove", {}, "Remove theme")}
  closeLabel={at("close", {}, "Close")}
  onclose={() => {
    removal = null;
  }}
  class="admin-dialog admin-dialog-compact"
>
  <p class="appearance-settings-note">
    {removal?.installation?.source?.kind === "builder"
      ? at("theme_builder_remove_confirm", { theme: removal.title })
      : at(
          "appearance_demo_remove_confirm",
          { theme: removal?.title || "" },
          "Remove {theme} from the demo library? You can add it again later."
        )}
  </p>
  <div class="appearance-settings-footer">
    <AdminButton
      onclick={() => {
        removal = null;
      }}>{at("cancel", {}, "Cancel")}</AdminButton
    ><AdminButton
      variant="danger"
      disabled={blocked}
      onclick={async () => {
        if (!removal) return;
        const removed = await library.mutate(removal.key, "remove");
        if (removed) {
          removal = null;
        }
      }}>{at("appearance_demo_remove", {}, "Remove theme")}</AdminButton
    >
  </div>
</Dialog>
<BuilderConfirm
  {at}
  open={Boolean(lookReset)}
  title={at("theme_look_drop")}
  text={at("theme_look_drop_confirm", { theme: lookReset?.title || "" })}
  back={at("cancel", {}, "Cancel")}
  action={at("theme_look_reset")}
  danger
  onclose={() => (lookReset = null)}
  onconfirm={() => void dropLook()}
/>
<Dialog
  open={guideOpen}
  title={at("appearance_demo_author_guide", {}, "Create a theme")}
  closeLabel={at("close", {}, "Close")}
  onclose={() => {
    guideOpen = false;
  }}
  class="admin-dialog admin-dialog-compact"
>
  <div class="appearance-guide">
    <p>
      {at(
        "appearance_demo_guide_intro",
        {},
        "The easiest start is “Create a theme”: choose colours and the layout in the editor and download the ZIP. Or take a copy of a ready theme:"
      )}
    </p>
    <div class="appearance-settings-footer">
      {#each catalog.filter( (theme) => ["dark", "ascii", "windows95"].includes(theme.key) ) as theme (theme.key)}<AdminButton
          onclick={() => {
            newKey = theme.key;
            includeOverrides = true;
            exportTheme = theme;
            guideOpen = false;
          }}>{theme.title}</AdminButton
        >{/each}
    </div>
    <pre
      >my-theme/
  theme.json
  builder.json
  theme-package.json
  style.css
  preview.webp</pre
    >
    <ol>
      <li>
        {at(
          "appearance_demo_guide_manifest",
          {},
          "Set the key and the name in theme.json, the settings in builder.json, your own look in style.css."
        )}
      </li>
      <li>
        {at(
          "appearance_demo_guide_zip",
          {},
          "ZIP the theme folder. For a collection, put multiple theme folders in one archive."
        )}
      </li>
      <li>
        {at(
          "appearance_demo_guide_git",
          {},
          "Or publish the folder in a repository. A collection can use a themes/ directory."
        )}
      </li>
    </ol>
    <a
      href="https://dev.minishop.minidoc.cc/features/theme-authoring/"
      target="_blank"
      rel="noreferrer"
      >{at("appearance_demo_guide_link", {}, "How to make a theme — documentation")}<ExternalLink
        size={13}
      /></a
    >
  </div>
</Dialog>

<Dialog
  open={Boolean(exportTheme)}
  title={at("appearance_export", {}, "Download")}
  closeLabel={at("close", {}, "Close")}
  onclose={() => {
    exportTheme = null;
  }}
  class="admin-dialog admin-dialog-compact"
>
  <div class="appearance-guide">
    <p>
      {at(
        "appearance_export_hint",
        {},
        "Keep the key to download this theme, or enter an unused key to make a copy."
      )}
    </p>
    <Input
      class="input"
      aria-label={at("appearance_new_key", {}, "New theme key")}
      placeholder="my-theme"
      bind:value={newKey}
    />
    <label
      ><Checkbox
        checked={includeOverrides}
        onCheckedChange={(value) => {
          includeOverrides = value;
        }}
      />{at("appearance_export_overrides", {}, "Include my palette and settings")}</label
    >
    <AdminButton
      variant="primary"
      disabled={library.busy ||
        (newKey !== exportTheme?.key &&
          Boolean(newKey) &&
          (!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(newKey) ||
            catalog.some((theme) => theme.key === newKey && theme.key !== exportTheme?.key)))}
      onclick={async () => {
        if (exportTheme) await library.exportThemes([exportTheme.key], includeOverrides, newKey);
        if (!library.error) exportTheme = null;
      }}><Download size={14} />{at("appearance_download_zip", {}, "Download ZIP")}</AdminButton
    >
  </div>
</Dialog>
