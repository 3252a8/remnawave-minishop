<script lang="ts">
  import type { Snippet } from "svelte";
  import { Checkbox } from "$components/ui/index.js";
  import { UsersRound } from "$components/ui/icons.js";
  import {
    AdminBadge,
    AdminSortHeader,
    AdminTable,
    AdminUserCell,
    AdminSubscriptionPlan,
    VirtualTableRows,
  } from "$components/patterns/admin/index.js";
  import type { AdminBadgeVariant, TranslateFn } from "$components/patterns/admin/types";
  import type { AdminUser } from "$lib/admin/stores/usersStore";
  import type { AdminUserExtensionColumn } from "$lib/admin/stores/usersStoreState";
  import { openUserOnClick } from "./openUserOnClick";

  type SortColumn = {
    asc: string;
    desc: string;
    defaultDirection: "asc" | "desc";
  };
  type UserTableColumn = {
    key: string;
    label: string;
    width: string;
    sort?: SortColumn;
  };
  type Props = {
    at: TranslateFn;
    currentLang: string;
    rows: readonly AdminUser[];
    userTableColumns: UserTableColumn[];
    columnWidths: readonly string[];
    sortState: (column: SortColumn | undefined) => "none" | "ascending" | "descending";
    sortTitle: (column: SortColumn) => string;
    toggleUsersSortForColumn: (column: UserTableColumn) => void;
    selectPage: Snippet;
    isSelected: (userId: AdminUser["user_id"]) => boolean;
    selectionBusy: boolean;
    onselect: (user: AdminUser, checked: boolean) => void;
    onopen: (user: AdminUser) => void;
    userBalanceEnabled: boolean;
    partnerBalanceVisible: boolean;
    usersExtensionColumns: AdminUserExtensionColumn[];
    resolvedAvatarUrl: (user: AdminUser) => string;
    panelStatusBadge: (user: AdminUser) => { label?: string; variant?: AdminBadgeVariant };
    userInitials: (user: AdminUser) => string;
    userDisplayName: (user: AdminUser) => string;
    userSecondaryName: (user: AdminUser) => string;
    premiumTrafficBadgeVariant: (pt: AdminUser["premium_traffic"]) => AdminBadgeVariant;
    premiumTrafficBadgeText: (pt: AdminUser["premium_traffic"]) => string;
    rowPaymentsTotal: (user: AdminUser) => string;
    rowBalance: (user: AdminUser, source: "user" | "partner") => string;
    fmtDateShort: (value: string | null | undefined) => string;
  };

  let {
    at,
    currentLang,
    rows,
    userTableColumns,
    columnWidths,
    sortState,
    sortTitle,
    toggleUsersSortForColumn,
    selectPage,
    isSelected,
    selectionBusy,
    onselect,
    onopen,
    userBalanceEnabled,
    partnerBalanceVisible,
    usersExtensionColumns,
    resolvedAvatarUrl,
    panelStatusBadge,
    userInitials,
    userDisplayName,
    userSecondaryName,
    premiumTrafficBadgeVariant,
    premiumTrafficBadgeText,
    rowPaymentsTotal,
    rowBalance,
    fmtDateShort,
  }: Props = $props();
</script>

<AdminTable class="admin-users-table" {columnWidths}>
  <thead>
    <tr>
      <th class="user-select-cell" scope="col">{@render selectPage()}</th>
      {#each userTableColumns as column (column.key)}
        <th aria-sort={column.sort ? sortState(column.sort) : undefined}>
          {#if column.sort}
            <AdminSortHeader
              label={column.label}
              state={sortState(column.sort)}
              title={sortTitle(column.sort)}
              onclick={() => toggleUsersSortForColumn(column)}
            />
          {:else}
            {column.label}
          {/if}
        </th>
      {/each}
    </tr>
  </thead>
  <VirtualTableRows
    {rows}
    colspan={columnWidths.length}
    rowHeight={76}
    getKey={(user) => user.user_id}
  >
    {#snippet children(user)}
      {const avatar = $derived(resolvedAvatarUrl(user))}
      {const badge = $derived(panelStatusBadge(user))}
      <tr
        class={["is-clickable", { "bulk-selected": isSelected(user.user_id) }]}
        data-user-id={user.user_id}
        {@attach openUserOnClick(() => onopen(user))}
      >
        <td class="user-select-cell">
          <Checkbox
            class="admin-users-select-checkbox"
            ariaLabel={at("users_bulk_select_user", { user: userDisplayName(user) })}
            checked={isSelected(user.user_id)}
            disabled={selectionBusy}
            onCheckedChange={(checked) => onselect(user, checked)}
          />
        </td>
        <td class="admin-users-cell-user admin-cell-primary" data-label={at("user", {}, "User")}>
          <AdminUserCell
            name={userDisplayName(user)}
            secondary={userSecondaryName(user)}
            idText={user.minishop_id || ""}
            initials={userInitials(user)}
            avatarUrl={avatar}
            onopen={() => onopen(user)}
          />
        </td>
        <td class="admin-users-cell-tariff" data-label={at("users_col_tariff", {}, "Tariff")}>
          <AdminSubscriptionPlan plan={user.subscription_plan} {at} {currentLang} />
        </td>
        {#if userBalanceEnabled}
          <td
            class="admin-users-cell-money"
            data-label={at("users_col_user_balance", {}, "Balance")}
          >
            <span class="admin-user-balance-value">{rowBalance(user, "user")}</span>
          </td>
        {/if}
        {#if partnerBalanceVisible}
          <td
            class="admin-users-cell-money"
            data-label={at("users_col_partner_balance", {}, "Partner")}
          >
            <span class="admin-user-balance-value">{rowBalance(user, "partner")}</span>
          </td>
        {/if}
        <td
          class="admin-users-cell-premium"
          data-label={at("premium_traffic_filter_label", {}, "Premium traffic")}
        >
          {#if user.premium_traffic && user.premium_traffic.state !== "none"}
            <AdminBadge
              variant={premiumTrafficBadgeVariant(user.premium_traffic)}
              class="admin-user-premium-badge"
            >
              {premiumTrafficBadgeText(user.premium_traffic)}
            </AdminBadge>
          {:else}
            <span class="admin-user-premium-placeholder">{at("premium_traffic_na", {}, "—")}</span>
          {/if}
        </td>
        <td
          class="admin-users-cell-money"
          data-label={at("users_col_payments_total", {}, "Paid total")}
        >
          <span class="admin-user-balance-value">{rowPaymentsTotal(user)}</span>
        </td>
        <td
          class="admin-users-cell-counter"
          data-label={at("users_col_payments_count", {}, "Payments")}
        >
          <span class="admin-user-counter">
            <span>{user.payments_count ?? 0}</span>
          </span>
        </td>
        <td class="admin-users-cell-counter" data-label={at("users_col_invited", {}, "Refs")}>
          <span class="admin-user-counter">
            <UsersRound size={13} />
            <span>{user.invited_users_count ?? 0}</span>
          </span>
        </td>
        <td data-label={at("status", {}, "Status")}>
          <AdminBadge variant={badge.variant} wrap>{badge.label}</AdminBadge>
        </td>
        <td
          class="admin-users-cell-date admin-cell-mono"
          data-label={at("users_col_subscription_expires", {}, "Expires")}
        >
          {fmtDateShort(user.subscription_expires_at || user.panel_status_expired_at)}
        </td>
        <td
          class="admin-users-cell-date admin-cell-mono"
          data-label={at("users_col_registration", {}, "Registered")}
        >
          {fmtDateShort(user.registration_date)}
        </td>
        {#each usersExtensionColumns as column (column.id)}
          <td class="admin-users-cell-extension" data-label={column.label}>
            {user.extension_values?.[column.id] ?? "—"}
          </td>
        {/each}
      </tr>
    {/snippet}
  </VirtualTableRows>
</AdminTable>

<style>
  .user-select-cell {
    text-align: center;
  }

  .user-select-cell :global(.ui-checkbox) {
    vertical-align: middle;
  }

  .bulk-selected > td {
    background: color-mix(in srgb, var(--accent) 10%, transparent);
  }

  .admin-users-cell-premium {
    white-space: nowrap;
  }

  .admin-users-cell-premium :global(.admin-user-premium-badge) {
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 11px;
    font-variant-numeric: tabular-nums;
  }

  .admin-user-premium-placeholder {
    color: var(--admin-dim);
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }

  .admin-users-cell-money,
  .admin-users-cell-counter,
  .admin-users-cell-date {
    overflow-wrap: anywhere;
  }

  .admin-user-balance-value {
    color: var(--admin-text);
    font-size: 12px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }

  .admin-user-counter {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    color: var(--admin-text);
    font-size: 12px;
    font-weight: 650;
    font-variant-numeric: tabular-nums;
  }

  .admin-user-counter :global(svg) {
    color: var(--admin-muted);
    flex: 0 0 auto;
  }

  .admin-users-cell-date {
    font-size: 12px;
    color: var(--admin-muted);
  }

  .admin-users-cell-extension {
    overflow-wrap: anywhere;
  }
</style>
