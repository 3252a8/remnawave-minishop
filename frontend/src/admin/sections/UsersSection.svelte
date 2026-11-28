<script lang="ts">
  import { getTariffsStore, getUsersStore } from "$lib/admin/context";
  import { onMount } from "svelte";
  import { trafficOfLabel } from "../../lib/admin/format.js";
  import { TableHandler } from "@vincjo/datatables";
  import UsersView from "./users/UsersView.svelte";
  import type { AdminUser } from "../../lib/admin/stores/usersStore";
  import {
    normalizeUsersRouteFilters,
    USERS_ADVANCED_FILTER_KEYS,
    type UsersAdvancedFilters,
    type UsersBuiltInFilterKey,
    type UsersExtensionSelections,
    type UsersRouteFilters,
  } from "../../lib/admin/usersRouteFilters";
  import type { AdminBadgeVariant } from "$components/patterns/admin/types";
  import { tariffFilterOptions } from "$lib/admin/subscriptionPlans";
  import { openUserRelationshipsGraph, userRelationshipsRoute } from "$lib/admin/userRelationships";
  import UserRelationshipsGraph from "./users/UserRelationshipsGraph.svelte";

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
  type FilterPatch = Partial<Record<UsersBuiltInFilterKey, string>> & {
    usersExtensionFilters?: UsersExtensionSelections;
    usersAdvancedFilters?: UsersAdvancedFilters;
  };
  type FilterChip = { key: string; label: string; value: string };
  type UsersSectionProps = {
    routePrefix?: string;
    at?: TranslateFn;
    currentLang?: string;
    fmtDateShort?: (value: string | null | undefined) => string;
    fmtMoney?: (value: number, currency?: string | null) => string;
    panelStatusBadge?: (user: AdminUser) => { label?: string; variant?: AdminBadgeVariant };
    resolvedAvatarUrl?: (user: AdminUser) => string;
    userDisplayName?: (user: AdminUser) => string;
    userInitials?: (user: AdminUser) => string;
    userSecondaryName?: (user: AdminUser) => string;
    onUsersFiltersChange?: (filters: UsersRouteFilters) => void;
    onOpenUserCard?: (userId: unknown) => void;
  };
  type TrafficBadge =
    | {
        state?: string;
        used_bytes?: number | string | null;
        limit_bytes?: number | string | null;
      }
    | null
    | undefined;

  let {
    routePrefix = "",
    at = (key) => key,
    currentLang = "en",
    fmtDateShort = (value) => String(value || ""),
    fmtMoney = (value) => String(value),
    panelStatusBadge = () => ({}),
    resolvedAvatarUrl = () => "",
    userDisplayName = () => "",
    userInitials = () => "",
    userSecondaryName = () => "",
    onUsersFiltersChange = () => {},
    onOpenUserCard = (userId: unknown) => {
      void usersStore.openUser(Number(userId));
    },
  }: UsersSectionProps = $props();

  const usersStore = getUsersStore();
  const tariffsStore = getTariffsStore();
  let graphRoute = $state(userRelationshipsRoute());
  function closeGraph(): void {
    const url = new URL(window.location.href);
    url.searchParams.delete("view");
    url.searchParams.delete("focus");
    url.searchParams.delete("graph_kind");
    window.history.pushState(null, "", `${url.pathname}${url.search}${url.hash}`);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
  const usersTable = new TableHandler<AdminUser>();
  const usersState = $derived(usersStore);
  const users = $derived(usersState.users);
  const usersTotal = $derived(usersState.usersTotal);
  const usersPage = $derived(usersState.usersPage);
  const usersPageSize = $derived(usersState.usersPageSize);
  const usersAdvancedFilters = $derived(usersState.usersAdvancedFilters);
  const usersQuery = $derived(usersState.usersQuery);
  const usersFilter = $derived(usersState.usersFilter);
  const usersPanelStatus = $derived(usersState.usersPanelStatus);
  const usersPremiumTraffic = $derived(usersState.usersPremiumTraffic);
  const usersTariffFilter = $derived(usersState.usersTariffFilter);
  const usersExtensionColumns = $derived(usersState.usersExtensionColumns);
  const usersExtensionFilterOptions = $derived(usersState.usersExtensionFilterOptions);
  const usersExtensionFilters = $derived(usersState.usersExtensionFilters);
  const USERS_TARIFF_OPTIONS = $derived(
    tariffFilterOptions(usersState.usersTariffOptions, usersTariffFilter, currentLang, at)
  );
  const usersSort = $derived(usersState.usersSort);
  const usersLoading = $derived(usersState.usersLoading);
  const userBalanceEnabled = $derived(usersState.userBalanceEnabled);
  const partnerBalanceEnabled = $derived(usersState.partnerBalanceEnabled);
  const balanceCurrency = $derived(usersState.balanceCurrency);
  const balanceCurrencyScale = $derived(usersState.balanceCurrencyScale);

  $effect(() => {
    usersTable.setRows(users);
  });

  let usersFilterSheetOpen = $state(false);
  const usersPageCount = $derived(Math.max(1, Math.ceil(Number(usersTotal || 0) / usersPageSize)));

  const USERS_FILTER_OPTIONS = $derived([
    { value: "all", label: at("filter_all", {}, "All") },
    { value: "active", label: at("filter_not_banned", {}, "Not banned") },
    { value: "banned", label: at("filter_banned", {}, "Banned") },
    { value: "active_today", label: at("filter_active_today", {}, "Registered today") },
    { value: "referred", label: at("filter_referred", {}, "Referred users") },
    {
      value: "active_subscription",
      label: at("filter_active_subscription", {}, "With active subscription"),
    },
    { value: "paid", label: at("stats_label_paid_subs", {}, "Paid users") },
    { value: "free", label: at("stats_label_free_users", {}, "With free subscription") },
    { value: "trial", label: at("stats_label_trial_users", {}, "With trial subscription") },
    {
      value: "inactive_subscription",
      label: at("filter_inactive_subscription", {}, "Without active subscription"),
    },
    {
      value: "expired_subscription",
      label: at("filter_expired_subscription", {}, "With expired subscription"),
    },
    {
      value: "unmapped_tariff",
      label: at("filter_unmapped_tariff", {}, "Active subscription without tariff"),
    },
    { value: "tg_linked", label: at("filter_tg_linked", {}, "With Telegram") },
    { value: "no_tg", label: at("filter_no_tg", {}, "No Telegram") },
    { value: "email_linked", label: at("filter_email_linked", {}, "With email") },
    { value: "no_email", label: at("filter_no_email", {}, "No email") },
    { value: "panel_linked", label: at("filter_panel_linked", {}, "With panel") },
  ] satisfies SelectOption[]);

  const SORT_COLUMNS = {
    user: { asc: "name_asc", desc: "name_desc", defaultDirection: "asc" },
    premium: { asc: "premium_ratio_asc", desc: "premium_ratio_desc", defaultDirection: "desc" },
    paymentsTotal: {
      asc: "payments_total_asc",
      desc: "payments_total_desc",
      defaultDirection: "desc",
    },
    paymentsCount: {
      asc: "payments_count_asc",
      desc: "payments_count_desc",
      defaultDirection: "desc",
    },
    invited: {
      asc: "invited_users_count_asc",
      desc: "invited_users_count_desc",
      defaultDirection: "desc",
    },
    status: { asc: "status_asc", desc: "status_desc", defaultDirection: "asc" },
    subscriptionExpires: {
      asc: "subscription_expires_at_asc",
      desc: "subscription_expires_at_desc",
      defaultDirection: "asc",
    },
    registration: { asc: "registered_asc", desc: "registered_desc", defaultDirection: "desc" },
  } satisfies Record<string, SortColumn>;

  const USERS_PANEL_STATUS_OPTIONS = $derived([
    { value: "all", label: at("panel_status_all", {}, "All statuses") },
    { value: "active", label: at("status_active", {}, "active") },
    { value: "expired", label: at("status_expired", {}, "expired") },
    { value: "limited", label: at("status_limited", {}, "limited") },
  ] satisfies SelectOption[]);

  const USERS_PREMIUM_TRAFFIC_OPTIONS = $derived([
    { value: "all", label: at("premium_traffic_filter_all", {}, "All") },
    { value: "none", label: at("premium_traffic_filter_none", {}, "No tariff limit") },
    {
      value: "unlimited",
      label: at("premium_traffic_filter_unlimited", {}, "Unlimited (override)"),
    },
    { value: "good", label: at("premium_traffic_filter_good", {}, "Premium: OK") },
    { value: "warn", label: at("premium_traffic_filter_warn", {}, "Premium: low") },
    { value: "critical", label: at("premium_traffic_filter_critical", {}, "Premium: depleted") },
  ] satisfies SelectOption[]);

  function optionLabel(options: SelectOption[], value: string): string {
    return options.find((item) => item.value === value)?.label || value;
  }

  function updateUsersFilterState(patch: FilterPatch): void {
    const filters = normalizeUsersRouteFilters({
      usersFilter: patch.usersFilter ?? usersFilter,
      usersPanelStatus: patch.usersPanelStatus ?? usersPanelStatus,
      usersPremiumTraffic: patch.usersPremiumTraffic ?? usersPremiumTraffic,
      usersTariffFilter: patch.usersTariffFilter ?? usersTariffFilter,
      usersExtensionFilters: patch.usersExtensionFilters ?? usersExtensionFilters,
      usersAdvancedFilters: patch.usersAdvancedFilters ?? usersAdvancedFilters,
    });
    usersStore.updateState({ ...filters, usersPage: 0 });
    onUsersFiltersChange(filters);
    void usersStore.loadUsers();
  }

  const updateUsersFilter = ((value: string) =>
    updateUsersFilterState({ usersFilter: value })) as ComponentCallback;
  const updateUsersPanelStatus = ((value: string) =>
    updateUsersFilterState({ usersPanelStatus: value })) as ComponentCallback;
  const updateUsersPremiumTraffic = ((value: string) =>
    updateUsersFilterState({ usersPremiumTraffic: value })) as ComponentCallback;
  const updateUsersTariffFilter = (value: string) =>
    updateUsersFilterState({ usersTariffFilter: value });
  const updateToolbarUsersFilter = ((value: string) => {
    updateUsersFilterState({ usersFilter: value });
  }) as ComponentCallback;
  const updateToolbarPanelStatus = ((value: string) => {
    updateUsersFilterState({ usersPanelStatus: value });
  }) as ComponentCallback;
  const updateToolbarPremiumTraffic = ((value: string) => {
    updateUsersFilterState({ usersPremiumTraffic: value });
  }) as ComponentCallback;

  function updateUsersExtensionFilter(id: string, value: string): void {
    const selections = { ...usersExtensionFilters };
    if (value) selections[id] = value;
    else delete selections[id];
    updateUsersFilterState({ usersExtensionFilters: selections });
  }

  function resetUsersFilters(): void {
    updateUsersFilterState({
      usersFilter: "all",
      usersPanelStatus: "all",
      usersPremiumTraffic: "all",
      usersTariffFilter: "all",
      usersExtensionFilters: {},
      usersAdvancedFilters: {},
    });
  }

  function clearUsersFilter(key: string): void {
    const advancedKey = USERS_ADVANCED_FILTER_KEYS.find((candidate) => candidate === key);
    if (advancedKey) {
      updateUsersFilterState({
        usersAdvancedFilters: { ...usersAdvancedFilters, [advancedKey]: "" },
      });
      return;
    }
    switch (key) {
      case "usersFilter":
      case "usersPanelStatus":
      case "usersPremiumTraffic":
      case "usersTariffFilter":
        updateUsersFilterState({ [key]: "all" });
        break;
      default:
        updateUsersExtensionFilter(key, "");
    }
  }

  function isFilterChip(value: FilterChip | false): value is FilterChip {
    return Boolean(value);
  }

  function premiumTrafficBadgeVariant(pt: TrafficBadge): AdminBadgeVariant {
    if (!pt || pt.state === "none") return "muted";
    if (pt.state === "unlimited" || pt.state === "good") return "success";
    if (pt.state === "warn") return "warning";
    return "danger";
  }

  function premiumTrafficBadgeText(pt: TrafficBadge): string {
    if (!pt || pt.state === "none") return "";
    if (pt.state === "unlimited") return trafficOfLabel(pt.used_bytes, 0);
    return trafficOfLabel(pt.used_bytes, pt.limit_bytes);
  }

  const userTableColumns: UserTableColumn[] = $derived([
    { key: "user", label: at("user", {}, "User"), width: "200px", sort: SORT_COLUMNS.user },
    { key: "tariff", label: at("users_col_tariff", {}, "Tariff / trial"), width: "144px" },
    ...(userBalanceEnabled
      ? [{ key: "userBalance", label: at("users_col_user_balance", {}, "Balance"), width: "118px" }]
      : []),
    ...(partnerBalanceEnabled
      ? [
          {
            key: "partnerBalance",
            label: at("users_col_partner_balance", {}, "Partner balance"),
            width: "136px",
          },
        ]
      : []),
    {
      key: "premium",
      width: "128px",
      label: at("premium_traffic_filter_label", {}, "Premium traffic"),
      sort: SORT_COLUMNS.premium,
    },
    {
      key: "paymentsTotal",
      width: "112px",
      label: at("users_col_payments_total", {}, "Paid total"),
      sort: SORT_COLUMNS.paymentsTotal,
    },
    {
      key: "paymentsCount",
      width: "96px",
      label: at("users_col_payments_count", {}, "Payments"),
      sort: SORT_COLUMNS.paymentsCount,
    },
    {
      key: "invited",
      width: "124px",
      label: at("users_col_invited", {}, "Invited"),
      sort: SORT_COLUMNS.invited,
    },
    { key: "status", label: at("status", {}, "Status"), width: "132px", sort: SORT_COLUMNS.status },
    {
      key: "subscriptionExpires",
      width: "112px",
      label: at("users_col_subscription_expires", {}, "Expires"),
      sort: SORT_COLUMNS.subscriptionExpires,
    },
    {
      key: "registration",
      width: "122px",
      label: at("users_col_registration", {}, "Registered"),
      sort: SORT_COLUMNS.registration,
    },
    ...usersExtensionColumns.map(({ id, label }) => ({ key: id, label, width: "144px" })),
  ]);

  function sortState(column: SortColumn | undefined): "none" | "ascending" | "descending" {
    if (!column) return "none";
    if (usersSort === column.asc) return "ascending";
    if (usersSort === column.desc) return "descending";
    return "none";
  }

  function nextSortValue(column: SortColumn): string {
    const state = sortState(column);
    const defaultValue = column[column.defaultDirection] || column.asc;
    if (state === "none") return defaultValue;
    if (usersSort === defaultValue) {
      return column.defaultDirection === "asc" ? column.desc : column.asc;
    }
    return "";
  }

  function toggleUsersSort(column: SortColumn): void {
    usersStore.updateState({ usersSort: nextSortValue(column), usersPage: 0 });
    void usersStore.loadUsers();
  }

  function toggleUsersSortForColumn(column: UserTableColumn): void {
    if (column.sort) toggleUsersSort(column.sort);
  }

  function sortTitle(column: SortColumn): string {
    const state = sortState(column);
    if (state === "ascending") return at("sort_ascending", {}, "Sorted ascending");
    if (state === "descending") return at("sort_descending", {}, "Sorted descending");
    return at("sort_off", {}, "Not sorted");
  }

  function rowPaymentsTotal(user: AdminUser): string {
    return fmtMoney(user?.payments_total_amount ?? 0, user?.payments_currency || "RUB");
  }

  function rowBalance(user: AdminUser, source: "user" | "partner"): string {
    const amountMinor = Number(
      source === "user" ? user.user_balance_amount_minor : user.partner_balance_amount_minor
    );
    const divisor = 10 ** Math.max(0, balanceCurrencyScale);
    return fmtMoney((Number.isFinite(amountMinor) ? amountMinor : 0) / divisor, balanceCurrency);
  }

  function handleUsersSearchInput(event: Event): void {
    const input = event.currentTarget as HTMLInputElement | null;
    usersStore.updateState({ usersQuery: input?.value || "" });
  }

  function handleUsersSearchKeydown(event: KeyboardEvent): void {
    if (event.key !== "Enter") return;
    usersStore.updateState({ usersPage: 0 });
    void usersStore.loadUsers();
  }

  const activeUserFilterChips = $derived(
    (
      [
        usersFilter !== "all" && {
          key: "usersFilter",
          label: at("filter", {}, "Filter"),
          value: optionLabel(USERS_FILTER_OPTIONS, usersFilter),
        },
        usersPanelStatus !== "all" && {
          key: "usersPanelStatus",
          label: at("panel_status", {}, "Panel status"),
          value: optionLabel(USERS_PANEL_STATUS_OPTIONS, usersPanelStatus),
        },
        usersPremiumTraffic !== "all" && {
          key: "usersPremiumTraffic",
          label: at("premium_traffic_filter_label", {}, "Premium traffic"),
          value: optionLabel(USERS_PREMIUM_TRAFFIC_OPTIONS, usersPremiumTraffic),
        },
        usersTariffFilter !== "all" && {
          key: "usersTariffFilter",
          label: at("users_col_tariff", {}, "Tariff / trial"),
          value: optionLabel(USERS_TARIFF_OPTIONS, usersTariffFilter),
        },
        ...USERS_ADVANCED_FILTER_KEYS.map((key) => {
          const value = usersAdvancedFilters[key];
          if (!value) return false;
          const display =
            key === "payments"
              ? at(value === "paid" ? "users_advanced_paid" : "users_advanced_unpaid")
              : key === "squad"
                ? (tariffsStore.panelSquads.find(({ uuid }) => uuid === value)?.name ?? value)
                : value;
          return { key, label: at(`users_advanced_${key}`), value: display };
        }),
        ...usersExtensionFilterOptions.map((filter) => {
          const option = filter.options.find(
            ({ value }) => value === usersExtensionFilters[filter.id]
          );
          return option ? { key: filter.id, label: filter.label, value: option.label } : false;
        }),
      ] satisfies (FilterChip | false)[]
    ).filter(isFilterChip)
  );
  const activeUsersFilterCount = $derived(activeUserFilterChips.length);

  onMount(() => {
    usersStore.loadUsers();
    const syncGraphRoute = () => {
      graphRoute = userRelationshipsRoute();
    };
    window.addEventListener("popstate", syncGraphRoute);
    return () => window.removeEventListener("popstate", syncGraphRoute);
  });
</script>

{#if graphRoute.open}
  <UserRelationshipsGraph
    {at}
    focus={graphRoute.focus}
    filter={graphRoute.filter}
    onBack={closeGraph}
    {onOpenUserCard}
    {resolvedAvatarUrl}
    {userDisplayName}
    {userInitials}
  />
{:else}
  <UsersView
    {at}
    {currentLang}
    {usersStore}
    {onOpenUserCard}
    onOpenGraph={() => openUserRelationshipsGraph(undefined, routePrefix)}
    {usersTable}
    bind:usersFilterSheetOpen
    {usersFilter}
    {usersPanelStatus}
    {usersPremiumTraffic}
    {usersTariffFilter}
    {usersExtensionColumns}
    {usersExtensionFilterOptions}
    {usersExtensionFilters}
    {updateUsersExtensionFilter}
    {usersQuery}
    usersAppliedQuery={usersState.usersAppliedQuery}
    {usersTotal}
    {usersPage}
    {usersPageCount}
    {usersLoading}
    {usersPageSize}
    {usersAdvancedFilters}
    squadItems={tariffsStore.panelSquads.map(({ uuid, name }) => ({ value: uuid, label: name }))}
    squadLoading={tariffsStore.panelSquadsLoading}
    loadSquads={tariffsStore.loadPanelSquads}
    updateAdvancedFilters={(usersAdvancedFilters) =>
      updateUsersFilterState({ usersAdvancedFilters })}
    {USERS_FILTER_OPTIONS}
    {USERS_PANEL_STATUS_OPTIONS}
    {USERS_PREMIUM_TRAFFIC_OPTIONS}
    {USERS_TARIFF_OPTIONS}
    {activeUsersFilterCount}
    {activeUserFilterChips}
    {userBalanceEnabled}
    {partnerBalanceEnabled}
    {updateUsersFilter}
    {updateUsersPanelStatus}
    {updateUsersPremiumTraffic}
    {updateUsersTariffFilter}
    {updateToolbarUsersFilter}
    {updateToolbarPanelStatus}
    {updateToolbarPremiumTraffic}
    {resetUsersFilters}
    {clearUsersFilter}
    {handleUsersSearchInput}
    {handleUsersSearchKeydown}
    {userTableColumns}
    {sortState}
    {sortTitle}
    {toggleUsersSortForColumn}
    {resolvedAvatarUrl}
    {panelStatusBadge}
    {userInitials}
    {userDisplayName}
    {userSecondaryName}
    {premiumTrafficBadgeVariant}
    {premiumTrafficBadgeText}
    {rowPaymentsTotal}
    {rowBalance}
    {fmtDateShort}
  />
{/if}
