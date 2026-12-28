<script lang="ts">
  import { onDestroy, tick, untrack } from "svelte";
  import { AdminButton, AdminEmptyState } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import {
    Activity,
    Blocks,
    Code,
    Copy,
    Download,
    Gauge,
    Gift,
    History,
    Home,
    Images,
    Info,
    LifeBuoy,
    Menu,
    MousePointerClick,
    Paintbrush,
    Palette,
    Save,
    ShieldCheck,
    MessageSquare,
    Settings,
    Smartphone,
    Star,
    Type,
    Undo2,
  } from "$components/ui/icons.js";
  import {
    packageDescription,
    type ThemeEntry,
    type ThemeVariant,
  } from "$lib/admin/appearanceOptions";
  import type { AdminApi } from "$lib/admin/checkoutLayoutsApi";
  import {
    changedElsewhere,
    readBuilderTheme,
    saveBuilderTheme,
    themeBuilderErrorCode,
    themeBuilderErrorPath,
    type BuilderTheme,
  } from "$lib/admin/themeBuilderApi";
  import {
    THEME_SECTION_GROUPS,
    builderPreviewUrl,
    previewCatalog,
    losesDesktop,
    previewScreen,
    type ThemeSection,
  } from "$lib/admin/themeEditor";
  import {
    TAKEN_SECTIONS,
    resetSection,
    sectionDiffers,
    takeSection,
  } from "$lib/admin/themeSection";
  import { adminLoadErrorMessage } from "$lib/admin/errors";
  import { isCssRefusal } from "$lib/admin/themeCssCheck";
  import { createDraftKeeper } from "$lib/admin/themeDraftKeeper.svelte";
  import { isDraftDirty, valueSignature } from "$lib/builder/draft";
  import { keyValue, setKey } from "$lib/builder/edits";
  import { revealSetting } from "$lib/builder/reveal";
  import { createPreviewSize } from "$lib/builder/previewSize.svelte";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import { onlyScheme } from "$lib/theme/builderCompile";
  import type { Translate } from "$lib/webapp/types";
  import BuilderRail from "../../../builder/BuilderRail.svelte";
  import BuilderConfirm from "../../../builder/BuilderConfirm.svelte";
  import BuilderShell from "../../../builder/BuilderShell.svelte";
  import BuilderTakeDialog from "../../../builder/BuilderTakeDialog.svelte";
  import ThemeAboutStep from "./ThemeAboutStep.svelte";
  import ThemeCodeStep from "./ThemeCodeStep.svelte";
  import ThemeColorsStep from "./ThemeColorsStep.svelte";
  import ThemeParamsStep from "./ThemeParamsStep.svelte";
  import ThemePreview from "./ThemePreview.svelte";
  import ThemeScreensStep from "./ThemeScreensStep.svelte";
  import ThemeNavStep from "./ThemeNavStep.svelte";
  import { menuPluginPages, type MenuPluginPage } from "$lib/admin/themeNavEditor";
  import { cabinetPluginBlocks, type CabinetPluginBlock } from "$lib/admin/themePluginBlocks";
  import ThemeStyleStep from "./ThemeStyleStep.svelte";
  import ThemeBackgroundStep from "./ThemeBackgroundStep.svelte";
  import { createCheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { appearanceEvents, type AppearanceEvent } from "$lib/admin/themeBackgroundEditor";
  import { heroPreview } from "$lib/admin/themeHeroEditor.svelte";
  import { dialogSample, toastSample } from "$lib/admin/themeDialogsEditor.svelte";
  import { forgetCompactHome } from "$lib/admin/themeCompactHome";
  import { homeTab } from "$lib/admin/themeHomeTab.svelte";
  import { openRow } from "$lib/admin/themeOpenRow.svelte";
  import {
    adoptThemeFile,
    editedAssets,
    rebasedSheet,
    withBackdropPicture,
    withRoleFont,
  } from "$lib/admin/themeMigration";
  import { themeCompatOutcome, type ThemeCompatSummary } from "$lib/admin/themeCompat";

  // The theme editor: the frame of the checkout template editor, sections
  // of the style and of the cabinet's screens, and the real Mini App as the preview.
  // A built-in theme opens as the theme its changes will make: saving it creates a
  // theme of the shop's own.
  let {
    at,
    api,
    themeKey,
    themes,
    themeTitle,
    currentLang,
    editable,
    script = "",
    compat = null,
    start = "about",
    setting = "",
    onclose,
    onsaved,
    onrollback,
    onexport,
  }: {
    at: Translate;
    api: AdminApi;
    /** The theme to open; empty while the editor is closed. */
    themeKey: string;
    /** The shop's themes: the bases and what "Take from a theme…" offers. */
    themes: ThemeEntry[];
    themeTitle: (theme: ThemeEntry) => string;
    currentLang: string;
    /** Themes the editor opens: the built-in bases and themes made in the editor. */
    editable: (key: string) => boolean;
    /** The JavaScript of the theme: none, waiting for a consent, or allowed. */
    script?: "" | "on" | "off";
    /** What the check says of the saved revision (`AppearanceCompatReport.svelte`). */
    compat?: ThemeCompatSummary | null;
    /** The section the editor opens at. */
    start?: ThemeSection;
    /** A setting the settings search leads to: its row is in sight and has the focus. */
    setting?: string;
    onclose: () => void;
    /** A revision was saved; the key is the theme's own after a built-in was saved. */
    onsaved: (key: string) => void | Promise<void>;
    onrollback: (key: string) => Promise<boolean>;
    /** `unsaved`: the ZIP is of the saved revision, without what the editor holds now. */
    onexport: (key: string, unsaved: boolean) => void;
  } = $props();

  const ICONS: Record<ThemeSection, typeof Info> = {
    about: Info,
    colors: Palette,
    type: Type,
    shape: Blocks,
    surface: Paintbrush,
    buttons: MousePointerClick,
    progress: Activity,
    icons: Star,
    motion: Gauge,
    backdrop: Images,
    home: Home,
    nav: Menu,
    devices: Smartphone,
    bonuses: Gift,
    support: LifeBuoy,
    settings: Settings,
    dialogs: MessageSquare,
    css: Code,
    compat: ShieldCheck,
  };
  const CONTRACT_URL = "https://dev.minishop.minidoc.cc/features/theme-contract/";

  let opened = $state.raw<BuilderTheme | null>(null);
  let builder = $state.raw<ThemeBuilder>({ schema_version: 1, theme_api: 2 });
  let css = $state("");
  // A theme moved from the older format: its sheet, in core.base under the settings.
  let migrated = $state("");
  /** Files the owner moved from the package, with what the part held before. */
  let adopted = $state.raw<Record<string, { kind: "picture" | "font"; before: unknown }>>({});
  let adopting = $state("");
  let savedSignature = $state("");
  /** Why the theme did not open; empty while it is open or on its way. */
  let loadFailed = $state("");
  let busy = $state(false);
  let notice = $state("");
  let failure = $state("");
  let fromDraft = $state(false);
  /** The settings of the saved theme as the editor shows them. */
  let stored = $state.raw<ThemeBuilder>({ schema_version: 1, theme_api: 2 });
  let section = $state<ThemeSection>("about");
  let variant = $state<ThemeVariant>("dark");
  let taking = $state(false);
  let historyOpen = $state(false);
  let previewOpen = $state(false);
  let head = $state<HTMLElement | null>(null);
  let aside = $state<HTMLElement | null>(null);
  let middle = $state<HTMLElement | null>(null);
  let loaded = "";
  const size = createPreviewSize(() => aside);

  const draft = $derived({ builder, css, migrated });
  const dirty = $derived(Boolean(opened) && isDraftDirty(draft, savedSignature));
  const nameMissing = $derived(!builder.name?.trim());
  const base = $derived(themes.find((theme) => theme.key === (builder.based_on || "dark")));
  const baseName = $derived(base ? themeTitle(base) : "");
  /** What the base draws when the draft does not say: the choices show it. */
  const baseLooks = $derived((base?.looks || {}) as Record<string, string>);
  const title = $derived(builder.name?.trim() || (base ? themeTitle(base) : themeKey));
  const previewKey = $derived(opened?.builtin ? `${opened.key}-draft` : opened?.key || "");
  // «Navigation»: the sheet or the round button's fan shown open in the preview.
  let navOpen = $state(false);
  const navFolds = $derived.by(() => {
    const format = builder.screens?.cabinet?.nav?.phone?.format ?? baseLooks.nav;
    return section === "nav" && size.device === "phone" && (format === "sheet" || format === "fab");
  });
  $effect(() => {
    if (!navFolds) navOpen = false;
  });
  $effect(() => {
    if (section !== "dialogs") toastSample.count = 0;
  });
  // A theme of one scheme is edited and previewed in it.
  $effect(() => {
    const only = onlyScheme(builder);
    if (only && variant !== only) variant = only;
  });

  /** The theme's own CSS names the files of its package: fonts and pictures. */
  const assets = $derived(editedAssets(opened));
  const message = $derived({
    key: previewKey,
    catalog: previewCatalog(themes, previewKey, builder),
    css: rebasedSheet(css, assets),
    base_css: opened?.migrated_from ? rebasedSheet(migrated, assets) : "",
    variant,
    screen: previewScreen(section),
    nav_open: navFolds && navOpen,
    dialog_sample: section === "dialogs" && dialogSample.open,
    toast_sample: section === "dialogs" ? toastSample.count : 0,
    examples: section === "settings" || (section === "home" && homeTab.buttons),
    block: openRow(),
    // The state the owner chose holds in every section and through every change.
    customer: heroPreview.state,
  });
  const sources = $derived(
    themes.filter(
      (theme) =>
        theme.key !== themeKey && !theme.hidden && !theme.variant_alias_for && editable(theme.key)
    )
  );

  // The plugins on the cabinet's screens, for the order of their blocks: read once.
  let pluginBlocks = $state.raw<CabinetPluginBlock[] | null>(null);
  let menuPages = $state.raw<MenuPluginPage[]>([]);
  let effectEvents = $state.raw<AppearanceEvent[]>([]);
  // The media library: the pictures of the background and of the hero.
  const pictures = createCheckoutPictures(untrack(() => api));
  $effect(() => {
    void pictures.load();
    // The query is the demo's: its plugin of the editor is not one of «Plugins».
    void api("/admin/plugins?for=theme")
      .then((result) => {
        pluginBlocks = cabinetPluginBlocks(result);
        menuPages = menuPluginPages(result);
        effectEvents = appearanceEvents(result);
      })
      .catch(() => {});
  });

  $effect(() => {
    if (!themeKey || themeKey === loaded) return;
    loaded = themeKey;
    void open(themeKey, true);
  });

  /**
   * `fresh`: a theme opened anew; after a save or a rollback the owner stays where they were.
   * `sent`: what was saved; what the owner changed while it was on its way stays a change.
   */
  async function open(key: string, fresh = false, sent = "") {
    loadFailed = "";
    failure = "";
    notice = "";
    if (fresh) {
      opened = null;
      section = start;
      size.reset();
      heroPreview.state = "";
    }
    try {
      const theme = await readBuilderTheme(api, key);
      if (key !== themeKey) return;
      const read = theme.builder;
      // A copied theme's description may be in its package alone, one for each language.
      const description =
        read.description || packageDescription(theme.package_description, currentLang);
      stored = theme.builtin
        ? { ...read, name: copyName(key) }
        : { ...read, ...(description ? { description } : {}) };
      savedSignature = valueSignature({
        builder: stored,
        css: theme.custom_css,
        migrated: theme.migrated_css,
      });
      drafts.opened(theme.key, Boolean(theme.draft));
      if (opened?.key !== theme.key) forgetCompactHome();
      opened = theme;
      fromDraft = Boolean(theme.draft);
      if (sent && valueSignature(draft) !== sent) drafts.changed(draft);
      else {
        builder = theme.draft ? theme.draft.builder : stored;
        css = theme.draft?.custom_css ?? theme.custom_css;
        migrated = theme.draft?.migrated_css ?? theme.migrated_css;
      }
      // The preview opens in the scheme the theme opens in.
      if (fresh) {
        variant = builder.style?.scheme === "light" ? "light" : "dark";
        adopted = {};
      }
    } catch (cause) {
      const failed = at("theme_builder_load_failed");
      loadFailed =
        themeBuilderErrorCode(cause) === "theme_not_found"
          ? at("theme_builder_removed_elsewhere")
          : adminLoadErrorMessage(cause, at, failed);
    }
  }

  function copyName(key: string): string {
    const theme = themes.find((entry) => entry.key === key);
    return at("theme_builder_copy_name", { name: theme ? themeTitle(theme) : key });
  }

  // What is not saved waits on the server between visits.
  const drafts = createDraftKeeper(untrack(() => api));
  let watched = "";
  $effect(() => {
    const current = { builder, css, migrated };
    if (!opened) return;
    // Only a change is written: a theme just opened or saved is as the server has it.
    const now = `${opened.key} ${valueSignature(current)}`;
    const first = !watched.startsWith(`${opened.key} `);
    if (now === watched) return;
    watched = now;
    if (!first || !dirty) drafts.changed(dirty ? current : null);
  });
  // The last change is written even when the editor is left right after it.
  onDestroy(() => drafts.close());

  /** `words`: what a step that replaced a whole part did; it can be undone until the next one. */
  function change(next: ThemeBuilder, words = "") {
    const said = words || (losesDesktop(builder, next) ? at("theme_builder_undo_desktop") : "");
    undo = said ? { before: builder, after: next, section, words: said } : null;
    builder = next;
    notice = "";
    // A button that went with its own press leaves the keyboard in the section it was in.
    void tick().then(() => {
      if (document.activeElement === document.body) middle?.focus({ preventScroll: true });
    });
  }
  // «Reset», «Take from a theme…» and a computer's own list switched off replace the owner's
  // work with one press: the bar below the settings offers to undo it.
  let undo = $state.raw<{
    before: ThemeBuilder;
    after: ThemeBuilder;
    section: ThemeSection;
    words: string;
  } | null>(null);
  const undoable = $derived(undo?.after === builder && undo.section === section ? undo : null);
  function selectSection(id: string) {
    section = id as ThemeSection;
    void tick().then(() => middle?.scrollTo({ top: 0 }));
  }
  const savedAt = (seconds: number) =>
    new Date(seconds * 1000).toLocaleString(currentLang, {
      dateStyle: "medium",
      timeStyle: "short",
    });
  /** The theme's own CSS is no part of the settings, yet a difference as they are. */
  const differsNow = (id: ThemeSection) =>
    sectionDiffers(builder, id, baseLooks) || (id === "css" && css.trim() !== "");
  const sectionChanged = $derived(differsNow(section));
  /**
   * Steps that would drop work for good are asked first: the theme's own CSS (it cannot be
   * put together again from the settings), the draft, and the changes a rollback leaves out.
   */
  let asking = $state<"" | "css" | "draft" | "rollback">("");
  const QUESTIONS = {
    css: () => restore(),
    draft: () => dropDraft(),
    rollback: () => void rollback(),
  };
  function answer() {
    const step = asking;
    asking = "";
    if (step) QUESTIONS[step]();
  }
  function dropDraft() {
    if (!opened) return;
    builder = stored;
    css = opened.custom_css;
    migrated = opened.migrated_css;
    adopted = {};
    fromDraft = false;
  }
  function restoreSection() {
    if (section === "css" && css.trim()) asking = "css";
    else restore();
  }
  function restore() {
    if (section === "css") css = "";
    change(
      resetSection(builder, section),
      section === "css" ? "" : at("theme_builder_section_reset", { name: baseName })
    );
  }
  async function take(key: string) {
    taking = false;
    failure = "";
    const part = section;
    try {
      const { builder: source } = await readBuilderTheme(api, key);
      const theme = themes.find((entry) => entry.key === key);
      change(
        takeSection(builder, { key, builder: source }, part, themes),
        at(part === "shape" ? "theme_builder_taken" : "theme_builder_taken_section", {
          name: theme ? themeTitle(theme) : key,
          section: at(`theme_builder_section_${part}`),
        })
      );
    } catch (cause) {
      failure = adminLoadErrorMessage(cause, at, at("theme_builder_action_failed"));
    }
  }

  // «Move into "Background"», «Make it a role's font»: a file of the moved package into
  // the media library and the part set to it, one click; the undo gives the part back.
  const ADOPTED_KEYS = { picture: "style.background", font: "style.type.ui" } as const;
  async function adopt(path: string, kind: "picture" | "font") {
    if (!opened || adopting) return;
    adopting = path;
    failure = "";
    try {
      const url = await adoptThemeFile(api, opened.key, path, kind);
      const before = keyValue(builder, ADOPTED_KEYS[kind]);
      adopted = { ...adopted, [path]: { kind, before } };
      change(kind === "font" ? withRoleFont(builder, url) : withBackdropPicture(builder, url));
      if (kind === "picture") void pictures.load();
    } catch {
      failure = at("theme_migrate_adopt_failed");
    } finally {
      adopting = "";
    }
  }
  function undoAdopt(path: string) {
    const entry = adopted[path];
    if (!entry) return;
    change(setKey(builder, ADOPTED_KEYS[entry.kind], entry.before));
    adopted = Object.fromEntries(Object.entries(adopted).filter(([key]) => key !== path));
  }

  function refusal(cause: unknown): string {
    const code = themeBuilderErrorCode(cause);
    if (code === "theme_builder_invalid") {
      const field = themeBuilderErrorPath(cause) || "—";
      // A sheet has one limit only: its size.
      return /(custom|migrated)_css$/.test(field)
        ? at("theme_css_refused_css_too_large")
        : at("theme_builder_invalid", { field });
    }
    if (changedElsewhere(cause)) return at("theme_builder_saved_elsewhere");
    if (isCssRefusal(code)) return at("theme_css_refused_save");
    if (code === "theme_not_found") return at("theme_builder_removed_elsewhere");
    return adminLoadErrorMessage(cause, at, at("theme_builder_save_failed"));
  }
  async function save() {
    if (!opened || busy || !dirty || nameMissing) return;
    busy = true;
    failure = "";
    try {
      const sent = draft;
      const based = { ...sent.builder, based_on: sent.builder.based_on || (opened.key as "dark") };
      const name = sent.builder.name || copyName(opened.key);
      await drafts.hold();
      const key = await saveBuilderTheme(api, opened, { ...sent, builder: based }, name);
      loaded = key;
      await onsaved(key);
      await open(key, false, valueSignature(sent));
      notice = at("theme_builder_saved");
    } catch (cause) {
      failure = refusal(cause);
      // Not saved: the draft holds it.
      drafts.changed({ builder, css, migrated });
      void drafts.flush();
    } finally {
      busy = false;
    }
    await tick();
    // «Save» is off now and cannot hold the focus; a field the owner went on in keeps it.
    const active = document.activeElement;
    if (active === document.body || active?.matches("[data-save]"))
      head?.querySelector<HTMLElement>("[data-editor-back]")?.focus({ preventScroll: true });
  }
  async function rollback() {
    if (!opened || busy) return;
    busy = true;
    try {
      await drafts.hold();
      if (await onrollback(opened.key)) {
        historyOpen = false;
        // The draft was made over the revision left behind: it would hide this one.
        dropDraft();
        drafts.changed(null);
        await drafts.flush();
        await open(opened.key);
        notice = at("theme_builder_rolled_back");
      } else if (dirty) drafts.changed({ builder, css, migrated });
    } finally {
      busy = false;
    }
  }

  const railGroups = $derived(
    THEME_SECTION_GROUPS.map(({ group, sections }) => ({
      heading: at(`theme_builder_group_${group}`),
      items: sections.map((id) => {
        const differs = differsNow(id);
        const fixed: Partial<Record<ThemeSection, string>> = {
          about: at("theme_builder_section_about_line"),
          css: opened?.migrated_from
            ? at("theme_builder_css_line_moved")
            : css.trim()
              ? at("theme_builder_css_line_own")
              : at("theme_builder_css_line_none"),
          compat: at(
            themeCompatOutcome(compat) === "broken"
              ? "appearance_compat_level_broken"
              : "theme_builder_compat_line"
          ),
        };
        return {
          id,
          name: at(`theme_builder_section_${id}`),
          line:
            fixed[id] ??
            (differs ? at("theme_builder_section_differs") : at("theme_builder_section_same")),
          icon: ICONS[id],
          changed: differs,
        };
      }),
    }))
  );
</script>

<svelte:window onkeydowncapture={size.closeLarge} />

{#snippet navToggle()}
  <AdminButton size="sm" data-nav-open onclick={() => (navOpen = !navOpen)}>
    {navOpen ? at("theme_builder_nav_close_menu") : at("theme_builder_nav_open_menu")}
  </AdminButton>
{/snippet}

{#snippet preview()}
  {#if opened}
    <ThemePreview
      {at}
      src={builderPreviewUrl(window.location)}
      {message}
      bind:device={size.device}
      large={size.beside ? { on: size.large, toggle: size.toggle } : undefined}
      top={navFolds ? navToggle : undefined}
    />
  {/if}
{/snippet}

<BuilderShell
  {at}
  open={Boolean(themeKey)}
  ready={Boolean(opened)}
  {title}
  status={!dirty
    ? notice
    : at(
        nameMissing
          ? "theme_builder_name_needed"
          : drafts.failed
            ? "theme_builder_draft_failed"
            : "theme_builder_unsaved"
      )}
  {dirty}
  {busy}
  backLabel={at("theme_builder_back")}
  previewLabel={at("theme_builder_preview")}
  leave={{
    title: at("theme_builder_leave_title"),
    text: at(drafts.failed ? "theme_builder_leave_lost" : "theme_builder_leave_text"),
    stay: at("theme_builder_leave_stay"),
    discard: at("theme_builder_leave_discard"),
  }}
  beside={size.beside}
  previewMode={size.large && size.beside ? "large" : size.wide ? "wide" : undefined}
  bind:previewOpen
  bind:head
  bind:aside
  attributes={{
    "data-theme-editor": themeKey,
    "data-builtin": opened?.builtin,
    "data-step": section,
  }}
  focusOnOpen={!setting}
  {preview}
  onasked={() => void drafts.flush()}
  onleave={onclose}
>
  {#snippet actions()}
    {#if opened && !opened.builtin}
      <AdminButton
        class="cb-head-button"
        title={at("theme_builder_history")}
        aria-label={at("theme_builder_history")}
        onclick={() => (historyOpen = true)}><History size={16} /></AdminButton
      >
      <AdminButton
        class="cb-head-button cb-head-export"
        title={at("theme_builder_export")}
        aria-label={at("theme_builder_export")}
        onclick={() => opened && onexport(opened.key, dirty)}
        ><Download size={16} /><span>{at("theme_builder_export_short")}</span></AdminButton
      >
    {/if}
    <AdminButton
      variant="primary"
      class="cb-head-button"
      disabled={busy || !dirty || nameMissing}
      data-save
      onclick={save}
      ><Save size={16} />{busy
        ? at("btn_saving")
        : opened?.builtin
          ? at("theme_builder_save_own")
          : at("save")}</AdminButton
    >
  {/snippet}
  {#snippet rail()}
    <BuilderRail
      label={at("theme_builder_sections")}
      groups={railGroups}
      current={section}
      compact={size.wide}
      onselect={selectSection}
    />
  {/snippet}
  {#snippet main()}
    {#if failure}<p class="cb-editor-alert" role="alert">{failure}</p>{/if}
    <div
      class="cb-editor-middle"
      tabindex="-1"
      bind:this={middle}
      {@attach revealSetting(setting, "WEBAPP_FAVICON_USE_CUSTOM")}
    >
      <header class="cb-screen-head">
        <div>
          <h2>{at(`theme_builder_section_${section}`)}</h2>
          <p>{at(`theme_builder_section_${section}_about`)}</p>
        </div>
        {#if TAKEN_SECTIONS.includes(section)}
          <AdminButton class="cb-head-button" data-take onclick={() => (taking = true)}
            ><Copy size={16} />{at("theme_builder_take")}</AdminButton
          >
        {/if}
      </header>
      {#if opened?.builtin}
        <p class="cb-note" data-builtin-note>
          {at("theme_builder_builtin_note", { name: baseName })}
        </p>
      {/if}
      {#if section === "about"}
        <ThemeAboutStep
          {at}
          {builder}
          {nameMissing}
          themeKey={opened && !opened.builtin ? opened.key : ""}
          {script}
          onchange={change}
        />
      {:else if section === "colors"}
        <ThemeColorsStep
          {at}
          {builder}
          {base}
          saved={opened?.builder}
          bind:variant
          onchange={change}
        />
      {:else if section === "shape" || section === "surface" || section === "buttons" || section === "progress" || section === "icons"}
        <ThemeParamsStep
          {at}
          {builder}
          {base}
          {variant}
          {baseLooks}
          {section}
          {pictures}
          onbackground={() => selectSection("backdrop")}
          onchange={change}
        />
      {:else if section === "backdrop"}
        <ThemeBackgroundStep
          {at}
          {builder}
          {baseLooks}
          {pictures}
          events={effectEvents}
          onchange={change}
        />
      {:else if section === "type" || section === "motion"}
        <ThemeStyleStep {at} {builder} {baseLooks} {section} {api} onchange={change} />
      {:else if section === "css" || section === "compat"}
        <ThemeCodeStep
          {at}
          {api}
          themeKey={opened?.key || ""}
          {section}
          {css}
          {compat}
          contractUrl={CONTRACT_URL}
          onchange={(value) => (css = value)}
          transparency={{
            value: keyValue(builder, "style.tokens.transparency") as number | undefined,
            onchange: (value) => change(setKey(builder, "style.tokens.transparency", value)),
          }}
          moved={opened?.migrated_from
            ? {
                css: migrated,
                report: opened.migration,
                busy: adopting,
                done: Object.fromEntries(
                  Object.entries(adopted).map(([path, entry]) => [path, entry.kind])
                ),
                onchange: (value) => (migrated = value),
                onpicture: (path) => void adopt(path, "picture"),
                onfont: (path) => void adopt(path, "font"),
                onundo: undoAdopt,
                onsection: selectSection,
              }
            : undefined}
        />
      {:else if section === "nav"}
        <ThemeNavStep
          {at}
          {builder}
          {baseLooks}
          pages={menuPages}
          ondevice={(device) => (size.device = device)}
          onopen={() => (navOpen = true)}
          onchange={change}
        />
      {:else}
        <ThemeScreensStep
          {at}
          {builder}
          {baseLooks}
          {pluginBlocks}
          {pictures}
          {section}
          {setting}
          ondevice={(device) => (size.device = device)}
          onshow={() => (previewOpen = !size.beside)}
          onchange={change}
        />
      {/if}
    </div>
    {#if (fromDraft && dirty) || undoable || sectionChanged}
      <div class="theme-editor-changes">
        {#if fromDraft && dirty}
          <p class="cb-change" data-from-draft>
            <span>{at("theme_builder_draft_opened")}</span>
            <button type="button" data-draft-drop onclick={() => (asking = "draft")}
              ><Undo2 size={15} aria-hidden="true" />{at("theme_builder_draft_drop")}</button
            >
          </p>
        {/if}
        {#if undoable}
          <p class="cb-change" data-section-undo>
            <span role="status">{undoable.words}</span>
            <button type="button" onclick={() => change(undoable.before)}
              ><Undo2 size={15} aria-hidden="true" />{at(
                "theme_builder_screen_preset_undo"
              )}</button
            >
          </p>
        {/if}
        {#if sectionChanged}
          <p class="cb-change" data-differs>
            <span
              ><i class="cb-dot" aria-hidden="true"></i>{at("theme_builder_section_differs")}</span
            >
            <button type="button" data-restore onclick={restoreSection}
              ><Undo2 size={15} aria-hidden="true" />{at("theme_builder_section_restore", {
                name: baseName,
              })}</button
            >
          </p>
        {/if}
      </div>
    {/if}
  {/snippet}
</BuilderShell>

<BuilderConfirm
  {at}
  open={Boolean(asking)}
  title={asking && at(`theme_builder_${asking}_reset_title`)}
  text={asking && at(`theme_builder_${asking}_reset_text`)}
  back={at("theme_builder_css_reset_stay")}
  action={asking && at(`theme_builder_${asking}_reset_action`)}
  danger
  onclose={() => (asking = "")}
  onconfirm={answer}
/>

{#if loadFailed && themeKey}
  <Dialog
    open
    portal
    title={at("theme_builder_load_failed")}
    class="admin-dialog admin-dialog-compact"
    closeLabel={at("close")}
    {onclose}
  >
    <AdminEmptyState role="alert" title={loadFailed}>
      {#snippet actions()}
        <AdminButton size="sm" onclick={() => void open(themeKey)}>{at("retry")}</AdminButton>
      {/snippet}
    </AdminEmptyState>
  </Dialog>
{/if}

<BuilderTakeDialog
  open={taking}
  title={at("theme_builder_take")}
  description={section === "shape"
    ? at("theme_builder_take_hint")
    : at("theme_builder_take_hint_section", { section: at(`theme_builder_section_${section}`) })}
  label={at("theme_builder_take_label")}
  closeLabel={at("close")}
  items={sources.map((theme) => ({ value: theme.key, label: themeTitle(theme) }))}
  current=""
  ontake={(key) => void take(key)}
  onclose={() => (taking = false)}
>
  {#snippet thumb(option)}
    {const theme = $derived(sources.find((entry) => entry.key === option.value))}
    {const tokens = $derived((theme?.tokens || {}) as Record<string, string>)}
    <span
      class="theme-take-thumb"
      style:background={tokens.bg || "var(--admin-bg)"}
      style:border-color={tokens.border || "var(--admin-border)"}
      ><i style:background={tokens.panel || "var(--admin-surface-2)"}></i></span
    >
  {/snippet}
</BuilderTakeDialog>

<Dialog
  open={historyOpen && Boolean(opened)}
  portal
  title={at("theme_builder_history")}
  class="admin-dialog admin-dialog-compact"
  closeLabel={at("close")}
  onclose={() => (historyOpen = false)}
>
  {#if opened}
    <ol class="theme-history" data-history>
      {#each opened.revisions ?? [] as revision, index (revision.digest + index)}
        <li class={{ "is-current": index === 0 }}>
          <strong>{at("theme_builder_revision", { version: revision.version })}</strong>
          {#if revision.saved_at}<small>{savedAt(revision.saved_at)}</small>{/if}
          <small
            >{index === 0
              ? at("theme_builder_revision_current")
              : at("theme_builder_revision_previous")}</small
          >
        </li>
      {/each}
    </ol>
  {/if}
  {#snippet footer()}
    <div class="cb-dialog-actions">
      <AdminButton onclick={() => (historyOpen = false)}>{at("close")}</AdminButton>
      <AdminButton
        variant="primary"
        disabled={busy || (opened?.revisions?.length || 0) < 2}
        data-rollback
        onclick={() => (dirty ? (asking = "rollback") : void rollback())}
        ><Undo2 size={14} />{at("theme_builder_rollback")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<style>
  .theme-editor-changes {
    grid-row: 3;
    min-width: 0;
    max-height: 30dvh;
    overflow: auto;
    overscroll-behavior: contain;
    padding: 0 var(--cb-edge) var(--content-safe-area-bottom, 0px);
    border-top: 1px solid var(--admin-border);
  }
  .theme-editor-changes .cb-change {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .theme-editor-changes button {
    min-width: 0;
    text-align: start;
  }

  .theme-take-thumb {
    display: flex;
    align-items: flex-end;
    width: 100%;
    /* Over the room the library's pictures leave above them. */
    height: calc(100% + 10px);
    margin-top: -10px;
    min-height: 70px;
    padding: 10px;
    box-sizing: border-box;
    border: 1px solid;
  }
  .theme-take-thumb i {
    width: 100%;
    height: 24px;
    border-radius: 6px;
  }
  .theme-history {
    display: grid;
    gap: 8px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .theme-history li {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    padding: 10px 12px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
  }
  .theme-history li.is-current {
    border-color: color-mix(in srgb, var(--accent) 60%, var(--admin-border));
  }
  .theme-history small {
    color: var(--admin-muted);
  }
  .cb-dialog-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
</style>
