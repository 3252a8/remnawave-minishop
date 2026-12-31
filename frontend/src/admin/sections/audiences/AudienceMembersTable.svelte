<script lang="ts">
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminField,
    AdminPagination,
    AdminSelect,
    AdminSortableHeader,
    AdminSubscriptionPlan,
    AdminTable,
    AdminTableSkeleton,
    AdminUserCell,
  } from "$components/patterns/admin/index.js";
  import type { AdminBadgeVariant, TranslateFn } from "$components/patterns/admin/types";
  import type { PostResponse } from "$lib/webapp/publicApi";
  import { panelFilterOptions, premiumFilterOptions } from "$lib/admin/directoryFilterOptions";
  import type { SubscriptionPlan } from "$lib/admin/subscriptionPlans";
  import type { AdminSortSpec } from "$lib/admin/tableSort.js";
  import { UserAvatars } from "$lib/admin/userAvatars.svelte";
  import { userDisplayName, userInitials, userSecondaryName } from "$lib/admin/users";
  import { deviceClientLabel } from "$lib/webapp/deviceClient";

  type MemberPage = Extract<PostResponse<"/api/admin/audiences/members">, { ok: true }>;
  type Member = MemberPage["users"][number];
  type Props = {
    at: TranslateFn;
    currentLang: string;
    /** null while the first page of these conditions loads. */
    members: MemberPage | null;
    loading: boolean;
    error: string;
    page: number;
    pageSize: number;
    sort: string;
    tariffs: Record<string, string>;
    rules: Record<string, string>;
    target: string;
    onsort: (sort: string) => void;
    onpage: (page: number) => void;
    onretry: () => void;
    onopenuser?: (userId: number) => void;
  };
  let {
    at,
    currentLang,
    members,
    loading,
    error,
    page,
    pageSize,
    sort,
    tariffs,
    rules,
    target,
    onsort,
    onpage,
    onretry,
    onopenuser,
  }: Props = $props();

  const sortColumns = {
    user: { asc: "user_asc", desc: "user_desc", defaultDirection: "asc" },
    status: { asc: "status_asc", desc: "status_desc", defaultDirection: "asc" },
    expires: { asc: "expires_asc", desc: "expires_desc", defaultDirection: "asc" },
    registered: { asc: "registered_asc", desc: "registered_desc", defaultDirection: "desc" },
    payments: { asc: "payments_asc", desc: "payments_desc", defaultDirection: "desc" },
  } satisfies Record<string, AdminSortSpec>;

  const statuses = $derived([
    ...panelFilterOptions(at),
    { value: "banned", label: at("status_banned") },
    { value: "disabled", label: at("status_disabled") },
    { value: "bot_only", label: at("status_bot_only") },
  ]);
  const premiumStates = $derived(premiumFilterOptions(at));
  const deviceColumn = $derived(
    Boolean(
      rules.app ||
      rules.platform ||
      rules.device ||
      rules.client ||
      target.startsWith("platform:") ||
      target.startsWith("client:")
    )
  );
  // The last column explains why a member matched; it only appears when a
  // condition has something to explain (a device, a premium state, a link).
  const matchColumn = $derived(
    deviceColumn ||
      Boolean(rules.squad) ||
      Boolean(rules.premium_traffic && rules.premium_traffic !== "all") ||
      ["tg_linked", "no_tg", "email_linked", "no_email", "referred"].includes(rules.filter ?? "")
  );
  const matchTitle = $derived(
    at(deviceColumn ? "audience_matching_devices" : "audience_member_facts")
  );
  const layout = $derived(
    matchColumn
      ? { columnWidths: ["22%", "11%", "14%", "11%", "11%", "9%", "22%"], minWidth: "0" }
      : { columnWidths: ["28%", "13%", "17%", "14%", "14%", "14%"], minWidth: "0" }
  );
  const headers = $derived([
    at("user"),
    at("status"),
    at("audience_tariff"),
    at("users_col_subscription_expires"),
    at("users_col_registration"),
    at("users_col_payments_count"),
    ...(matchColumn ? [matchTitle] : []),
  ]);
  const dates = $derived(
    new Intl.DateTimeFormat(currentLang, { dateStyle: "medium", timeZone: "UTC" })
  );
  const pageCount = $derived(Math.max(1, Math.ceil((members?.total ?? 0) / pageSize)));

  const avatars = new UserAvatars();
  const avatarUrl = (u: Member) => avatars.url(u);
  function dateText(value: string | null) {
    return value ? dates.format(new Date(value)) : "—";
  }
  function statusBadge(u: Member): { label: string; variant: AdminBadgeVariant } {
    const status = u.is_banned ? "banned" : u.status;
    const variant: AdminBadgeVariant =
      status === "active"
        ? "success"
        : status === "banned"
          ? "danger"
          : status === "limited" || status === "expired"
            ? "warning"
            : "muted";
    return { label: statuses.find((item) => item.value === status)?.label ?? status, variant };
  }
  // Phones hide the table head, so the order is chosen from a list there.
  const phoneSorts = $derived(
    [
      "registered_desc",
      "registered_asc",
      "user_asc",
      "status_asc",
      "expires_asc",
      "payments_desc",
    ].map((value) => ({ value, label: at(`audience_sort_${value}`) }))
  );
  /** The plan cell of the users table, built from the member's tariff facts. */
  function memberPlan(u: Member): SubscriptionPlan | null {
    const key = u.tariff_key;
    const kind = u.is_trial ? "trial" : key ? "tariff" : u.expires_at ? "unassigned" : null;
    if (!kind) return null;
    return {
      kind,
      tariff_key: key,
      tariff_names: key && tariffs[key] ? { [currentLang]: tariffs[key] } : {},
      is_active: true,
      is_configured: !key || key in tariffs,
      is_enabled: null,
    };
  }
</script>

{#snippet userCell(u: Member)}
  <AdminUserCell
    name={userDisplayName(u)}
    secondary={userSecondaryName(u)}
    idText={u.minishop_id}
    initials={userInitials(u)}
    avatarUrl={avatarUrl(u)}
    title={at("payments_open_user", {}, "Open user card")}
    onopen={onopenuser ? () => onopenuser(u.user_id) : undefined}
  />
{/snippet}

{#snippet facts(u: Member)}
  {#if deviceColumn}
    {#each u.devices as device, i (i)}
      <span
        >{[device.platform, device.model, deviceClientLabel(device.client) || device.client]
          .filter(Boolean)
          .join(" · ")}</span
      >
    {:else}<span>—</span>{/each}
  {/if}
  {#if u.premium_state}<small
      >{premiumStates.find((item) => item.value === u.premium_state)?.label ??
        u.premium_state}</small
    >{/if}
  {#if rules.filter === "tg_linked" || rules.filter === "no_tg"}<small
      >{at(u.has_telegram ? "filter_tg_linked" : "filter_no_tg")}</small
    >{/if}
  {#if rules.filter === "email_linked" || rules.filter === "no_email"}<small
      >{at(u.has_email ? "filter_email_linked" : "filter_no_email")}</small
    >{/if}
  {#if rules.filter === "referred" && u.has_referrer}<small>{at("filter_referred")}</small>{/if}
  {#if rules.squad}<small>{at("users_advanced_squad")} · {rules.squad}</small>{/if}
{/snippet}

{#if error}
  <AdminEmptyState tone="card" role="alert">
    <span>{error}</span>
    <AdminButton size="sm" onclick={onretry}>{at("retry")}</AdminButton>
  </AdminEmptyState>
{:else if !members}
  <AdminTableSkeleton {headers} rows={6} rowHeight={58} layout="fixed" {...layout} />
{:else if !members.users.length}
  <AdminEmptyState tone="card">
    <span class="admin-muted">{at("audience_empty_members")}</span>
  </AdminEmptyState>
{:else}
  <div class="audience-members" aria-busy={loading}>
    <div class="audience-members-phone-sort">
      <AdminField label={at("sort")}>
        <AdminSelect
          value={sort}
          items={phoneSorts}
          placeholder={at("sort")}
          ariaLabel={at("sort")}
          disabled={loading}
          onValueChange={onsort}
        />
      </AdminField>
    </div>
    <AdminTable aria-label={at("audience_members")} layout="fixed" {...layout}>
      <thead>
        <tr>
          <AdminSortableHeader
            label={headers[0]}
            column={sortColumns.user}
            currentSort={sort}
            {at}
            onSort={onsort}
          />
          <AdminSortableHeader
            label={headers[1]}
            column={sortColumns.status}
            currentSort={sort}
            {at}
            onSort={onsort}
          />
          <th scope="col">{headers[2]}</th>
          <AdminSortableHeader
            label={headers[3]}
            column={sortColumns.expires}
            currentSort={sort}
            {at}
            onSort={onsort}
          />
          <AdminSortableHeader
            label={headers[4]}
            column={sortColumns.registered}
            currentSort={sort}
            {at}
            onSort={onsort}
          />
          <AdminSortableHeader
            label={headers[5]}
            column={sortColumns.payments}
            currentSort={sort}
            {at}
            onSort={onsort}
          />
          {#if matchColumn}<th scope="col">{matchTitle}</th>{/if}
        </tr>
      </thead>
      <tbody>
        {#each members.users as u (u.user_id)}
          {const badge = $derived(statusBadge(u))}
          <tr>
            <td class="admin-cell-primary" data-label={headers[0]}>{@render userCell(u)}</td>
            <td data-label={headers[1]}>
              <AdminBadge variant={badge.variant}>{badge.label}</AdminBadge>
            </td>
            <td data-label={headers[2]}>
              <AdminSubscriptionPlan plan={memberPlan(u)} {at} {currentLang} showActivity={false} />
            </td>
            <td class="audience-number" data-label={headers[3]}>{dateText(u.expires_at)}</td>
            <td class="audience-number" data-label={headers[4]}>{dateText(u.registered_at)}</td>
            <td class="audience-number" data-label={headers[5]}>{u.payments_count}</td>
            {#if matchColumn}
              <td class="admin-cell-wrap" data-label={matchTitle}>
                <div class="audience-facts">{@render facts(u)}</div>
              </td>
            {/if}
          </tr>
        {/each}
      </tbody>
    </AdminTable>
    <!-- Phones: two lines like the users list instead of a five-row label grid. -->
    <ul class="audience-members-phone" aria-label={at("audience_members")}>
      {#each members.users as u (u.user_id)}
        {const badge = $derived(statusBadge(u))}
        <li class="audience-member-card">
          <div class="audience-member-head">
            {@render userCell(u)}
            <AdminBadge variant={badge.variant}>{badge.label}</AdminBadge>
          </div>
          <div class="audience-member-plan">
            <AdminSubscriptionPlan plan={memberPlan(u)} {at} {currentLang} showActivity={false} />
            {#if u.expires_at}<span class="audience-member-muted"
                >{headers[3]} {dateText(u.expires_at)}</span
              >{/if}
          </div>
          <ul class="audience-member-facts">
            <li><span>{headers[4]}</span> <strong>{dateText(u.registered_at)}</strong></li>
            <li><span>{headers[5]}</span> <strong>{u.payments_count}</strong></li>
          </ul>
          {#if matchColumn}
            <div class="audience-facts audience-member-match">{@render facts(u)}</div>
          {/if}
        </li>
      {/each}
    </ul>
  </div>
  <AdminPagination
    {page}
    {pageCount}
    total={members.total}
    disabled={loading}
    onPageChange={onpage}
    pageLabel={at("page_short", {}, "Page")}
    ofLabel={at("pagination_of", {}, "of")}
    totalLabel={at("total", {}, "Total")}
    jumpLabel={at("page_short", {}, "Page")}
    jumpAriaLabel={at("pagination_jump_aria", {}, "Go to page")}
    goLabel={at("pagination_go", {}, "Go")}
    prevLabel={at("back", {}, "Back")}
    nextLabel={at("next", {}, "Next")}
  />
{/if}

<style>
  .audience-members {
    min-width: 0;
    transition: opacity 120ms ease;
  }
  .audience-members[aria-busy="true"] {
    opacity: 0.6;
  }
  .audience-number {
    font-variant-numeric: tabular-nums;
  }
  .audience-facts {
    display: grid;
    gap: 3px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .audience-facts small {
    color: var(--admin-muted);
    line-height: 1.4;
  }
  .audience-members-phone-sort,
  .audience-members-phone {
    display: none;
  }
  @media (max-width: 720px) {
    .audience-members {
      display: grid;
      gap: 10px;
    }
    .audience-members :global(.admin-table-wrap) {
      display: none;
    }
    .audience-members-phone-sort {
      display: block;
    }
    .audience-members-phone {
      display: grid;
      gap: 10px;
      min-width: 0;
      margin: 0;
      padding: 0;
      list-style: none;
    }
    .audience-member-card {
      display: grid;
      gap: 8px;
      min-width: 0;
      padding: 12px;
      border: 1px solid var(--admin-border);
      border-radius: 12px;
      background: var(--admin-surface-2);
    }
    .audience-member-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
      min-width: 0;
    }
    .audience-member-head :global(.admin-user-cell) {
      flex: 1 1 auto;
    }
    .audience-member-plan {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: 4px 10px;
      min-width: 0;
    }
    .audience-member-muted {
      color: var(--admin-muted);
      font-size: 12px;
      font-variant-numeric: tabular-nums;
    }
    .audience-member-facts {
      display: flex;
      flex-wrap: wrap;
      gap: 4px 14px;
      min-width: 0;
      margin: 0;
      padding: 8px 0 0;
      border-top: 1px solid var(--admin-border);
      list-style: none;
      font-size: 12px;
    }
    .audience-member-facts li {
      color: var(--admin-muted);
    }
    .audience-member-facts strong {
      color: var(--admin-text);
      font-variant-numeric: tabular-nums;
    }
    .audience-member-match {
      font-size: 12px;
    }
  }
</style>
