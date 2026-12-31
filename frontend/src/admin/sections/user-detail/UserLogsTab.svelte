<script lang="ts">
  import { getUsersStore } from "$lib/admin/context";
  import { Tabs } from "$components/ui/primitives.js";
  import { ScrollArea } from "$components/ui/index.js";
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminEntityLink,
    AdminPagination,
    AdminSortableHeader,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import { RefreshCw } from "$components/ui/icons.js";
  import type { AdminUser } from "$lib/admin/stores/usersStore";
  import type { DateFormatter, TranslateFn, UserLogRow } from "./userDetailTypes";
  import type { AdminSortColumn } from "$lib/admin/tableSort.js";
  import { logEventName } from "$lib/admin/logEvents";
  import { journalContentText } from "$lib/admin/rewardLog";

  type Props = {
    at: TranslateFn;
    fmtDate: DateFormatter;
    openedUser?: AdminUser | null;
    userLogsRows?: readonly UserLogRow[];
    userLogsTotal?: number;
    userLogsPage?: number;
    userLogsPageCount?: number;
    userLogsPageSize?: number;
    userLogsLoading?: boolean;
    userLogsLoaded?: boolean;
  };

  const userLogsTableLayout = { columnWidths: ["22%", "30%", "48%"], minWidth: "520px" };
  let {
    at,
    fmtDate,
    openedUser = null,
    userLogsRows = [],
    userLogsTotal = 0,
    userLogsPage = 0,
    userLogsPageCount = 1,
    userLogsPageSize = 20,
    userLogsLoading = false,
    userLogsLoaded = false,
  }: Props = $props();

  const usersStore = getUsersStore();
  const userLogsSort = $derived(String(usersStore.userLogsSort || "date_desc"));
  const userLogSortColumns = [
    { asc: "date_asc", desc: "date_desc", defaultDirection: "desc" },
    { asc: "event_asc", desc: "event_desc", defaultDirection: "asc" },
    { asc: "content_asc", desc: "content_desc", defaultDirection: "asc" },
  ] satisfies AdminSortColumn<never>[];
</script>

<Tabs.Content value="logs" class="admin-tabs-content admin-user-logs-tab">
  <div class="admin-user-logs-head">
    <div class="admin-subsection-title">
      {at("user_logs_section_title", {}, "User logs")}
    </div>
    <div class="admin-user-logs-meta">
      <span class="admin-muted">{at("total", {}, "Total")}</span>
      <strong>{userLogsTotal}</strong>
      <AdminButton
        size="sm"
        variant="ghost"
        disabled={userLogsLoading}
        onclick={() => usersStore.loadUserLogs(userLogsPage)}
        title={at("refresh", {}, "Refresh")}
      >
        <RefreshCw size={14} />
        {at("refresh", {}, "Refresh")}
      </AdminButton>
    </div>
  </div>

  <ScrollArea class="admin-user-logs-wrap" maxHeight="min(52vh, 460px)">
    {#if userLogsLoading}
      <AdminTableSkeleton
        headers={[at("date", {}, "Date"), at("event", {}, "Event"), at("content", {}, "Content")]}
        rows={6}
        rowHeight={58}
        {...userLogsTableLayout}
      />
    {:else if !userLogsRows.length}
      <AdminEmptyState tone="card">
        <span class="admin-muted">{at("logs_empty", {}, "No entries")}</span>
      </AdminEmptyState>
    {:else}
      <AdminTable {...userLogsTableLayout}>
        <thead>
          <tr>
            <AdminSortableHeader
              label={at("date", {}, "Date")}
              column={userLogSortColumns[0]}
              currentSort={userLogsSort}
              {at}
              onSort={usersStore.setUserLogsSort}
            />
            <AdminSortableHeader
              label={at("event", {}, "Event")}
              column={userLogSortColumns[1]}
              currentSort={userLogsSort}
              {at}
              onSort={usersStore.setUserLogsSort}
            />
            <AdminSortableHeader
              label={at("content", {}, "Content")}
              column={userLogSortColumns[2]}
              currentSort={userLogsSort}
              {at}
              onSort={usersStore.setUserLogsSort}
            />
          </tr>
        </thead>
        <tbody>
          {#each userLogsRows as entry (entry.log_id)}
            {const eventCode = $derived(String(entry.event_type || ""))}
            <tr>
              <td data-label={at("date", {}, "Date")}>{fmtDate(entry.timestamp)}</td>
              <td data-label={at("event", {}, "Event")}>
                <span class="admin-user-log-event">
                  <span title={eventCode}>{logEventName(eventCode, at)}</span>
                  {#if entry.is_admin_event}
                    <AdminBadge variant="warning"
                      >{at("user_logs_admin_event", {}, "Admin")}</AdminBadge
                    >
                  {/if}
                  {#if entry.target_user_id && entry.target_user_id !== openedUser?.user_id}
                    <span class="admin-muted" aria-hidden="true">→</span>
                    <AdminEntityLink
                      figure={false}
                      label={String(entry.target_user_label || `#${entry.target_user_id}`)}
                      title={at("user_open_related", {}, "Open user card")}
                      onclick={() => void usersStore.openUser(Number(entry.target_user_id))}
                    />
                  {/if}
                </span>
              </td>
              <td
                class="admin-cell-wrap admin-cell-wide admin-user-log-content"
                data-label={at("content", {}, "Content")}
              >
                {journalContentText(entry, at)}
              </td>
            </tr>
          {/each}
        </tbody>
      </AdminTable>
    {/if}
  </ScrollArea>

  {#if userLogsLoaded && userLogsTotal > userLogsPageSize}
    <AdminPagination
      page={userLogsPage}
      pageCount={userLogsPageCount}
      total={userLogsTotal}
      pageLabel={at("page_short", {}, "Page")}
      ofLabel={at("pagination_of", {}, "of")}
      totalLabel={at("total", {}, "Total")}
      jumpLabel={at("page_short", {}, "Page")}
      jumpAriaLabel={at("pagination_jump_aria", {}, "Go to page")}
      goLabel={at("pagination_go", {}, "Go")}
      prevLabel={at("back", {}, "Back")}
      nextLabel={at("next", {}, "Next")}
      disabled={userLogsLoading}
      onPageChange={(page) => usersStore.setUserLogsPage(page)}
    />
  {/if}
</Tabs.Content>
