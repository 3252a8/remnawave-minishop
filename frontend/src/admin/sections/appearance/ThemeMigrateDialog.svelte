<script lang="ts">
  import { AdminButton, AdminField, AdminKpiTile } from "$components/patterns/admin/index.js";
  import { Dialog, Input } from "$components/ui/index.js";
  import { RefreshCw, Sliders, TriangleAlert } from "$components/ui/icons.js";
  import type { AdminApi } from "$lib/admin/checkoutLayoutsApi";
  import { adminLoadErrorMessage } from "$lib/admin/errors";
  import {
    migrateTheme,
    migrationName,
    readThemeMigration,
    type MigrationPreview,
  } from "$lib/admin/themeMigration";
  import { changedElsewhere } from "$lib/admin/themeBuilderApi";
  import { copiedName } from "$lib/builder/draft";
  import { BUILDER_NAME_LIMIT } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";
  import ThemeMigrationLeft from "./theme/ThemeMigrationLeft.svelte";

  // «Move into the editor»: what a theme of the older format gives as settings and what
  // stays in its CSS, before the new theme is made. The original and the active theme
  // stay as they are.
  let {
    at,
    api,
    themeKey,
    title,
    library,
    names,
    onmigrated,
    onclose,
  }: {
    at: Translate;
    api: AdminApi;
    themeKey: string;
    title: string;
    /** The library the new theme goes into: read again when another tab changed it. */
    library: { readonly generation: number; refresh: () => Promise<void> };
    /** The names of the shop's themes: a new name never repeats one. */
    names: string[];
    onmigrated: (key: string) => void | Promise<void>;
    onclose: () => void;
  } = $props();

  let preview = $state.raw<MigrationPreview | null>(null);
  /** Why the theme could not be read. */
  let failed = $state("");
  let busy = $state(false);
  let failure = $state("");
  let name = $state("");
  const report = $derived(preview?.report);

  async function load() {
    failed = "";
    try {
      preview = await readThemeMigration(api, themeKey);
      const base = preview.name || title;
      name = migrationName(
        (n) =>
          copiedName(
            base,
            (name) =>
              n === 1
                ? at("theme_migrate_name", { name })
                : at("theme_migrate_name_n", { name, n }),
            BUILDER_NAME_LIMIT
          ),
        names
      );
    } catch (cause) {
      failed = adminLoadErrorMessage(cause, at, at("theme_migrate_load_failed"));
    }
  }
  $effect(() => {
    void themeKey;
    preview = null;
    void load();
  });

  async function migrate() {
    if (busy || !name.trim()) return;
    busy = true;
    failure = "";
    try {
      const step = () => migrateTheme(api, themeKey, name.trim(), library.generation);
      const key = await step().catch(async (cause) => {
        if (!changedElsewhere(cause)) throw cause;
        await library.refresh();
        return step();
      });
      await onmigrated(key);
    } catch (cause) {
      failure = adminLoadErrorMessage(cause, at, at("theme_migrate_failed"));
    } finally {
      busy = false;
    }
  }
</script>

<Dialog
  open
  portal
  mobileFullscreen
  class="admin-dialog theme-migrate-dialog"
  title={at("theme_migrate_title", { theme: title })}
  description={at("theme_migrate_hint")}
  closeLabel={at("close")}
  {onclose}
>
  <div class="theme-migrate" data-theme-migrate={themeKey}>
    {#if failed}
      <div class="theme-migrate-message" role="alert">
        <TriangleAlert size={20} aria-hidden="true" />
        <strong>{failed}</strong>
        <AdminButton size="sm" onclick={load}><RefreshCw size={14} />{at("retry")}</AdminButton>
      </div>
    {:else if !report}
      <div class="theme-migrate-message" role="status">{at("theme_migrate_loading")}</div>
    {:else}
      <div class="theme-migrate-tiles">
        <AdminKpiTile
          label={at("theme_migrate_taken")}
          value={report.settings}
          hint={at("theme_migrate_taken_hint")}
          tone="success"
        />
        <AdminKpiTile
          label={at("theme_migrate_replaced")}
          value={report.replaced}
          hint={at("theme_migrate_replaced_hint")}
          tone="info"
        />
        <AdminKpiTile
          label={at("theme_migrate_remaining")}
          value={report.remaining}
          hint={at("theme_migrate_remaining_hint")}
          tone={report.remaining ? "warning" : "success"}
        />
      </div>
      <section class="theme-migrate-part">
        <h3>{at("theme_migrate_left_title")}</h3>
        <ThemeMigrationLeft {at} {report} />
      </section>
      <AdminField label={at("theme_builder_name")}
        ><Input bind:value={name} maxlength={BUILDER_NAME_LIMIT} data-migrate-name /></AdminField
      >
      <p class="theme-migrate-note">{at("theme_migrate_keeps")}</p>
      {#if failure}<p class="theme-migrate-error" role="alert">{failure}</p>{/if}
    {/if}
  </div>
  {#snippet footer()}
    <div class="theme-migrate-actions">
      <AdminButton onclick={onclose}>{at("cancel")}</AdminButton>
      <AdminButton
        variant="primary"
        disabled={busy || !report || !name.trim()}
        data-migrate
        onclick={() => void migrate()}
        ><Sliders size={14} />{busy ? at("theme_migrate_busy") : at("theme_migrate")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<style>
  :global(.dialog-card.admin-dialog.theme-migrate-dialog) {
    width: min(720px, calc(100vw - 32px));
  }
  .theme-migrate {
    display: grid;
    gap: 14px;
  }
  .theme-migrate-message {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  .theme-migrate-tiles {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 8px;
  }
  .theme-migrate-part {
    display: grid;
    gap: 8px;
  }
  .theme-migrate-part h3 {
    margin: 0;
    font-size: 14px;
  }
  .theme-migrate-note {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
  }
  .theme-migrate-error {
    margin: 0;
    color: var(--danger);
    font-size: 13px;
  }
  .theme-migrate-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
</style>
