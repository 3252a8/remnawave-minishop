<script lang="ts">
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminSortableHeader,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import type { AdminBadgeVariant, TranslateFn } from "$components/patterns/admin/types";
  import * as Card from "$components/ui/card/index.js";
  import { Tabs } from "$components/ui/primitives.js";
  import { Copy, Eye, Pencil, Plus, Sliders } from "$components/ui/icons.js";
  import { currencyDisplay } from "$lib/currency";
  import { fmtPercent } from "$lib/admin/format.js";
  import { openRowOnClick } from "$lib/admin/openRowOnClick";
  import { sortAdminRows, type AdminSortColumn } from "$lib/admin/tableSort.js";
  import type { GetResponse } from "$lib/webapp/publicApi";
  import { rewardTerms } from "$lib/webapp/rewardPresentation";
  import { unitPluralBucket } from "$lib/webapp/plurals";

  type Catalog = Extract<GetResponse<"/api/admin/surveys">, { ok: true }>;
  type Item = Catalog["surveys"][number];
  type StatusFilter = "all" | "active" | "draft" | "closed";
  type Props = {
    at: TranslateFn;
    t: TranslateFn;
    currentLang: string;
    surveys: Item[];
    counts: Catalog["status_counts"] | null;
    filter: StatusFilter;
    ready: boolean;
    listError: string;
    more: boolean;
    loadingPage: boolean;
    onfilter: (value: StatusFilter) => void;
    onopen: (item?: Item, copy?: boolean, focus?: "settings" | "results") => void;
    onpreview: (item: Item) => void;
    onretry: () => void;
    onmore: () => void;
  };
  let {
    at,
    t,
    currentLang,
    surveys,
    counts,
    filter,
    ready,
    listError,
    more,
    loadingPage,
    onfilter,
    onopen,
    onpreview,
    onretry,
    onmore,
  }: Props = $props();
  const STATUS_FILTERS: StatusFilter[] = ["all", "active", "draft", "closed"];
  const tableLayout = {
    columnWidths: [
      "var(--survey-title-width, 34%)",
      "16%",
      "var(--survey-responses-width, 16%)",
      "var(--survey-reward-width, 14%)",
      "var(--survey-actions-width, 20%)",
    ],
    minWidth: "0",
  };
  // Without a choice the list keeps the server order: newest first, older pages appended.
  let sort = $state("");
  const STATUS_RANK = { active: 0, draft: 1, closed: 2 };
  const sortColumns = [
    { asc: "title_asc", desc: "title_desc", defaultDirection: "asc", value: (s) => s.question },
    {
      asc: "status_asc",
      desc: "status_desc",
      defaultDirection: "asc",
      value: (s) => STATUS_RANK[s.editable ? "draft" : s.closed ? "closed" : "active"],
    },
    {
      asc: "responses_asc",
      desc: "responses_desc",
      defaultDirection: "desc",
      value: (s) => (s.editable || !s.sent ? null : votes(s) / s.sent),
    },
  ] satisfies AdminSortColumn<Item>[];
  const rows = $derived(sortAdminRows(surveys, sort, sortColumns));
  const headers = $derived([
    at("survey_col_title"),
    at("status"),
    at("survey_col_responses"),
    at("survey_col_reward"),
    at("actions"),
  ]);
  // Reward terms worded like the cabinet ("+7 days of subscription"); money keeps
  // the admin format with its minor digits.
  function itemBenefit(item: Item) {
    if (item.mode === "none") return "";
    const terms = rewardTerms({ ...item, amount_minor: 0, currency: "" }, t, currentLang).map(
      ({ text }) => text
    );
    if (item.amount_minor && item.currency)
      terms.push(currencyDisplay(item.currency).minor(item.amount_minor));
    return terms.join(" · ");
  }
  function formatLine(item: Item) {
    const count = item.questions.length;
    return count > 1
      ? at(`survey_series_questions_${unitPluralBucket(count, currentLang)}`, { count })
      : at("survey_format_quick");
  }
  function audienceLine(item: Item) {
    const audience = at(
      item.audience_targets === null
        ? "survey_audience_recipients"
        : item.audience_targets.length
          ? "content_audience_selected"
          : "content_audience_all"
    );
    return `${at("content_audience_visibility")}: ${audience}`;
  }
  function votes(item: Item) {
    return item.answers.reduce((a, b) => a + b, 0);
  }
  function resultsLabel(item: Item) {
    return item.sent === null
      ? at("survey_answers_count", { count: votes(item) })
      : at("survey_participation", { votes: votes(item), audience: item.sent });
  }
  function statusBadge(item: Item): { label: string; variant: AdminBadgeVariant } {
    if (item.editable) return { label: at("survey_status_draft"), variant: "muted" };
    if (item.closed) return { label: at("survey_status_closed"), variant: "muted" };
    return { label: at("survey_status_active"), variant: "success" };
  }
</script>

<div class="survey-list">
  {#if listError && !ready}
    <AdminEmptyState tone="card" role="alert">
      <span>{listError}</span>
      <AdminButton size="sm" onclick={onretry}>{at("retry")}</AdminButton>
    </AdminEmptyState>
  {:else if !ready}
    <AdminTableSkeleton
      {headers}
      rows={4}
      rowHeight={64}
      actionColumn
      layout="fixed"
      {...tableLayout}
    />
  {:else if !counts?.all}
    <AdminEmptyState tone="card" title={at("survey_empty")} description={at("survey_empty_hint")}>
      {#snippet actions()}
        <AdminButton size="sm" variant="primary" onclick={() => onopen()}
          ><Plus size={14} />{at("survey_new")}</AdminButton
        >
      {/snippet}
    </AdminEmptyState>
  {:else}
    <Tabs.Root
      class="admin-tabs-root"
      value={filter}
      onValueChange={(value) => onfilter(value as StatusFilter)}
    >
      <Tabs.List class="admin-tabs-list" aria-label={at("survey_status_filter")}>
        {#each STATUS_FILTERS as value (value)}
          <Tabs.Trigger class="admin-tabs-trigger" {value}>
            {at(`survey_filter_${value}`)}
            <AdminBadge variant="muted">{counts[value]}</AdminBadge>
          </Tabs.Trigger>
        {/each}
      </Tabs.List>
    </Tabs.Root>
    <Card.Root aria-busy={loadingPage}>
      <Card.Header class="admin-cn-card-header--lead">
        <Card.Title class="admin-cn-card-title--section">{at("survey_library")}</Card.Title>
      </Card.Header>
      <Card.Content class="admin-cn-card-content--flush">
        {#if !surveys.length}
          <AdminEmptyState
            title={at(`survey_filter_empty_${filter}`)}
            description={at("survey_filter_empty_hint")}
          >
            {#snippet actions()}
              <AdminButton size="sm" onclick={() => onfilter("all")}
                >{at("survey_filter_show_all")}</AdminButton
              >
            {/snippet}
          </AdminEmptyState>
        {:else}
          <AdminTable aria-label={at("survey_library")} layout="fixed" {...tableLayout}>
            <thead>
              <tr>
                {#each sortColumns as column, index (column.asc)}
                  <AdminSortableHeader
                    label={headers[index]}
                    {column}
                    currentSort={sort}
                    {at}
                    onSort={(next) => (sort = next)}
                  />
                {/each}
                <th scope="col">{headers[3]}</th>
                <th scope="col">{headers[4]}</th>
              </tr>
            </thead>
            <tbody>
              {#each rows as s (s.id)}
                {const badge = $derived(statusBadge(s))}
                {const reward = $derived(itemBenefit(s))}
                <tr class="is-clickable" {@attach openRowOnClick(() => onopen(s))}>
                  <td class="admin-cell-primary" data-label={headers[0]}>
                    <div class="survey-identity">
                      <strong>{s.question}</strong>
                      <small>{formatLine(s)}</small>
                      <small>{audienceLine(s)}</small>
                    </div>
                  </td>
                  <td data-label={headers[1]}>
                    <AdminBadge variant={badge.variant} wrap>{badge.label}</AdminBadge>
                  </td>
                  <td class="survey-number" data-label={headers[2]}>
                    {#if s.editable}
                      <span class="admin-muted">{at("survey_not_sent")}</span>
                    {:else}
                      <div class="survey-identity">
                        <AdminButton
                          type="button"
                          size="sm"
                          variant="ghost"
                          class="survey-results-link"
                          aria-label={`${at("survey_results")} · ${resultsLabel(s)}`}
                          title={resultsLabel(s)}
                          onclick={() => onopen(s, false, "results")}
                        >
                          <span class="survey-result-count"
                            >{s.sent === null
                              ? votes(s)
                              : at("survey_responses_value", {
                                  votes: votes(s),
                                  audience: s.sent,
                                })}</span
                          >
                        </AdminButton>
                        {#if s.sent}<small>{fmtPercent(votes(s) / s.sent)}</small>{/if}
                      </div>
                    {/if}
                  </td>
                  <td class="admin-cell-wrap" data-label={headers[3]}>
                    {#if reward}
                      <div class="survey-identity">
                        <span>{reward}</span>
                        <small>{at(`survey_mode_${s.mode}`, {}, s.mode)}</small>
                      </div>
                    {:else}
                      <span class="admin-muted">—</span>
                    {/if}
                  </td>
                  <td class="admin-cell-actions" data-label={headers[4]}>
                    <div class="survey-row-actions">
                      <AdminButton
                        size="icon"
                        variant="ghost"
                        aria-label={at("survey_preview_named", { name: s.question })}
                        title={at("survey_preview_named", { name: s.question })}
                        onclick={() => onpreview(s)}><Eye size={15} /></AdminButton
                      >
                      {#if s.editable}<AdminButton
                          size="icon"
                          variant="ghost"
                          aria-label={at("survey_edit_named", { name: s.question })}
                          title={at("survey_edit_named", { name: s.question })}
                          onclick={() => onopen(s)}><Pencil size={15} /></AdminButton
                        >
                      {:else}
                        <AdminButton
                          size="icon"
                          variant="ghost"
                          aria-label={at("survey_settings_named", { name: s.question })}
                          title={at("survey_settings_named", { name: s.question })}
                          onclick={() => onopen(s)}><Sliders size={15} /></AdminButton
                        >
                        <AdminButton
                          size="icon"
                          variant="ghost"
                          aria-label={at("survey_copy_named", { name: s.question })}
                          title={at("survey_copy_named", { name: s.question })}
                          onclick={() => onopen(s, true)}><Copy size={15} /></AdminButton
                        >{/if}
                    </div>
                  </td>
                </tr>
              {/each}
            </tbody>
          </AdminTable>
          {#if more}<div class="survey-more">
              <AdminButton type="button" disabled={loadingPage} onclick={onmore}
                >{at("survey_load_more")}</AdminButton
              >
            </div>{/if}
        {/if}
      </Card.Content>
    </Card.Root>
  {/if}
</div>

<style>
  .survey-list {
    display: grid;
    gap: 16px;
    min-width: 0;
  }
  .survey-row-actions {
    display: flex;
    align-items: center;
    justify-content: flex-start;
    gap: 6px;
  }
  .survey-identity {
    display: grid;
    gap: 3px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .survey-identity strong {
    font-weight: 650;
  }
  .survey-identity small {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .survey-number {
    font-variant-numeric: tabular-nums;
  }
  .survey-number :global(.survey-results-link) {
    justify-self: start;
    text-align: start;
    color: var(--accent);
    max-width: 100%;
    margin-inline-start: -8px;
    padding-inline: 8px;
  }
  .survey-result-count {
    display: block;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .survey-more {
    display: flex;
    justify-content: center;
    padding-top: 12px;
  }
  @media (721px <= width < 1280px) {
    .survey-list {
      --survey-title-width: 29%;
      --survey-responses-width: 14%;
      --survey-reward-width: 18%;
      --survey-actions-width: 23%;
    }
  }
</style>
