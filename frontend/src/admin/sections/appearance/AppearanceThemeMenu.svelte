<script lang="ts">
  import { getThemesStore } from "$lib/admin/context";
  import type { ThemeInstallation } from "$lib/admin/stores/themeLibraryStore.svelte";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import {
    Check,
    Download,
    Eye,
    Palette,
    RefreshCw,
    RotateCcw,
    Sliders,
    Trash2,
  } from "$components/ui/icons.js";
  import BuilderCardMenu from "../../builder/BuilderCardMenu.svelte";

  // «⋮» of a theme of the library: what the gear's window held besides the
  // old editor — the package's actions and where it came from. The style is set in
  // the theme editor («Customize»), nothing of it is here.
  let {
    at,
    title,
    themeKey,
    source,
    installation,
    imported,
    active,
    useInAdmin,
    schemes = [],
    scheme = "",
    blocked,
    oncapture,
    onexport,
    onupdate,
    onmigrate,
    onresetlook,
    onremove,
  }: {
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    title: string;
    themeKey: string;
    /** Where the theme came from, as the library names it. */
    source: string;
    installation?: ThemeInstallation;
    /** Installed by the shop, so it can be removed. */
    imported: boolean;
    active: boolean;
    useInAdmin: boolean;
    /** The schemes the theme has; with both it opens in `scheme`, chosen here. */
    schemes?: string[];
    scheme?: string;
    blocked: boolean;
    oncapture: () => Promise<void>;
    onexport: () => void;
    onupdate: () => void;
    /** «Move into the editor»: a new theme the author's updates do not reach. */
    onmigrate?: () => void;
    /** Drops the owner's colours set before the theme got the editor's settings. */
    onresetlook?: () => void;
    onremove: () => void;
  } = $props();
  const store = getThemesStore();
  const library = store.library;
  let capturing = $state(false);
  const label = $derived(at("appearance_menu_named", { theme: title }));

  async function capture() {
    capturing = true;
    try {
      await oncapture();
      library.notify(at("appearance_preview_saved", {}, "Preview saved."));
    } catch {
      library.notify(at("appearance_preview_save_failed", {}, "Could not save preview."));
    } finally {
      capturing = false;
    }
  }
  async function rollback() {
    if (await library.mutate(themeKey, "rollback")) library.notify(at("theme_builder_rolled_back"));
  }
  async function setScheme(next: string) {
    store.setThemeVariant(themeKey, next);
    await store.saveThemes();
  }
  async function setAdminUse(on: boolean) {
    store.toggleAdminUse(themeKey, on);
    await store.saveThemes();
  }
</script>

<BuilderCardMenu {label} title={at("appearance_menu")}>
  {#snippet children(close)}
    <p class="cb-card-menu-note" data-theme-source>{source}</p>
    {#if installation?.metadata?.author}<p class="cb-card-menu-note">
        {at("appearance_author", { name: installation.metadata.author.name }, "Author: {name}")}
      </p>{/if}
    {#if installation?.metadata?.license}<p class="cb-card-menu-note">
        {at("appearance_license", { license: installation.metadata.license }, "License: {license}")}
      </p>{/if}
    <AdminButton
      class="cb-card-menu-item"
      variant="ghost"
      disabled={blocked || capturing}
      onclick={() => {
        close();
        void capture();
      }}><Eye size={15} />{at("appearance_capture_preview", {}, "Save preview")}</AdminButton
    >
    <AdminButton
      class="cb-card-menu-item"
      variant="ghost"
      disabled={blocked}
      onclick={() => {
        close();
        onexport();
      }}><Download size={15} />{at("appearance_export", {}, "Download")}</AdminButton
    >
    {#if installation?.source?.url}<AdminButton
        class="cb-card-menu-item"
        variant="ghost"
        disabled={blocked}
        onclick={() => {
          close();
          onupdate();
        }}
        ><RefreshCw size={15} />{at(
          "appearance_check_update",
          {},
          "Check for updates"
        )}</AdminButton
      >{/if}
    {#if onmigrate}<AdminButton
        class="cb-card-menu-item"
        variant="ghost"
        disabled={blocked}
        data-theme-migrate-open
        onclick={() => {
          close();
          onmigrate();
        }}><Sliders size={15} />{at("theme_migrate_open")}</AdminButton
      >{/if}
    {#if onresetlook}<AdminButton
        class="cb-card-menu-item"
        variant="ghost"
        disabled={blocked}
        data-theme-look-reset
        onclick={() => {
          close();
          onresetlook();
        }}><Palette size={15} />{at("theme_look_drop")}</AdminButton
      >{/if}
    {#if installation?.can_rollback}<AdminButton
        class="cb-card-menu-item"
        variant="ghost"
        disabled={blocked}
        onclick={() => {
          close();
          void rollback();
        }}
        ><RotateCcw size={15} />{at(
          "appearance_rollback",
          {},
          "Restore previous version"
        )}</AdminButton
      >{/if}
    <AdminButton
      class="cb-card-menu-item"
      variant="ghost"
      disabled={blocked}
      aria-pressed={useInAdmin}
      data-theme-admin-use
      onclick={() => {
        close();
        void setAdminUse(!useInAdmin);
      }}
      >{#if useInAdmin}<Check size={15} />{:else}<span class="menu-gap"></span>{/if}{at(
        "themes_use_in_admin",
        {},
        "Use in admin panel"
      )}</AdminButton
    >
    {#if schemes.includes("dark") && schemes.includes("light")}
      {#each ["dark", "light"] as option (option)}
        <AdminButton
          class="cb-card-menu-item"
          variant="ghost"
          disabled={blocked}
          aria-pressed={scheme === option}
          data-theme-scheme={option}
          onclick={() => {
            close();
            if (scheme !== option) void setScheme(option);
          }}
          >{#if scheme === option}<Check size={15} />{:else}<span class="menu-gap"></span>{/if}{at(
            `appearance_menu_opens_${option}`
          )}</AdminButton
        >
      {/each}
    {/if}
    {#if imported}
      <AdminButton
        class="cb-card-menu-item cb-card-menu-danger"
        variant="dangerSoft"
        disabled={blocked || active}
        title={active ? at("appearance_demo_remove_active") : undefined}
        onclick={() => {
          close();
          onremove();
        }}><Trash2 size={15} />{at("appearance_demo_remove", {}, "Remove theme")}</AdminButton
      >
    {/if}
  {/snippet}
</BuilderCardMenu>

<style>
  .menu-gap {
    display: inline-block;
    width: 15px;
  }
</style>
