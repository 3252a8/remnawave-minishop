<script lang="ts">
  import { AdminBadge, AdminButton, AdminKpiTile } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import { ChevronDown, RefreshCw, Sliders, TriangleAlert } from "$components/ui/icons.js";
  import { getAdminApi } from "$lib/admin/context";
  import {
    THEME_COMPAT_VERDICTS,
    themeCompatItems,
    olderClassList,
    themeCompatLabel,
    themeCompatVariant,
    type ThemeCompatReport,
    type ThemeCompatVerdict,
  } from "$lib/admin/themeCompat";
  import { buildThemeCompatPath } from "$lib/webapp/themeApiPaths";
  import { unwrap } from "$lib/webapp/publicApi";

  type Props = {
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    themeKey: string;
    title: string;
    version?: string;
    /** «Move into the editor»: offered for a theme of the older format. */
    onmigrate?: () => void;
    onclose: () => void;
  };
  let { at, themeKey, title, version = "", onmigrate, onclose }: Props = $props();

  const api = getAdminApi();
  let report = $state.raw<ThemeCompatReport | null>(null);
  let failed = $state(false);
  const tones: Record<
    Exclude<ThemeCompatVerdict, "absent">,
    "success" | "info" | "warning" | "danger"
  > = {
    contract: "success",
    protected: "info",
    unprotected: "warning",
    missing: "danger",
  };
  // Warnings an owner should act on (compat.py, WARNING_KINDS); the others inform.
  const ACTIONABLE = new Set([
    "style_injection",
    "important",
    "unknown_role",
    "script_core_classes",
  ]);
  const summary = $derived(report?.summary);
  const classList = $derived(summary ? olderClassList(summary) : "");
  const owned = $derived(report?.others?.filter((other) => other.origin === "own") ?? []);
  const foreign = $derived(report?.others?.filter((other) => other.origin === "foreign") ?? []);

  async function load() {
    failed = false;
    try {
      report = unwrap(await api(buildThemeCompatPath(themeKey)));
    } catch {
      failed = true;
    }
  }

  $effect(() => {
    void themeKey;
    report = null;
    void load();
  });

  function warningText(kind: string): string {
    if (kind === "important" && summary && summary.theme_api >= 2)
      return at("appearance_compat_warning_important_layer");
    return at(`appearance_compat_warning_${kind}`);
  }
</script>

<Dialog
  open
  portal
  mobileFullscreen
  class="admin-dialog appearance-compat-report"
  title={at("appearance_compat_report_title", { theme: title })}
  closeLabel={at("close", {}, "Close")}
  {onclose}
>
  <div class="compat-report" data-theme-report={themeKey}>
    {#if failed}
      <div class="compat-message" role="alert">
        <TriangleAlert size={22} aria-hidden="true" />
        <strong>{at("appearance_compat_report_error")}</strong>
        <AdminButton onclick={load}
          ><RefreshCw size={15} />{at("appearance_compat_report_retry")}</AdminButton
        >
      </div>
    {:else if !report || !summary}
      <div class="compat-message" role="status">{at("appearance_compat_report_loading")}</div>
    {:else}
      <div class="compat-head">
        <AdminBadge variant={themeCompatVariant(summary)} wrap
          >{themeCompatLabel(at, summary)}</AdminBadge
        >
        <p>
          {at(
            version ? "appearance_compat_report_checked" : "appearance_compat_report_checked_core",
            {
              version,
              core: summary.core_version || summary.core.slice(0, 8),
            }
          )}
          {#if report.files?.length}
            · {(report.files ?? []).map((file) => file.path).join(", ")}
          {/if}
          {#if classList}
            <span class="compat-class-list" data-compat-class-list
              >{at("appearance_compat_report_classes", { version: classList })}</span
            >
          {/if}
        </p>
      </div>
      {#if onmigrate && summary.theme_api < 2}
        <div class="compat-migrate" data-compat-migrate>
          <p>{at("theme_migrate_offer")}</p>
          <AdminButton size="sm" variant="primary" onclick={onmigrate}
            ><Sliders size={14} />{at("theme_migrate_open")}</AdminButton
          >
        </div>
      {/if}
      <div class="compat-tiles">
        {#each THEME_COMPAT_VERDICTS as verdict (verdict)}
          <AdminKpiTile
            label={at(`appearance_compat_count_${verdict}`)}
            value={summary.counts?.[verdict] ?? 0}
            hint={at(`appearance_compat_hint_${verdict}`)}
            tone={verdict === "absent" ? undefined : tones[verdict]}
          />
        {/each}
      </div>
      {#each THEME_COMPAT_VERDICTS as verdict (verdict)}
        {const items = $derived(themeCompatItems(report, verdict))}
        {#if items.length}
          <details class="compat-section" data-verdict={verdict} open={verdict === "missing"}>
            <summary>
              <ChevronDown size={15} aria-hidden="true" />
              <span>{at(`appearance_compat_section_${verdict}`)}</span>
              <AdminBadge variant={verdict === "absent" ? "muted" : tones[verdict]}
                >{at("appearance_compat_classes", { count: items.length })}</AdminBadge
              >
            </summary>
            {#if verdict === "missing" || verdict === "absent"}
              <p class="compat-note">{at(`appearance_compat_${verdict}_note`)}</p>
            {/if}
            <ul>
              {#each items as item (item.name)}
                <li>
                  <div class="compat-item">
                    <code>{item.name}</code>
                    <span>{at("appearance_compat_rules", { count: item.rules })}</span>
                    {#if item.replacement}
                      <span
                        >{at(
                          verdict === "missing" || verdict === "absent"
                            ? "appearance_compat_instead"
                            : "appearance_compat_replacement",
                          { name: item.replacement }
                        )}</span
                      >
                    {/if}
                    {#if item.since}
                      <span
                        >{at(
                          item.reason
                            ? "appearance_compat_removed"
                            : "appearance_compat_removed_since",
                          { since: item.since, reason: item.reason }
                        )}</span
                      >
                    {:else if item.reason}
                      <span>{at("appearance_compat_allowed", { values: item.reason })}</span>
                    {/if}
                  </div>
                  {#each item.selectors as selector (selector)}
                    <code class="compat-selector">{selector}</code>
                  {/each}
                </li>
              {/each}
            </ul>
          </details>
        {/if}
      {/each}
      {#if owned.length || foreign.length}
        <details class="compat-section" data-verdict="other">
          <summary>
            <ChevronDown size={15} aria-hidden="true" />
            <span>{at("appearance_compat_section_other")}</span>
            <AdminBadge>{owned.length + foreign.length}</AdminBadge>
          </summary>
          <p class="compat-note">{at("appearance_compat_other_note")}</p>
          {#each [{ key: "own", list: owned }, { key: "foreign", list: foreign }] as group (group.key)}
            {#if group.list.length}
              <h4>{at(`appearance_compat_other_${group.key}`)}</h4>
              <p class="compat-chips">
                {#each group.list as other (other.name)}<code>{other.name}</code>{/each}
              </p>
            {/if}
          {/each}
        </details>
      {/if}
      {#if report.warnings?.length}
        <section class="compat-warnings" aria-label={at("appearance_compat_warnings")}>
          <h4>{at("appearance_compat_warnings")}</h4>
          <ul>
            {#each report.warnings ?? [] as warning (warning.kind)}
              <li data-warning={warning.kind}>
                <div class="compat-item">
                  <AdminBadge variant={ACTIONABLE.has(warning.kind) ? "warning" : "muted"}
                    >{warning.count}</AdminBadge
                  >
                  <span>{warningText(warning.kind)}</span>
                </div>
                {#each warning.samples as sample (sample)}
                  <code class="compat-selector">{sample}</code>
                {/each}
              </li>
            {/each}
          </ul>
        </section>
      {/if}
      {#if report.partial}
        <p class="compat-note" data-compat-partial>{at("theme_css_check_partial")}</p>
      {/if}
      {#if report.truncated}
        <p class="compat-note">{at("appearance_compat_truncated")}</p>
      {/if}
    {/if}
  </div>
</Dialog>

<style>
  @media (min-width: 721px) {
    :global(.admin-dialog.appearance-compat-report) {
      width: min(100%, 760px);
    }
  }
  .compat-report {
    display: grid;
    gap: 14px;
    min-width: 0;
    font-size: 14px;
    overflow-wrap: anywhere;
  }
  .compat-migrate {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 12px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
  }
  .compat-migrate p {
    flex: 1 1 260px;
    margin: 0;
    font-size: 13px;
  }
  .compat-head {
    display: grid;
    gap: 6px;
    justify-items: start;
  }
  .compat-head p,
  .compat-note,
  .compat-item span {
    margin: 0;
    font-size: 13px;
    color: var(--admin-muted);
  }
  .compat-class-list {
    display: block;
  }
  .compat-tiles {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
  }
  .compat-section,
  .compat-warnings {
    border-top: 1px solid var(--admin-border);
    padding-top: 10px;
  }
  summary {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 32px;
    cursor: pointer;
    font-weight: 600;
    list-style: none;
  }
  summary::-webkit-details-marker {
    display: none;
  }
  details[open] > summary :global(svg) {
    transform: rotate(180deg);
  }
  h4 {
    margin: 8px 0 6px;
    font-size: 13px;
  }
  ul {
    margin: 6px 0 0;
    padding: 0;
    list-style: none;
    display: grid;
    gap: 8px;
  }
  li {
    display: grid;
    gap: 4px;
    min-width: 0;
  }
  .compat-item {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 10px;
  }
  .compat-item code {
    font-weight: 600;
  }
  .compat-selector {
    display: block;
    padding: 4px 8px;
    border-radius: 6px;
    background: var(--admin-surface-muted, rgba(127, 127, 127, 0.1));
    font-size: 12px;
    white-space: pre-wrap;
  }
  .compat-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin: 0;
  }
  .compat-chips code {
    font-size: 12px;
  }
  .compat-message {
    display: grid;
    gap: 12px;
    justify-items: center;
    text-align: center;
    color: var(--admin-muted);
    margin-block: 24px;
  }
  @media (max-width: 720px) {
    .compat-tiles {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>
