<script lang="ts">
  import { getLogsStore } from "$lib/admin/context";
  import { Input } from "$components/ui/index.js";
  import { onMount } from "svelte";
  import {
    AdminButton,
    AdminEmptyState,
    AdminField,
    AdminListToolbar,
    AdminPagination,
    AdminPersonCell,
    AdminSelect,
    AdminSortableHeader,
    AdminTable,
    AdminTableSkeleton,
    VirtualTableRows,
  } from "$components/patterns/admin/index.js";
  import { RefreshCw, TriangleAlert } from "$components/ui/icons.js";
  import { TableHandler } from "@vincjo/datatables";
  import type { components } from "../../lib/api/openapi.generated";
  import type { AdminSortColumn } from "$lib/admin/tableSort.js";
  import { LOG_EVENT_GROUPS, logEventName, type LogEventGroup } from "$lib/admin/logEvents";
  import { journalContentText } from "$lib/admin/rewardLog";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type LogEntry = components["schemas"]["LogOut"];

  let {
    at,
    fmtDate,
    onOpenUserCard = () => {},
  }: {
    at: TranslateFn;
    fmtDate: (value: string) => string;
    onOpenUserCard?: (userId: number | string | null | undefined) => void;
  } = $props();

  const logsStore = getLogsStore();
  const logsTable = new TableHandler<LogEntry>();
  const LOGS_PAGE_SIZE = 50;

  const logsState = $derived(logsStore);
  const logs = $derived(logsState.logs as LogEntry[]);
  const logsTotal = $derived(Number(logsState.logsTotal || 0));
  const logsPage = $derived(Number(logsState.logsPage || 0));
  let searchQuery = $state(logsStore.logsSearch);
  const logsSort = $derived(String(logsState.logsSort || "date_desc"));
  const logsLoading = $derived(Boolean(logsState.logsLoading));
  const logsError = $derived(String(logsState.logsError || ""));
  const logRows = $derived(logsTable.rows as LogEntry[]);

  $effect(() => logsTable.setRows(logs));

  const logsPageCount = $derived(Math.max(1, Math.ceil(Number(logsTotal || 0) / LOGS_PAGE_SIZE)));
  const logTableLayout = { columnWidths: ["16%", "18%", "18%", "18%", "30%"], minWidth: "840px" };
  const logHeaders = $derived([
    at("date", {}, "Date"),
    at("event", {}, "Event"),
    at("user_short", {}, "User"),
    at("target_short", {}, "Target"),
    at("content", {}, "Content"),
  ]);
  const logSortColumns = [
    { asc: "date_asc", desc: "date_desc", defaultDirection: "desc" },
    { asc: "event_asc", desc: "event_desc", defaultDirection: "asc" },
    { asc: "user_asc", desc: "user_desc", defaultDirection: "asc" },
    { asc: "target_asc", desc: "target_desc", defaultDirection: "asc" },
    { asc: "content_asc", desc: "content_desc", defaultDirection: "asc" },
  ] satisfies AdminSortColumn<never>[];

  const groupItems = $derived([
    { value: "", label: at("logs_group_all", {}, "All events") },
    ...LOG_EVENT_GROUPS.map((value) => ({ value, label: at(`logs_group_${value}`, {}, value) })),
  ]);

  onMount(() => {
    logsStore.loadLogs({ refresh: true });
  });
</script>

{#snippet person(
  user: LogEntry["user"],
  id: number | null | undefined,
  label: string | null | undefined
)}
  {#if id}
    <AdminPersonCell
      {user}
      fallbackName={label || ""}
      fallbackId={`ID ${id}`}
      title={at("payments_open_user", {}, "Open user card")}
      onopen={() => onOpenUserCard(id)}
    />
  {:else}
    <span class="admin-muted">—</span>
  {/if}
{/snippet}

<AdminListToolbar
  class="admin-logs-toolbar"
  total={logsTotal}
  totalLabel={at("total", {}, "Total")}
  columns={1}
  filterBasis="240px"
  onsubmit={() => logsStore.setSearch(searchQuery)}
>
  {#snippet search()}
    <Input
      type="search"
      class="input"
      bind:value={searchQuery}
      aria-label={at("logs_search_placeholder", {}, "Name, email, @username or ID")}
      placeholder={at("logs_search_placeholder", {}, "Name, email, @username or ID")}
    />
  {/snippet}
  {#snippet searchActions()}
    <AdminButton type="submit">{at("find", {}, "Find")}</AdminButton>
  {/snippet}
  {#snippet filters()}
    <AdminField label={at("logs_group", {}, "Events")}>
      <AdminSelect
        value={logsStore.logsGroup}
        items={groupItems}
        ariaLabel={at("logs_group", {}, "Events")}
        onValueChange={(group) => logsStore.setGroup(group as LogEventGroup | "")}
      />
    </AdminField>
  {/snippet}
  {#snippet actions()}
    <AdminButton
      variant="ghost"
      disabled={logsLoading}
      onclick={() => logsStore.loadLogs({ refresh: true })}
    >
      <RefreshCw size={14} />{at("btn_refresh", {}, "Refresh")}
    </AdminButton>
  {/snippet}
</AdminListToolbar>

<div class="admin-table-wrap">
  {#if logsLoading}
    <AdminTableSkeleton headers={logHeaders} rows={10} rowHeight={72} {...logTableLayout} />
  {:else if logsError}
    <AdminEmptyState tone="card" class="admin-logs-error-state">
      <TriangleAlert size={18} />
      <span>{logsError}</span>
      <AdminButton variant="ghost" onclick={() => logsStore.loadLogs({ refresh: true })}>
        <RefreshCw size={14} />
        {at("btn_refresh", {}, "Refresh")}
      </AdminButton>
    </AdminEmptyState>
  {:else if !logRows.length}
    <AdminEmptyState tone="card"
      ><span class="admin-muted"
        >{logsStore.logsSearch || logsStore.logsGroup
          ? at("logs_nothing_found", {}, "No entries match the search")
          : at("logs_empty", {}, "No entries")}</span
      ></AdminEmptyState
    >
  {:else}
    <AdminTable {...logTableLayout}>
      <thead>
        <tr>
          <AdminSortableHeader
            label={at("date", {}, "Date")}
            column={logSortColumns[0]}
            currentSort={logsSort}
            {at}
            onSort={logsStore.setSort}
          />
          <AdminSortableHeader
            label={at("event", {}, "Event")}
            column={logSortColumns[1]}
            currentSort={logsSort}
            {at}
            onSort={logsStore.setSort}
          />
          <AdminSortableHeader
            label={at("user_short", {}, "User")}
            column={logSortColumns[2]}
            currentSort={logsSort}
            {at}
            onSort={logsStore.setSort}
          />
          <AdminSortableHeader
            label={at("target_short", {}, "Target")}
            column={logSortColumns[3]}
            currentSort={logsSort}
            {at}
            onSort={logsStore.setSort}
          />
          <AdminSortableHeader
            label={at("content", {}, "Content")}
            column={logSortColumns[4]}
            currentSort={logsSort}
            {at}
            onSort={logsStore.setSort}
          />
        </tr>
      </thead>
      <VirtualTableRows
        rows={logRows}
        colspan={5}
        rowHeight={72}
        getKey={(entry, index) => entry.log_id ?? index}
      >
        {#snippet children(entry)}
          <tr>
            <td data-label={at("date", {}, "Date")}
              >{entry.timestamp ? fmtDate(entry.timestamp) : "—"}</td
            >
            <td class="admin-cell-wrap" data-label={at("event", {}, "Event")}
              ><span title={entry.event_type}>{logEventName(entry.event_type, at)}</span></td
            >
            <td
              class={[{ "admin-cell-optional": !entry.user_id }]}
              data-label={at("user_short", {}, "User")}
              >{@render person(entry.user, entry.user_id, entry.user_label)}</td
            >
            <td
              class={[{ "admin-cell-optional": !entry.target_user_id }]}
              data-label={at("target_short", {}, "Target")}
              >{@render person(
                entry.target_user,
                entry.target_user_id,
                entry.target_user_label
              )}</td
            >
            <td
              class={[
                "admin-cell-wrap admin-cell-wide",
                { "admin-cell-optional": !entry.content && !entry.reward },
              ]}
              data-label={at("content", {}, "Content")}>{journalContentText(entry, at)}</td
            >
          </tr>
        {/snippet}
      </VirtualTableRows>
    </AdminTable>
  {/if}
</div>

<AdminPagination
  page={logsPage}
  pageCount={logsPageCount}
  pageLabel={at("page_short", {}, "Page")}
  ofLabel={at("pagination_of", {}, "of")}
  jumpLabel={at("page_short", {}, "Page")}
  jumpAriaLabel={at("pagination_jump_aria", {}, "Go to page")}
  goLabel={at("pagination_go", {}, "Go")}
  prevLabel={at("back", {}, "Back")}
  nextLabel={at("next", {}, "Next")}
  onPageChange={(page) => logsStore.setPage(page)}
/>

<style>
  :global(.admin-logs-error-state) {
    display: flex;
    align-items: center;
    gap: 10px;
    color: var(--admin-text);
  }

  :global(.admin-logs-error-state svg) {
    flex-shrink: 0;
    color: var(--warning);
  }
</style>
