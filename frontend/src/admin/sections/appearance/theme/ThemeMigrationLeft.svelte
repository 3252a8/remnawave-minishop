<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { ChevronDown, Images, Type, Undo2 } from "$components/ui/icons.js";
  import {
    migrationItems,
    migrationSection,
    type MigrationItem,
    type MigrationReport,
  } from "$lib/admin/themeMigration";
  import type { ThemeSection } from "$lib/admin/themeEditor";
  import type { Translate } from "$lib/webapp/types";

  // What a theme moved from the older format could not turn into settings, in plain
  // words: the rules it is about only in the detail. In the editor the owner moves a
  // picture into «Background» or a font into a role, one click each, with an undo.
  let {
    at,
    report,
    actions,
  }: {
    at: Translate;
    report: MigrationReport | null | undefined;
    /** The editor's actions; the window before the move lists only. */
    actions?: {
      busy: string;
      /** Files moved by the owner, until they undo it. */
      done: Record<string, "picture" | "font">;
      onpicture: (path: string) => void;
      onfont: (path: string) => void;
      onundo: (path: string) => void;
      onsection: (section: ThemeSection) => void;
    };
  } = $props();

  const items = $derived(migrationItems(report));

  function sectionName(item: MigrationItem): string {
    const section = migrationSection(item);
    return section
      ? at(`theme_builder_section_${section}`)
      : at(`theme_migrate_section_${item.section}`, {}, item.section);
  }
  function text(item: MigrationItem): string {
    return at(`theme_migrate_left_${item.code}`, { name: item.name });
  }
</script>

{#if items.length}
  <ul class="theme-migrate-left" data-migration-left>
    {#each items as item, index (item.code + item.section + item.name + index)}
      {const section = $derived(migrationSection(item))}
      <li data-left={item.code}>
        <div class="left-head">
          <strong>{text(item)}</strong>
          <small
            >{sectionName(item)}{#if item.code !== "script" && item.code !== "own_font"}{" · "}{at(
                "theme_migrate_count",
                { count: item.count }
              )}{/if}</small
          >
        </div>
        {#if item.code === "script" && item.description}
          <p class="left-note">{item.description}</p>
        {/if}
        {#if actions}
          <div class="left-actions">
            {#if item.code === "script" && item.similar_effect}
              <AdminButton size="sm" variant="ghost" onclick={() => actions.onsection("backdrop")}
                >{at("theme_migrate_similar")}</AdminButton
              >
            {/if}
            {#if item.code === "background_image" || item.code === "own_font"}
              {const kind = $derived(item.code === "own_font" ? "font" : "picture")}
              <!-- The same words on several buttons: the name of the file tells them apart. -->
              {const several = $derived((item.files?.length ?? 0) > 1)}
              {#each item.files ?? [] as path (path)}
                {#if actions.done[path]}
                  <span class="left-done" data-adopted={path}
                    >{at(
                      kind === "font" ? "theme_migrate_done_font" : "theme_migrate_done_backdrop"
                    )}
                    <AdminButton size="sm" variant="ghost" onclick={() => actions.onundo(path)}
                      ><Undo2 size={14} />{at("theme_migrate_undo")}</AdminButton
                    ></span
                  >
                {:else}
                  <AdminButton
                    size="sm"
                    disabled={Boolean(actions.busy)}
                    data-adopt={path}
                    title={path}
                    onclick={() =>
                      kind === "font" ? actions.onfont(path) : actions.onpicture(path)}
                    >{#if kind === "font"}<Type size={14} />{at(
                        "theme_migrate_to_font"
                      )}{:else}<Images size={14} />{at(
                        "theme_migrate_to_backdrop"
                      )}{/if}{#if several}<span class="left-file">{path.split("/").pop()}</span
                      >{/if}</AdminButton
                  >
                {/if}
              {/each}
            {/if}
            {#if section && item.code !== "script"}
              <AdminButton size="sm" variant="ghost" onclick={() => actions.onsection(section)}
                >{at("theme_migrate_open_section", { section: sectionName(item) })}</AdminButton
              >
            {/if}
          </div>
        {/if}
        {#if item.selectors?.length}
          <details class="left-detail">
            <summary
              ><ChevronDown size={14} aria-hidden="true" />{at("theme_migrate_rules")}</summary
            >
            <code>{(item.selectors ?? []).join("\n")}</code>
          </details>
        {/if}
      </li>
    {/each}
  </ul>
{:else}
  <p class="left-none" data-migration-left-none>{at("theme_migrate_left_none")}</p>
{/if}

<style>
  .theme-migrate-left {
    display: grid;
    gap: 8px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .theme-migrate-left li {
    display: grid;
    gap: 6px;
    padding: 10px 12px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
  }
  .left-head {
    display: grid;
    gap: 2px;
  }
  .left-head strong {
    font-size: 13.5px;
    font-weight: 600;
  }
  .left-head small,
  .left-note,
  .left-none {
    margin: 0;
    color: var(--admin-muted);
    font-size: 12.5px;
  }
  .left-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .left-actions:empty {
    display: none;
  }
  .left-file {
    color: var(--admin-muted);
    font-weight: 500;
  }
  .left-done {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12.5px;
  }
  .left-detail summary {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    color: var(--admin-muted);
    font-size: 12.5px;
    cursor: pointer;
  }
  .left-detail[open] summary :global(svg) {
    transform: rotate(180deg);
  }
  .left-detail code {
    display: block;
    margin-top: 6px;
    padding: 8px;
    overflow-x: auto;
    white-space: pre;
    border-radius: 8px;
    background: var(--admin-surface-2);
    font-size: 12px;
  }
</style>
