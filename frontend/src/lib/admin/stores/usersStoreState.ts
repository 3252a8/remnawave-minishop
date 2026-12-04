import type { components, operations } from "../../api/openapi.generated";
import type { ApiClient, ApiResponse } from "../../webapp/publicApi";
import type { TariffOption } from "../subscriptionPlans";
import type { UsersAdvancedFilters, UsersExtensionSelections } from "../usersRouteFilters";

export const USERS_PAGE_SIZE = 25;
export const USERS_PAGE_SIZES = [25, 50, 100] as const;
export const USER_LOGS_PAGE_SIZE = 20;
export const BLACKLIST_STATUS_EXTENSION = "minishop-blacklist:status";

export type AdminErrorResponse = { ok?: false; error?: string; message?: string; detail?: string };
export type AdminApi = <Path extends Parameters<ApiClient["api"]>[0]>(
  path: Path,
  options?: Parameters<ApiClient["api"]>[1]
) => Promise<ApiResponse<Path> | AdminErrorResponse>;
export type AdminUserExtensionColumn = { id: string; label: string };
export type AdminUserExtensionFilter = {
  id: string;
  label: string;
  options: { value: string; label: string }[];
};
export type AdminUsersListResponse = NonNullable<
  operations["get_admin_users_list_route"]["responses"][200]["content"]["application/json"]
> & {
  extension_columns?: AdminUserExtensionColumn[];
  extension_filters?: AdminUserExtensionFilter[];
};
export type AdminUserDetailResponse = NonNullable<
  operations["get_admin_user_detail_route"]["responses"][200]["content"]["application/json"]
>;
export type AdminUserReferralsResponse = NonNullable<
  operations["get_admin_user_referrals_route"]["responses"][200]["content"]["application/json"]
>;
export type AdminLogsResponse = NonNullable<
  operations["get_admin_logs_route"]["responses"][200]["content"]["application/json"]
>;
export type BulkSelectionUser = NonNullable<AdminUsersListResponse["matching_users"]>[number];
type AdminListUser = NonNullable<AdminUsersListResponse["users"]>[number];
export type AdminSubscription = components["schemas"]["AdminSubscriptionOut"];
export type AdminPanelSquadOverrides = components["schemas"]["AdminPanelSquadOverridesOut"];
export type AdminUserDetail = AdminUserDetailResponse & {
  active_subscription: AdminSubscription | null;
  subscriptions: AdminSubscription[];
  user: AdminUser;
  panel_squad_overrides?: AdminPanelSquadOverrides | null;
};
export type UserLogRow = NonNullable<AdminLogsResponse["logs"]>[number];
export type DraftNumber = number | string;
export type AdminStoreState = {
  users: AdminUser[];
  usersTotal: number;
  usersPage: number;
  usersPageSize: number;
  usersQuery: string;
  usersAppliedQuery: string;
  usersFilter: string;
  usersPanelStatus: string;
  usersPremiumTraffic: string;
  usersTariffFilter: string;
  usersTariffOptions: TariffOption[];
  usersExtensionColumns: AdminUserExtensionColumn[];
  usersExtensionFilterOptions: AdminUserExtensionFilter[];
  usersExtensionFilters: UsersExtensionSelections;
  usersAdvancedFilters: UsersAdvancedFilters;
  usersSort: string;
  usersLoading: boolean;
  userBalanceEnabled: boolean;
  partnerBalanceEnabled: boolean;
  balanceCurrency: string;
  balanceCurrencyScale: number;
  openedUser: AdminUser | null;
  openedUserDetail: AdminUserDetail | null;
  userDetailLoading: boolean;
  userExtendMode: "days" | "date";
  userExtendDays: DraftNumber;
  userExtendEndDate: string;
  userExtendHwidDevices: boolean;
  userExtendTariffKey: string;
  userTariffActionKey: string;
  userTariffActionBaselineKey: string;
  userApplyTariffHwidLimit: boolean;
  userTariffHwidConfirmOpen: boolean;
  trafficStrategyDraft: string;
  trafficStrategyBaseline: string;
  userActionBusy: boolean;
  userDeleteOpen: boolean;
  userSubscriptionReissueOpen: boolean;
  userBanConfirmOpen: boolean;
  userReferralsOpen: boolean;
  userReferralsLoading: boolean;
  userReferrals: AdminUser[];
  userReferralsTotal: number;
  userReferralsPage: number;
  userReferralsPageSize: number;
  userReferralsSort: string;
  userReferralsInviter: AdminUser | null;
  userDetailTab: string;
  premiumUnlimitedDraft: boolean;
  premiumUnlimitedBaseline: boolean;
  premiumBonusGbDraft: DraftNumber;
  premiumBonusGbBaseline: DraftNumber;
  regularUnlimitedDraft: boolean;
  regularUnlimitedBaseline: boolean;
  regularBonusGbDraft: DraftNumber;
  regularBonusGbBaseline: DraftNumber;
  hwidUnlimitedDraft: boolean;
  hwidUnlimitedBaseline: boolean;
  hwidDeviceLimitDraft: DraftNumber;
  hwidDeviceLimitBaseline: DraftNumber;
  grantTrafficGbDraft: DraftNumber;
  grantTrafficKindDraft: "regular" | "premium";
  userSquadOverrideDraft: string;
  userExternalSquadModeDraft: "inherit" | "set" | "cleared";
  userExternalSquadUuidDraft: string;
  userLogs: UserLogRow[];
  userLogsTotal: number;
  userLogsPage: number;
  userLogsLoading: boolean;
  userLogsLoaded: boolean;
  userLogsUserId: number | string | null;
  userLogsPageSize: number;
  userLogsSort: string;
};
export type AdminUser = Partial<
  components["schemas"]["AdminUserOut"] &
    components["schemas"]["AdminUserWithAvatarOut"] &
    components["schemas"]["AdminUserRelationshipNodeOut"] &
    AdminListUser
> & { user_id: number | string; extension_values?: Record<string, string | null> };
export type ToastFn = (message: string) => void;
export type TranslateFn = (
  key: string,
  params?: Record<string, unknown>,
  fallback?: string
) => string;
export type PathContext = "users" | "payments" | null;
export type OpenUserOptions = { pathContext?: PathContext; skipPush?: boolean };
export type SnapshotOptions = {
  resetExtendTariff?: boolean;
  resetTariffAction?: boolean;
  resetTrafficStrategy?: boolean;
  resetPremium?: boolean;
  resetRegular?: boolean;
  resetHwid?: boolean;
  resetGrant?: boolean;
  resetSquadOverrides?: boolean;
};

export type UsersStoreOptions = {
  api: AdminApi;
  onToast: ToastFn;
  at: TranslateFn;
  routePrefix?: string;
  queryClient?: import("./adminQueryCache").AdminQueryClient | null;
};

export function createInitialUsersState(): AdminStoreState {
  return {
    users: [],
    usersTotal: 0,
    usersPage: 0,
    usersPageSize: USERS_PAGE_SIZE,
    usersQuery: "",
    usersAppliedQuery: "",
    usersFilter: "all",
    usersPanelStatus: "all",
    usersPremiumTraffic: "all",
    usersTariffFilter: "all",
    usersTariffOptions: [],
    usersExtensionColumns: [],
    usersExtensionFilterOptions: [],
    usersExtensionFilters: {},
    usersAdvancedFilters: {},
    usersSort: "",
    usersLoading: false,
    userBalanceEnabled: false,
    partnerBalanceEnabled: false,
    balanceCurrency: "RUB",
    balanceCurrencyScale: 0,

    openedUser: null,
    openedUserDetail: null,
    userDetailLoading: false,
    userExtendMode: "days",
    userExtendDays: 30,
    userExtendEndDate: "",
    userExtendHwidDevices: true,
    userExtendTariffKey: "",
    userTariffActionKey: "",
    userTariffActionBaselineKey: "",
    userApplyTariffHwidLimit: false,
    userTariffHwidConfirmOpen: false,
    trafficStrategyDraft: "",
    trafficStrategyBaseline: "",
    userActionBusy: false,
    userDeleteOpen: false,
    userSubscriptionReissueOpen: false,
    userBanConfirmOpen: false,
    userReferralsOpen: false,
    userReferralsLoading: false,
    userReferrals: [],
    userReferralsTotal: 0,
    userReferralsPage: 0,
    userReferralsPageSize: USERS_PAGE_SIZE,
    userReferralsSort: "registration_desc",
    userReferralsInviter: null,
    userDetailTab: "profile",
    premiumUnlimitedDraft: false,
    premiumUnlimitedBaseline: false,
    premiumBonusGbDraft: "",
    premiumBonusGbBaseline: "",
    regularUnlimitedDraft: false,
    regularUnlimitedBaseline: false,
    regularBonusGbDraft: "",
    regularBonusGbBaseline: "",
    hwidUnlimitedDraft: false,
    hwidUnlimitedBaseline: false,
    hwidDeviceLimitDraft: "",
    hwidDeviceLimitBaseline: "",
    grantTrafficGbDraft: "",
    grantTrafficKindDraft: "regular",
    userSquadOverrideDraft: "",
    userExternalSquadModeDraft: "inherit",
    userExternalSquadUuidDraft: "",

    userLogs: [],
    userLogsTotal: 0,
    userLogsPage: 0,
    userLogsLoading: false,
    userLogsLoaded: false,
    userLogsUserId: null,
    userLogsPageSize: USER_LOGS_PAGE_SIZE,
    userLogsSort: "date_desc",
  };
}

export function closedUserModalState(): Partial<AdminStoreState> {
  return {
    openedUser: null,
    openedUserDetail: null,
    userDetailLoading: false,
    userExtendMode: "days",
    userExtendDays: 30,
    userExtendEndDate: "",
    userExtendHwidDevices: true,
    userExtendTariffKey: "",
    userTariffActionKey: "",
    userTariffActionBaselineKey: "",
    userApplyTariffHwidLimit: false,
    userTariffHwidConfirmOpen: false,
    trafficStrategyDraft: "",
    trafficStrategyBaseline: "",
    userDeleteOpen: false,
    userSubscriptionReissueOpen: false,
    userBanConfirmOpen: false,
    userReferralsOpen: false,
    userReferralsLoading: false,
    userReferrals: [],
    userReferralsTotal: 0,
    userReferralsPage: 0,
    userReferralsSort: "registration_desc",
    userReferralsInviter: null,
    userDetailTab: "profile",
    premiumUnlimitedDraft: false,
    premiumUnlimitedBaseline: false,
    premiumBonusGbDraft: "",
    premiumBonusGbBaseline: "",
    regularUnlimitedDraft: false,
    regularUnlimitedBaseline: false,
    regularBonusGbDraft: "",
    regularBonusGbBaseline: "",
    hwidUnlimitedDraft: false,
    hwidUnlimitedBaseline: false,
    hwidDeviceLimitDraft: "",
    hwidDeviceLimitBaseline: "",
    grantTrafficGbDraft: "",
    grantTrafficKindDraft: "regular",
    userSquadOverrideDraft: "",
    userExternalSquadModeDraft: "inherit",
    userExternalSquadUuidDraft: "",
    userLogs: [],
    userLogsTotal: 0,
    userLogsPage: 0,
    userLogsLoading: false,
    userLogsLoaded: false,
    userLogsUserId: null,
    userLogsSort: "date_desc",
  };
}
