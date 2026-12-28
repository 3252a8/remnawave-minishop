<script lang="ts">
  import { onMount } from "svelte";
  import {
    AdminBadge,
    AdminButton,
    AdminListToolbar,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import { Dialog, Input, Tabs } from "$components/ui/index.js";
  import {
    ArrowLeft,
    ArrowRight,
    ChevronDown,
    ExternalLink,
    Merge,
    RefreshCw,
    TriangleAlert,
  } from "$components/ui/icons.js";
  import { getAdminApi } from "$lib/admin/context";
  import { atPlural } from "$lib/admin/plural";
  import { themeReportHref } from "$lib/admin/themeCompat";
  import { localizedThemeName } from "$lib/webapp/themeStyle";
  import type { components } from "$lib/api/openapi.generated";
  import { unwrap } from "$lib/webapp/publicApi";

  type Changes = components["schemas"]["UpdateChanges"];
  type ThemeWarning = components["schemas"]["ThemeUpdateWarning"];
  type Props = {
    at: (key: string, params?: Record<string, unknown>) => string;
    current: string;
    release: components["schemas"]["Release"];
    onclose: () => void;
  };
  let { at, current, release, onclose }: Props = $props();

  const api = getAdminApi();
  const gitlab = "https://gitlab.com/3252a8/remnawave-minishop/-";
  const github = "https://github.com/3252a8/remnawave-minishop";
  const headings: Record<string, string> = $derived({
    upgrade: at("core_update_changes_upgrade"),
    added: at("core_update_changes_added"),
    changed: at("core_update_changes_changed"),
    fixed: at("core_update_changes_fixed"),
    performance: at("core_update_changes_performance"),
    docs: at("core_update_changes_docs"),
  });
  const statusMessages = $derived({
    behind: at("core_update_changes_behind"),
    identical: at("core_update_changes_identical"),
    diverged: at("core_update_changes_diverged"),
  });
  let changes = $state.raw<Changes | null>(null);
  let failed = $state(false);
  let view = $state("notes");
  let term = $state("");
  let category = $state("all");
  let body = $state<HTMLDivElement>();
  const base = $derived(changes?.base ?? current.match(/\+g([0-9a-f]{7,40})$/)?.[1]);
  const entries = $derived(changes?.entries ?? []);
  const commits = $derived(changes?.commits ?? []);
  const query = $derived(term.trim().toLowerCase());
  const sections = $derived(
    Object.keys(headings).filter((key) => entries.some((entry) => entry.category === key))
  );
  const options = $derived([
    { value: "all", label: at("core_update_changes_all") },
    ...sections.map((key) => ({ value: key, label: headings[key] })),
  ]);
  const rank = $derived(new Map(commits.map((commit, index) => [commit.revision, index])));
  const notes = $derived(
    entries
      .filter(
        (entry) =>
          (category === "all" || category === entry.category) &&
          matches(entry.text, entry.revisions, entry.pulls)
      )
      .map((entry) => {
        const first =
          entry.category === "upgrade"
            ? entry.text
            : (entry.text.match(/^.+?[.!?](?=\s+\S)/u)?.[0] ?? entry.text);
        return {
          ...entry,
          first,
          details: entry.text.slice(first.length).trim(),
          order:
            entry.category === "upgrade"
              ? -1
              : Math.min(
                  commits.length,
                  ...entry.revisions.map((sha) => rank.get(sha) ?? commits.length)
                ),
        };
      })
      .sort((a, b) => a.order - b.order)
  );
  const variants: Record<string, "warning" | "success" | "info" | "muted"> = {
    upgrade: "warning",
    added: "success",
    fixed: "info",
    performance: "muted",
    docs: "muted",
    changed: "muted",
  };

  const filtered = $derived(
    commits.filter((commit) =>
      matches(commit.title, [commit.revision], commit.pull ? [commit.pull] : [])
    )
  );

  function matches(text: string, revisions: string[], pulls: number[]) {
    return (
      !query ||
      [text, ...revisions, ...pulls.map((n) => "PR #" + n)].some((value) =>
        value.toLowerCase().includes(query)
      )
    );
  }

  const language = $derived(at("period_plural_locale"));

  function plainName(theme: ThemeWarning): string {
    return localizedThemeName(theme, language) || theme.key;
  }

  function themeName(theme: ThemeWarning): string {
    const name = plainName(theme);
    return theme.active ? at("core_update_changes_theme_active", { theme: name }) : name;
  }

  function themeLine(theme: ThemeWarning): string {
    const name = themeName(theme);
    return theme.lost_total
      ? atPlural(at, "core_update_changes_theme_lost", theme.lost_total, { theme: name })
      : at("core_update_changes_theme_level", {
          theme: name,
          level: at(`appearance_compat_level_${theme.level_after}`),
        });
  }

  function reset() {
    term = "";
    category = "all";
  }

  $effect(() => {
    void view;
    void category;
    void query;
    body?.closest(".scroll-area__viewport")?.scrollTo(0, 0);
  });

  async function load() {
    failed = false;
    try {
      changes = unwrap(
        await api("/admin/core-updates/changes", {
          method: "POST",
          body: JSON.stringify({ tag: release.tag, revision: release.revision }),
        })
      ).changes;
      if (!changes.entries?.length) view = "commits";
    } catch {
      failed = true;
    }
  }

  onMount(() => {
    void load();
  });
</script>

{#snippet sources(revisions: string[], pulls: number[], kind?: string)}
  {#if kind || revisions.length || pulls.length}
    <div class="sources">
      {#each revisions as sha (sha)}
        <a
          href={gitlab + "/commit/" + sha}
          target="_blank"
          rel="noopener noreferrer"
          title={sha}
          aria-label={at("core_update_changes_commit", { sha: sha.slice(0, 8) })}
        >
          <code>{sha.slice(0, 8)}</code><ExternalLink size={12} aria-hidden="true" />
        </a>
      {/each}
      {#if kind}
        <AdminBadge variant={variants[kind]} wrap>
          {#if kind === "upgrade"}<TriangleAlert size={13} aria-hidden="true" />{/if}
          {headings[kind]}
        </AdminBadge>
      {/if}
      {#each pulls as number (number)}
        <a href={github + "/pull/" + number} target="_blank" rel="noopener noreferrer">
          <Merge size={13} aria-hidden="true" />PR #{number}
        </a>
      {/each}
    </div>
  {/if}
{/snippet}

{#snippet empty()}
  <div class="message" role="status">
    <strong>{at("core_update_changes_no_results")}</strong>
    <AdminButton onclick={reset}>{at("core_update_changes_reset")}</AdminButton>
  </div>
{/snippet}

<Tabs.Root bind:value={view} onValueChange={reset}>
  <Dialog
    open
    portal
    mobileFullscreen
    class="admin-dialog update-changes"
    title={at("core_update_changes_title")}
    closeLabel={at("close")}
    {onclose}
  >
    {#snippet headerContent()}
      <h2>{at("core_update_changes_title")}</h2>
      <div class="range" dir="ltr">
        <code title={current}>{base?.slice(0, 8) ?? current}</code>
        <ArrowRight size={14} aria-hidden="true" />
        <code title={release.revision}>{release.revision.slice(0, 8)}</code>
        <span>{release.tag}</span>
      </div>
      {#if changes?.status === "ahead"}
        <div class="tools">
          {#if entries.length}
            <Tabs.List
              class="admin-tabs-list change-views"
              aria-label={at("core_update_changes_title")}
            >
              <Tabs.Trigger class="admin-tabs-trigger" value="notes"
                >{at("core_update_changes_notes")} · {entries.length}</Tabs.Trigger
              >
              <Tabs.Trigger class="admin-tabs-trigger" value="commits"
                >{at("core_update_changes_commits")} · {commits.length}</Tabs.Trigger
              >
            </Tabs.List>
          {/if}
          <AdminListToolbar class="changes-filters">
            {#snippet search()}
              <Input
                type="search"
                bind:value={term}
                aria-label={at("core_update_changes_search")}
                placeholder={at("core_update_changes_search")}
              />
            {/snippet}
            {#snippet searchActions()}
              {#if view === "notes" && sections.length > 1}
                <AdminSelect
                  bind:value={category}
                  items={options}
                  ariaLabel={at("core_update_changes_filter")}
                />
              {/if}
            {/snippet}
          </AdminListToolbar>
        </div>
      {/if}
    {/snippet}

    <div class="history" bind:this={body}>
      {#if failed}
        <div class="message" role="alert">
          <TriangleAlert size={22} aria-hidden="true" />
          <strong>{at("core_update_changes_error")}</strong>
          <AdminButton onclick={load}
            ><RefreshCw size={15} />{at("core_update_changes_retry")}</AdminButton
          >
        </div>
      {:else if !changes}
        <div class="message" role="status">{at("core_update_changes_loading")}</div>
      {:else if changes.status !== "ahead"}
        <div class="message" role="status">{statusMessages[changes.status]}</div>
      {:else}
        {#if changes.themes?.length}
          <section class="themes" aria-label={at("core_update_changes_themes")}>
            <AdminBadge variant="warning" wrap>
              <TriangleAlert size={13} aria-hidden="true" />{at("core_update_changes_themes")}
            </AdminBadge>
            <ul>
              {#each changes.themes as theme (theme.key)}
                <li data-theme-warning={theme.key}>
                  <div>{themeLine(theme)}</div>
                  {#each theme.lost as item (item.name)}
                    <div class="lost">
                      <code>{item.name}</code>
                      <span
                        >{item.since
                          ? at("core_update_changes_theme_removed", {
                              since: item.since,
                              reason: item.reason,
                            })
                          : at("core_update_changes_theme_gone")}</span
                      >
                    </div>
                  {/each}
                  <a href={themeReportHref(window.location.href, theme.key)}
                    >{at("core_update_changes_theme_report", { theme: plainName(theme) })}</a
                  >
                </li>
              {/each}
            </ul>
          </section>
        {/if}
        <Tabs.Content value="notes">
          <ul>
            {#each notes as item (item.text)}
              <li>
                {@render sources(item.revisions, item.pulls, item.category)}
                <div>{item.first}</div>
                {#if item.details}
                  <details open={!!query && item.details.toLowerCase().includes(query)}>
                    <summary>
                      <ChevronDown size={15} aria-hidden="true" />
                      <span class="more">{at("core_update_changes_details")}</span>
                      <span class="less">{at("core_update_changes_hide")}</span>
                    </summary>
                    <div class="detail-copy">{item.details}</div>
                  </details>
                {/if}
              </li>
            {/each}
          </ul>
          {#if !notes.length}{@render empty()}{/if}
        </Tabs.Content>
        <Tabs.Content value="commits">
          {#if !entries.length}
            <p role="status"
              >{at(
                changes.entries === null
                  ? "core_update_changes_no_file"
                  : "core_update_changes_no_notes"
              )}</p
            >
          {/if}
          {#if changes.total > commits.length}
            <p>{at("core_update_changes_limit", { shown: commits.length, total: changes.total })}</p
            >
          {/if}
          <ul>
            {#each filtered as commit (commit.revision)}
              <li
                >{commit.title}{@render sources(
                  [commit.revision],
                  commit.pull ? [commit.pull] : []
                )}</li
              >
            {/each}
          </ul>
          {#if !filtered.length}{@render empty()}{/if}
        </Tabs.Content>
      {/if}
    </div>
    {#snippet footer()}
      <div class="actions">
        {#if base}
          <a
            href={gitlab + "/compare/" + base + "..." + release.revision}
            target="_blank"
            rel="noopener noreferrer"
          >
            {at("core_update_changes_compare")}<ExternalLink size={14} aria-hidden="true" />
          </a>
        {/if}
        <AdminButton onclick={onclose}
          ><ArrowLeft size={15} />{at("core_update_changes_back")}</AdminButton
        >
      </div>
    {/snippet}
  </Dialog>
</Tabs.Root>

<style>
  @media (min-width: 721px) {
    :global(.admin-dialog.update-changes) {
      width: min(100%, 680px);
      height: min(100%, 760px);
    }
  }
  :global(.update-changes > .dialog-head) {
    grid-template-columns: minmax(0, 1fr);
  }
  :global(.update-changes > .dialog-head > *) {
    grid-area: 1 / 1;
  }
  :global(.update-changes .dialog-close-button) {
    justify-self: end;
  }
  h2,
  .range {
    padding-right: 52px;
  }
  .history,
  .tools,
  .actions,
  .range {
    min-width: 0;
  }
  .range,
  .actions,
  .sources,
  a {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .range,
  .sources,
  .actions {
    flex-wrap: wrap;
  }
  .range {
    margin-top: 6px;
    color: var(--admin-muted);
    font-size: 13px;
    overflow-wrap: anywhere;
  }
  .range span {
    padding-left: 8px;
    border-left: 1px solid var(--admin-border);
  }
  .tools {
    display: grid;
    gap: 10px;
    margin-top: 16px;
  }
  .tools :global(.change-views) {
    justify-self: start;
  }
  .tools :global(.changes-filters) {
    padding: 0;
    border: 0;
    background: transparent;
    box-shadow: none;
  }
  .tools :global(input) {
    flex: 1;
    min-width: 0;
  }
  .tools :global(.admin-select-trigger) {
    width: auto;
    max-width: 50%;
  }
  .history {
    font-size: 14px;
    line-height: 1.55;
    overflow-wrap: anywhere;
  }
  p,
  summary {
    font-size: 13px;
    color: var(--admin-muted);
  }
  summary {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    cursor: pointer;
    min-height: 30px;
    font-weight: 500;
    list-style: none;
  }
  summary::-webkit-details-marker {
    display: none;
  }
  summary:hover,
  summary:focus-visible {
    color: var(--admin-text);
  }
  details[open] summary :global(svg) {
    transform: rotate(180deg);
  }
  details[open] .more,
  details:not([open]) .less {
    display: none;
  }
  .detail-copy {
    margin-block: 4px 8px;
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li + li {
    margin-top: 10px;
    padding-top: 12px;
    border-top: 1px solid var(--admin-border);
  }
  .sources {
    gap: 4px 10px;
    margin-block: 0 4px;
  }
  a {
    display: inline-flex;
    gap: 4px;
    min-height: 28px;
    font-size: 13px;
    font-weight: 500;
    text-decoration: none;
    color: var(--accent);
  }
  .sources a:has(code) {
    color: var(--admin-text);
    font-weight: 600;
  }
  .sources code {
    font-size: 14px;
  }
  a:hover,
  a:focus-visible {
    text-decoration: underline;
  }
  .themes {
    display: grid;
    gap: 8px;
    justify-items: start;
    margin-bottom: 14px;
    padding: 12px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
  }
  .themes ul {
    width: 100%;
  }
  .lost {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 10px;
    font-size: 13px;
    color: var(--admin-muted);
  }
  .lost code {
    color: var(--admin-text);
  }
  .message {
    display: grid;
    gap: 12px;
    justify-items: center;
    text-align: center;
    color: var(--admin-muted);
    margin-block: 24px;
  }
  .actions {
    justify-content: space-between;
    padding-top: 12px;
    border-top: 1px solid var(--admin-border);
  }
  .actions :global(button) {
    margin-left: auto;
  }
  @media (max-width: 720px) {
    .tools :global(.change-views) {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      justify-self: stretch;
    }
    .tools :global(.admin-tabs-trigger) {
      padding-inline: 4px;
      white-space: normal;
    }
    .tools :global(input) {
      font-size: 16px;
    }
  }
</style>
