<script lang="ts">
  import { Checkbox, Input } from "$components/ui/index.js";
  import { ShieldX, Sliders, X, UsersRound } from "$components/ui/icons.js";
  import { tick } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import { Label } from "$components/ui/primitives.js";
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminSelect,
    AdminListToolbar,
    AdminSortHeader,
    AdminTable,
    AdminTableSkeleton,
    AdminUserCell,
    AdminSubscriptionPlan,
    VirtualTableRows,
  } from "$components/patterns/admin/index.js";
  import type { AdminUser } from "$lib/admin/stores/usersStore";
  import type {
    AdminUserExtensionColumn,
    AdminUserExtensionFilter,
    BulkSelectionUser,
  } from "$lib/admin/stores/usersStoreState";
  import type { AdminBadgeVariant } from "$components/patterns/admin/types";
  import { BLACKLIST_STATUS_EXTENSION, USERS_PAGE_SIZE } from "$lib/admin/stores/usersStoreState";
  import type {
    UsersAdvancedFilters,
    UsersExtensionSelections,
  } from "$lib/admin/usersRouteFilters";
  import type {
    BulkUserAction,
    BulkUserActionResult,
  } from "$lib/admin/stores/usersStoreBulkActions";
  import UsersListPagination from "./UsersListPagination.svelte";
  import UserAdvancedFilters from "./UserAdvancedFilters.svelte";
  import UserMobileCard from "./UserMobileCard.svelte";
  import UserBulkActionDialog from "./UserBulkActionDialog.svelte";
  import UserBulkActionBar from "./UserBulkActionBar.svelte";
  import { openUserOnClick } from "./openUserOnClick";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type SelectOption = { value: string; label: string };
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
  type ComponentCallback = () => void;
  type FilterChip = { key: string; label: string; value: string };
  const ALL_EXTENSION_OPTIONS = "*";
  type TrafficBadge =
    | {
        state?: string;
        used_bytes?: number | string | null;
        limit_bytes?: number | string | null;
      }
    | null
    | undefined;
  type UsersStoreBridge = {
    updateState: (patch: Record<string, unknown>) => void;
    loadUsers: () => void | Promise<void>;
    openUser: (user: AdminUser) => void;
    selectMatchingUsers: () => Promise<BulkSelectionUser[] | null>;
  };
  type UsersTableBridge = { rows: readonly AdminUser[] };

  let {
    at,
    currentLang,
    usersStore,
    onOpenUserCard,
    onOpenGraph,
    usersTable,
    usersFilterSheetOpen = $bindable(false),
    usersFilter,
    usersPanelStatus,
    usersPremiumTraffic,
    usersTariffFilter,
    usersExtensionColumns,
    usersExtensionFilterOptions,
    usersExtensionFilters,
    updateUsersExtensionFilter,
    usersQuery,
    usersAppliedQuery,
    usersTotal,
    usersPage,
    usersPageCount,
    usersLoading,
    usersPageSize,
    usersAdvancedFilters,
    updateAdvancedFilters,
    squadItems,
    squadLoading,
    loadSquads,
    USERS_FILTER_OPTIONS,
    USERS_PANEL_STATUS_OPTIONS,
    USERS_PREMIUM_TRAFFIC_OPTIONS,
    USERS_TARIFF_OPTIONS,
    activeUsersFilterCount,
    activeUserFilterChips,
    userBalanceEnabled,
    partnerBalanceEnabled,
    partnerBalanceVisible,
    setShowPartnerBalance,
    updateUsersFilter,
    updateUsersPanelStatus,
    updateUsersPremiumTraffic,
    updateUsersTariffFilter,
    updateToolbarUsersFilter,
    updateToolbarPanelStatus,
    updateToolbarPremiumTraffic,
    resetUsersFilters,
    clearUsersFilter,
    handleUsersSearchInput,
    handleUsersSearchKeydown,
    userTableColumns,
    sortState,
    sortTitle,
    toggleUsersSortForColumn,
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
  }: {
    at: TranslateFn;
    currentLang: string;
    usersStore: UsersStoreBridge;
    onOpenUserCard: (userId: unknown) => void;
    onOpenGraph: () => void;
    usersTable: UsersTableBridge;
    usersFilterSheetOpen: boolean;
    usersFilter: string;
    usersPanelStatus: string;
    usersPremiumTraffic: string;
    usersTariffFilter: string;
    usersExtensionColumns: AdminUserExtensionColumn[];
    usersExtensionFilterOptions: AdminUserExtensionFilter[];
    usersExtensionFilters: UsersExtensionSelections;
    updateUsersExtensionFilter: (id: string, value: string) => void;
    usersQuery: string;
    usersAppliedQuery: string;
    usersTotal: number;
    usersPage: number;
    usersPageCount: number;
    usersLoading: boolean;
    usersPageSize: number;
    usersAdvancedFilters: UsersAdvancedFilters;
    updateAdvancedFilters: (filters: UsersAdvancedFilters) => void;
    squadItems: SelectOption[];
    squadLoading: boolean;
    loadSquads: () => void | Promise<void>;
    USERS_FILTER_OPTIONS: SelectOption[];
    USERS_PANEL_STATUS_OPTIONS: SelectOption[];
    USERS_PREMIUM_TRAFFIC_OPTIONS: SelectOption[];
    USERS_TARIFF_OPTIONS: SelectOption[];
    activeUsersFilterCount: number;
    activeUserFilterChips: FilterChip[];
    userBalanceEnabled: boolean;
    partnerBalanceEnabled: boolean;
    partnerBalanceVisible: boolean;
    setShowPartnerBalance: (visible: boolean) => void;
    updateUsersFilter: ComponentCallback;
    updateUsersPanelStatus: ComponentCallback;
    updateUsersPremiumTraffic: ComponentCallback;
    updateUsersTariffFilter: (value: string) => void;
    updateToolbarUsersFilter: ComponentCallback;
    updateToolbarPanelStatus: ComponentCallback;
    updateToolbarPremiumTraffic: ComponentCallback;
    resetUsersFilters: () => void;
    clearUsersFilter: (key: string) => void;
    handleUsersSearchInput: (event: Event) => void;
    handleUsersSearchKeydown: (event: KeyboardEvent) => void;
    userTableColumns: UserTableColumn[];
    sortState: (column: SortColumn | undefined) => "none" | "ascending" | "descending";
    sortTitle: (column: SortColumn) => string;
    toggleUsersSortForColumn: (column: UserTableColumn) => void;
    resolvedAvatarUrl: (user: AdminUser) => string;
    panelStatusBadge: (user: AdminUser) => { label?: string; variant?: AdminBadgeVariant };
    userInitials: (user: AdminUser) => string;
    userDisplayName: (user: AdminUser) => string;
    userSecondaryName: (user: AdminUser) => string;
    premiumTrafficBadgeVariant: (pt: TrafficBadge) => AdminBadgeVariant;
    premiumTrafficBadgeText: (pt: TrafficBadge) => string;
    rowPaymentsTotal: (user: AdminUser) => string;
    rowBalance: (user: AdminUser, source: "user" | "partner") => string;
    fmtDateShort: (value: string | null | undefined) => string;
  } = $props();
  const mobile = new MediaQuery("max-width: 720px", false);
  const columnWidths = $derived(["40px", ...userTableColumns.map((column) => column.width)]);
  const blacklistFilter = $derived(
    usersExtensionFilterOptions.find(({ id }) => id === BLACKLIST_STATUS_EXTENSION)
  );
  const selectionScope = $derived(
    JSON.stringify([
      usersAppliedQuery,
      usersFilter,
      usersPanelStatus,
      usersPremiumTraffic,
      usersTariffFilter,
      usersExtensionFilters,
      usersAdvancedFilters,
    ])
  );
  type UserId = BulkSelectionUser["user_id"];
  type Selection = { scope: string; users: Map<UserId, BulkSelectionUser> };
  let selection = $state.raw<Selection>({ scope: "", users: new Map() });
  let bulkAction = $state.raw<{ type: BulkUserAction["type"]; users: BulkSelectionUser[] } | null>(
    null
  );
  let selectingMatching = $state(false);
  let bulkTrigger: HTMLElement | null = null;
  let list: HTMLDivElement | undefined = $state();
  const selectedUsers = $derived(
    selection.scope === selectionScope ? selection.users : new Map<UserId, BulkSelectionUser>()
  );
  const pageSelectionCount = $derived(
    usersTable.rows.filter(({ user_id }) => selectedUsers.has(user_id)).length
  );
  const pageSelected = $derived(
    pageSelectionCount > 0 && pageSelectionCount === usersTable.rows.length
  );
  const selectionBusy = $derived(usersLoading || selectingMatching);

  $effect(() => {
    if (selection.scope !== selectionScope) {
      selection = { scope: selectionScope, users: new Map() };
    }
  });

  function openFilters() {
    if (!squadItems.length && !squadLoading) void loadSquads();
    usersFilterSheetOpen = true;
  }

  function toggleUser(user: AdminUser, checked: boolean) {
    const users = new Map(selectedUsers);
    if (checked) users.set(user.user_id, user);
    else users.delete(user.user_id);
    selection = { scope: selectionScope, users };
  }

  function togglePage() {
    const users = new Map(selectedUsers);
    for (const user of usersTable.rows) {
      if (pageSelected) users.delete(user.user_id);
      else users.set(user.user_id, user);
    }
    selection = { scope: selectionScope, users };
  }

  async function selectMatching() {
    if (selectionBusy) return;
    const scope = selectionScope;
    selectingMatching = true;
    try {
      const users = await usersStore.selectMatchingUsers();
      if (users && scope === selectionScope) {
        selection = { scope, users: new Map(users.map((user) => [user.user_id, user])) };
      }
    } finally {
      selectingMatching = false;
    }
  }

  function openBulkAction(type: BulkUserAction["type"], trigger: HTMLElement | null) {
    if (!selectedUsers.size || selectionBusy) return;
    bulkTrigger = trigger;
    bulkAction = { type, users: Array.from(selectedUsers.values()) };
  }

  async function closeBulkAction(results: readonly BulkUserActionResult[]) {
    const users = new Map(selectedUsers);
    for (const result of results) {
      if (result.status !== "rejected") users.delete(result.userId);
    }
    selection = { scope: selectionScope, users };
    bulkAction = null;
    await tick();
    if (bulkTrigger?.isConnected) bulkTrigger.focus();
    else {
      const checkboxes = list?.querySelectorAll<HTMLElement>("[data-users-select-page]");
      Array.from(checkboxes ?? [])
        .find((checkbox) => checkbox.getClientRects().length)
        ?.focus();
    }
    bulkTrigger = null;
  }
</script>

{#snippet blacklistIcon()}
  <ShieldX size={16} />
{/snippet}

{#snippet renderExtensionSelect(filter: AdminUserExtensionFilter, compact = false)}
  {@const selected = filter.options.find(({ value }) => value === usersExtensionFilters[filter.id])}
  <AdminSelect
    value={selected?.value ?? ALL_EXTENSION_OPTIONS}
    items={[
      { value: ALL_EXTENSION_OPTIONS, label: at("filter_all", {}, "All") },
      ...filter.options,
    ]}
    class={compact && selected ? "admin-users-blacklist-active" : "admin-toolbar-select"}
    ariaLabel={filter.label}
    align={compact ? "end" : "start"}
    triggerIcon={compact ? blacklistIcon : undefined}
    onValueChange={(value) =>
      updateUsersExtensionFilter(filter.id, value === ALL_EXTENSION_OPTIONS ? "" : value)}
  />
{/snippet}

{#snippet renderExtensionFilters(includeBlacklist: boolean)}
  {#each usersExtensionFilterOptions.filter(({ id }) => includeBlacklist || id !== BLACKLIST_STATUS_EXTENSION) as filter (filter.id)}
    <Label.Root class="admin-toolbar-field admin-users-filter-field">
      <span class="admin-toolbar-field-label">{filter.label}</span>
      {@render renderExtensionSelect(filter)}
    </Label.Root>
  {/each}
{/snippet}

{#snippet renderUserFilterControls()}
  {@render renderTariffFilter()}
  <Label.Root class="admin-toolbar-field admin-users-filter-field">
    <span class="admin-toolbar-field-label">{at("filter", {}, "Filter")}</span>
    <AdminSelect
      value={usersFilter}
      items={USERS_FILTER_OPTIONS}
      class="admin-toolbar-select"
      ariaLabel={at("filter", {}, "Filter")}
      onValueChange={updateUsersFilter}
    />
  </Label.Root>

  <Label.Root class="admin-toolbar-field admin-users-filter-field">
    <span class="admin-toolbar-field-label">{at("panel_status", {}, "Panel status")}</span>
    <AdminSelect
      value={usersPanelStatus}
      items={USERS_PANEL_STATUS_OPTIONS}
      class="admin-toolbar-select"
      ariaLabel={at("panel_status", {}, "Panel status")}
      onValueChange={updateUsersPanelStatus}
    />
  </Label.Root>

  <Label.Root class="admin-toolbar-field admin-users-filter-field">
    <span class="admin-toolbar-field-label"
      >{at("premium_traffic_filter_label", {}, "Premium traffic")}</span
    >
    <AdminSelect
      value={usersPremiumTraffic}
      items={USERS_PREMIUM_TRAFFIC_OPTIONS}
      class="admin-toolbar-select"
      ariaLabel={at("premium_traffic_filter_label", {}, "Premium traffic")}
      onValueChange={updateUsersPremiumTraffic}
    />
  </Label.Root>
  {@render renderExtensionFilters(true)}
{/snippet}

{#snippet renderTariffFilter()}
  <Label.Root class="admin-toolbar-field admin-users-filter-field">
    <span class="admin-toolbar-field-label">{at("users_filter_tariff", {}, "Tariff / trial")}</span>
    <AdminSelect
      value={usersTariffFilter}
      items={USERS_TARIFF_OPTIONS}
      class="admin-toolbar-select"
      ariaLabel={at("users_filter_tariff", {}, "Tariff / trial")}
      onValueChange={updateUsersTariffFilter}
    />
  </Label.Root>
{/snippet}

{#snippet renderActiveUserFilterChips()}
  {#if activeUsersFilterCount}
    <div class="admin-users-filter-chips" aria-label={at("active_filters", {}, "Active filters")}>
      {#each activeUserFilterChips as chip (chip.key)}
        <span class="admin-users-filter-chip">
          <span class="admin-users-filter-chip-text">
            <strong>{chip.label}</strong>
            <span>{chip.value}</span>
          </span>
          <button
            type="button"
            aria-label={at("clear_filter", { label: chip.label }, "Clear {label}")}
            onclick={() => clearUsersFilter(chip.key)}
          >
            <X size={12} />
          </button>
        </span>
      {/each}
    </div>
  {/if}
{/snippet}

{#snippet filterButton()}
  <AdminButton
    variant={activeUsersFilterCount ? "primary" : "default"}
    class="admin-users-filter-toggle"
    aria-label={activeUsersFilterCount ? undefined : at("users_filters_open", {}, "Open filters")}
    aria-haspopup="dialog"
    aria-expanded={usersFilterSheetOpen}
    onclick={openFilters}
  >
    <Sliders size={15} />
    {activeUsersFilterCount
      ? at("users_filters_count", { count: activeUsersFilterCount }, "Filters ({count})")
      : at("filters", {}, "Filters")}
  </AdminButton>
{/snippet}

<AdminListToolbar
  total={usersTotal}
  totalLabel={at("total", {}, "Total")}
  mobileFilterMode="dialog"
  columns={4}
  filterBasis={blacklistFilter ? "420px" : undefined}
  class="admin-users-toolbar"
>
  {#snippet search()}
    <Input
      type="search"
      class="input"
      placeholder={at("users_search_placeholder", {}, "Minishop ID, @username, or email")}
      value={usersQuery}
      oninput={handleUsersSearchInput}
      onkeydown={handleUsersSearchKeydown}
    />
  {/snippet}
  {#snippet searchActions()}
    <AdminButton
      class="admin-users-search-button"
      onclick={() => {
        usersStore.updateState({ usersPage: 0 });
        usersStore.loadUsers();
      }}>{at("find", {}, "Find")}</AdminButton
    >
    {#if !mobile.current}{@render filterButton()}{/if}
  {/snippet}
  {#snippet mobileFilters()}
    {#if mobile.current}{@render filterButton()}{/if}
  {/snippet}
  {#snippet actions()}
    <div class="admin-users-graph-actions">
      <AdminButton data-admin-action="open-relationships-graph" onclick={onOpenGraph}>
        <UsersRound size={15} />{at("relationships_open", {}, "Referral graph")}
      </AdminButton>
      {#if blacklistFilter}
        {@render renderExtensionSelect(blacklistFilter, true)}
      {/if}
    </div>
  {/snippet}
  {#snippet filters()}
    {@render renderTariffFilter()}
    <Label.Root class="admin-toolbar-field">
      <span class="admin-toolbar-field-label">{at("filter", {}, "Filter")}</span>
      <AdminSelect
        value={usersFilter}
        items={USERS_FILTER_OPTIONS}
        class="admin-toolbar-select"
        ariaLabel={at("filter", {}, "Filter")}
        onValueChange={updateToolbarUsersFilter}
      />
    </Label.Root>

    <Label.Root class="admin-toolbar-field">
      <span class="admin-toolbar-field-label">{at("panel_status", {}, "Panel status")}</span>
      <AdminSelect
        value={usersPanelStatus}
        items={USERS_PANEL_STATUS_OPTIONS}
        class="admin-toolbar-select"
        ariaLabel={at("panel_status", {}, "Panel status")}
        onValueChange={updateToolbarPanelStatus}
      />
    </Label.Root>

    <Label.Root class="admin-toolbar-field">
      <span class="admin-toolbar-field-label"
        >{at("premium_traffic_filter_label", {}, "Premium traffic")}</span
      >
      <AdminSelect
        value={usersPremiumTraffic}
        items={USERS_PREMIUM_TRAFFIC_OPTIONS}
        class="admin-toolbar-select"
        ariaLabel={at("premium_traffic_filter_label", {}, "Premium traffic")}
        onValueChange={updateToolbarPremiumTraffic}
      />
    </Label.Root>
    {@render renderExtensionFilters(false)}
  {/snippet}
  {#snippet footer()}
    {@render renderActiveUserFilterChips()}
    <p class="admin-users-tariff-hint">
      {at(
        "users_tariff_history_hint",
        {},
        "For users without an active subscription, the latest subscription is shown."
      )}
    </p>
  {/snippet}
</AdminListToolbar>

{#if usersFilterSheetOpen}
  <UserAdvancedFilters
    {at}
    {currentLang}
    {squadItems}
    {squadLoading}
    {activeUsersFilterCount}
    initialFilters={usersAdvancedFilters}
    basicFilters={renderUserFilterControls}
    activeChips={renderActiveUserFilterChips}
    onreset={resetUsersFilters}
    onapply={(filters) => {
      if (JSON.stringify(filters) !== JSON.stringify(usersAdvancedFilters))
        updateAdvancedFilters(filters);
    }}
    onclose={() => (usersFilterSheetOpen = false)}
  >
    {#snippet displayOptions()}
      {#if partnerBalanceEnabled}
        <label class="admin-users-display-option">
          <Checkbox checked={partnerBalanceVisible} onCheckedChange={setShowPartnerBalance} />
          {at("users_show_partner_balance", {}, "Show partner balance")}
        </label>
      {/if}
    {/snippet}
  </UserAdvancedFilters>
{/if}

{#snippet selectPage(id?: string)}
  <Checkbox
    class="admin-users-select-checkbox"
    {id}
    data-users-select-page
    checked={pageSelected}
    indeterminate={pageSelectionCount > 0 && !pageSelected}
    ariaLabel={at("users_bulk_select_page")}
    disabled={selectionBusy}
    onCheckedChange={togglePage}
  />
{/snippet}

<div class="admin-users-table-wrap" aria-busy={usersLoading} bind:this={list}>
  {#if usersTable.rows.length}
    <div class="mobile-page-select">
      {@render selectPage("admin-users-mobile-page-select")}
      <Label.Root for="admin-users-mobile-page-select">
        {at("users_bulk_select_page")}
      </Label.Root>
    </div>
  {/if}
  {#if selectedUsers.size}
    <UserBulkActionBar
      {at}
      count={selectedUsers.size}
      busy={selectionBusy}
      matchingCount={usersTotal > selectedUsers.size ? usersTotal : 0}
      onmatching={selectMatching}
      onclear={() => (selection = { scope: selectionScope, users: new Map() })}
      onaction={openBulkAction}
    />
  {/if}
  {#if usersLoading && !usersTable.rows.length}
    <AdminTableSkeleton
      headers={["", ...userTableColumns.map((column) => column.label)]}
      rows={USERS_PAGE_SIZE}
      rowHeight={76}
      preserveRowHeightOnMobile
      class="admin-users-table"
      {columnWidths}
    />
  {:else if !usersTable.rows.length}
    <AdminEmptyState tone="card"
      ><span class="admin-muted">{at("users_empty", {}, "No users found")}</span></AdminEmptyState
    >
  {:else}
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
        rows={usersTable.rows}
        colspan={columnWidths.length}
        rowHeight={76}
        getKey={(user) => user.user_id}
      >
        {#snippet children(user)}
          {@const avatar = resolvedAvatarUrl(user)}
          {@const badge = panelStatusBadge(user)}
          <tr
            class="is-clickable"
            class:bulk-selected={selectedUsers.has(user.user_id)}
            data-user-id={user.user_id}
            {@attach openUserOnClick(() => onOpenUserCard(user))}
          >
            <td class="user-select-cell">
              <Checkbox
                class="admin-users-select-checkbox"
                ariaLabel={at("users_bulk_select_user", { user: userDisplayName(user) })}
                checked={selectedUsers.has(user.user_id)}
                disabled={selectionBusy}
                onCheckedChange={(checked) => toggleUser(user, checked)}
              />
            </td>
            <td
              class="admin-users-cell-user admin-cell-primary"
              data-label={at("user", {}, "User")}
            >
              <AdminUserCell
                name={userDisplayName(user)}
                secondary={userSecondaryName(user)}
                idText={user.minishop_id || ""}
                initials={userInitials(user)}
                avatarUrl={avatar}
                onopen={() => onOpenUserCard(user)}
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
                <span class="admin-user-premium-placeholder"
                  >{at("premium_traffic_na", {}, "—")}</span
                >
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

    <ul class="admin-users-mobile-list">
      {#each usersTable.rows as user (user.user_id)}
        <UserMobileCard
          {at}
          {currentLang}
          {user}
          onopen={() => onOpenUserCard(user)}
          selected={selectedUsers.has(user.user_id)}
          selectionDisabled={usersLoading}
          onselect={(checked) => toggleUser(user, checked)}
          {resolvedAvatarUrl}
          {panelStatusBadge}
          {userInitials}
          {userDisplayName}
          {userSecondaryName}
          {premiumTrafficBadgeVariant}
          {premiumTrafficBadgeText}
          {rowPaymentsTotal}
          {rowBalance}
          {userBalanceEnabled}
          partnerBalanceEnabled={partnerBalanceVisible}
          extensionColumns={usersExtensionColumns}
          {fmtDateShort}
        />
      {/each}
    </ul>
  {/if}
</div>

{#if bulkAction}
  <UserBulkActionDialog
    {at}
    {currentLang}
    type={bulkAction.type}
    users={bulkAction.users}
    onclose={closeBulkAction}
  />
{/if}

<UsersListPagination
  {at}
  page={usersPage}
  pageCount={usersPageCount}
  pageSize={usersPageSize}
  total={usersTotal}
  disabled={usersLoading}
  onPageChange={(page) => {
    usersStore.updateState({ usersPage: page });
    usersStore.loadUsers();
  }}
  onPageSizeChange={(size) => {
    usersStore.updateState({ usersPageSize: size, usersPage: 0 });
    usersStore.loadUsers();
  }}
/>

<style>
  .admin-users-graph-actions {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .admin-users-graph-actions :global(.admin-users-blacklist-active) {
    --control-border: var(--accent);
    color: var(--accent);
  }

  .admin-users-display-option {
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
  }

  .admin-users-tariff-hint {
    margin: 0;
    color: var(--admin-muted);
    font-size: 11px;
    line-height: 1.5;
  }
  :global(.admin-users-search-button) {
    min-width: 82px;
  }

  :global(.admin-btn.admin-users-filter-toggle) {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    min-width: 0;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  .admin-users-filter-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    min-width: 0;
  }

  .admin-users-filter-chip {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    max-width: 100%;
    min-height: 28px;
    padding: 3px 5px 3px 10px;
    border: 1px solid var(--admin-border);
    border-radius: 999px;
    background: color-mix(in srgb, var(--admin-muted) 8%, transparent);
    color: var(--admin-text);
    font-size: 12px;
  }

  .admin-users-filter-chip-text {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
    max-width: 260px;
  }

  .admin-users-filter-chip strong {
    color: var(--admin-muted);
    font-size: 11px;
    font-weight: 650;
  }

  .admin-users-filter-chip-text > span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .admin-users-filter-chip button {
    display: inline-grid;
    width: 20px;
    height: 20px;
    place-items: center;
    border: 0;
    border-radius: 999px;
    background: transparent;
    color: var(--admin-muted);
    cursor: pointer;
  }

  .admin-users-filter-chip button:hover,
  .admin-users-filter-chip button:focus-visible {
    background: color-mix(in srgb, var(--admin-muted) 14%, transparent);
    color: var(--admin-text);
    outline: none;
  }

  .admin-users-table-wrap :global(.admin-table-wrap) {
    overflow-x: auto;
  }

  .admin-users-table-wrap[aria-busy="true"]
    :global(.admin-users-table:not(.admin-table-skeleton) tbody),
  .admin-users-table-wrap[aria-busy="true"] .admin-users-mobile-list {
    opacity: 0.65;
  }

  .admin-users-mobile-list {
    display: none;
  }

  .mobile-page-select {
    display: none;
  }

  .user-select-cell {
    text-align: center;
  }

  .user-select-cell :global(.ui-checkbox) {
    vertical-align: middle;
  }

  .bulk-selected > td {
    background: color-mix(in srgb, var(--accent) 10%, transparent);
  }

  @media (min-width: 721px) {
    .admin-users-table-wrap :global(.admin-users-table :is(th, td)) {
      padding-inline: 8px;
    }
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

  @media (max-width: 720px) {
    .mobile-page-select {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 0 4px 6px;
      color: var(--admin-muted);
      font-size: 13px;
    }

    .mobile-page-select :global(label) {
      display: flex;
      align-items: center;
      min-height: 32px;
      cursor: pointer;
    }

    :global(.admin-users-search-button) {
      min-width: 0;
      padding-inline: 10px;
    }

    :global(.admin-btn.admin-users-filter-toggle) {
      display: inline-flex;
      min-width: 38px;
      padding-inline: 10px;
    }

    .admin-users-filter-chips {
      gap: 5px;
    }

    .admin-users-filter-chip-text {
      max-width: min(250px, calc(100vw - 96px));
    }

    .admin-users-table-wrap
      :global(.admin-table-wrap:has(.admin-users-table:not(.admin-table-skeleton))) {
      display: none;
    }

    .admin-users-mobile-list {
      display: grid;
      gap: 10px;
      width: 100%;
      min-width: 0;
      margin: 0;
      padding: 0;
      list-style: none;
    }
  }
</style>
