<script lang="ts">
  import { AdminBadge } from "$components/patterns/admin/index.js";
  import type { AdminApi } from "$lib/admin/checkoutLayoutsApi";
  import {
    themeCompatLabel,
    themeCompatOutcome,
    themeCompatVariant,
    type ThemeCompatSummary,
  } from "$lib/admin/themeCompat";
  import type { ThemeSection } from "$lib/admin/themeEditor";
  import type { MigrationReport } from "$lib/admin/themeMigration";
  import type { Translate } from "$lib/webapp/types";
  import ThemeCssField from "./ThemeCssField.svelte";
  import ThemeMigrationLeft from "./ThemeMigrationLeft.svelte";
  import ThemeTransparencyRow from "./ThemeTransparencyRow.svelte";

  // The theme's own CSS, for what the settings do not offer, and what the theme
  // depends on: a theme of the editor is of contract 2, its CSS lies in theme.custom.
  // A theme moved from the older format also has the sheet it brought, under the
  // settings, and the list of what did not become settings.
  let {
    at,
    api,
    themeKey,
    section,
    css,
    compat = null,
    contractUrl,
    onchange,
    transparency,
    moved,
  }: {
    at: Translate;
    /** The check of a sheet reads the files of the theme `themeKey`. */
    api: AdminApi;
    themeKey: string;
    section: "css" | "compat";
    css: string;
    /** The check of the saved revision: the same words as on the theme's card. */
    compat?: ThemeCompatSummary | null;
    /** The documentation of the theme contract. */
    contractUrl: string;
    onchange: (css: string) => void;
    /** The number --theme-transparency gives the theme's CSS, offered when it reads it. */
    transparency?: { value: number | undefined; onchange: (value: number | undefined) => void };
    /** A theme moved from the older format: its sheet, the report and the actions. */
    moved?: {
      css: string;
      report: MigrationReport | null | undefined;
      busy: string;
      done: Record<string, "picture" | "font">;
      onchange: (css: string) => void;
      onpicture: (path: string) => void;
      onfont: (path: string) => void;
      onundo: (path: string) => void;
      onsection: (section: ThemeSection) => void;
    };
  } = $props();

  const outcome = $derived(themeCompatOutcome(compat));
  const rules = $derived(((css + (moved?.css || "")).match(/\{/g) || []).length);
</script>

{#if section === "css"}
  <section class="cb-card" data-section="css">
    <h3>{at("theme_builder_css")}</h3>
    <div class="cb-card-body">
      <ThemeCssField
        {at}
        {api}
        {themeKey}
        label={at("theme_builder_css")}
        value={css}
        placeholder={'[data-part="home.subscription"] {\n  border-width: 2px;\n}'}
        {onchange}
      />
      <p class="cb-note">
        {at("theme_builder_css_hint")}
        <a href={contractUrl} target="_blank" rel="noopener noreferrer" data-contract-link
          >{at("theme_builder_css_parts")}</a
        >
      </p>
    </div>
  </section>
  {#if transparency && `${css}${moved?.css ?? ""}`.includes("--theme-transparency")}
    <section class="cb-card cb-rows" data-section="transparency">
      <h3>{at("theme_builder_transparency")}</h3>
      <ThemeTransparencyRow {at} {...transparency} />
    </section>
  {/if}
  {#if moved}
    <section class="cb-card" data-section="migrated-css">
      <h3>{at("theme_migrate_css")}</h3>
      <div class="cb-card-body">
        <p class="cb-note">{at("theme_migrate_css_hint")}</p>
        <ThemeCssField
          {at}
          {api}
          {themeKey}
          label={at("theme_migrate_css")}
          value={moved.css}
          moved
          onchange={moved.onchange}
        />
      </div>
    </section>
    <section class="cb-card" data-section="migration-left">
      <h3>{at("theme_migrate_left_title")}</h3>
      <div class="cb-card-body">
        <ThemeMigrationLeft
          {at}
          report={moved.report}
          actions={{
            busy: moved.busy,
            done: moved.done,
            onpicture: moved.onpicture,
            onfont: moved.onfont,
            onundo: moved.onundo,
            onsection: moved.onsection,
          }}
        />
      </div>
    </section>
  {/if}
{:else}
  <section class="cb-card" data-section="compat">
    <h3>{at("theme_builder_compat_title")}</h3>
    <div class="cb-card-body">
      {#if compat && outcome === "broken"}
        <div
          ><AdminBadge variant={themeCompatVariant(compat)} wrap
            >{themeCompatLabel(at, compat)}</AdminBadge
          ></div
        >
      {/if}
      <p class="cb-note" data-compat-outcome={outcome}>
        {outcome === "fine"
          ? at("theme_builder_compat_text")
          : at(`theme_builder_compat_${outcome}`, { count: compat?.counts?.unprotected ?? 0 })}
      </p>
      <p class="cb-note" data-css-rules>
        {rules
          ? at("theme_builder_compat_css", { count: rules })
          : at("theme_builder_compat_no_css")}
      </p>
      <a class="cb-note" href={contractUrl} target="_blank" rel="noopener noreferrer"
        >{at("theme_builder_compat_docs")}</a
      >
    </div>
  </section>
{/if}
