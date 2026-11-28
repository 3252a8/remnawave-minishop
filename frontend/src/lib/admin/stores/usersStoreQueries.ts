import { USERS_ADVANCED_FILTER_KEYS } from "$lib/admin/usersRouteFilters";
import { adminErrorMessage } from "../errors.js";
import { writeUsersExtensionFilters } from "../usersRouteFilters";
import {
  buildAdminUserLogsPath,
  buildAdminUserPath,
  buildAdminUserReferralsPath,
  buildAdminUsersPath,
} from "../../webapp/publicApi";
import {
  USER_LOGS_PAGE_SIZE,
  type AdminApi,
  type AdminErrorResponse,
  type AdminLogsResponse,
  type AdminStoreState,
  type AdminUserDetailResponse,
  type AdminUserReferralsResponse,
  type AdminUsersListResponse,
  type TranslateFn,
} from "./usersStoreState";
import {
  fetchAdminQuery,
  invalidateAdminQuery,
  type AdminQueryClient,
  type AdminQueryKey,
} from "./adminQueryCache";

const USERS_QUERY_KEY = ["admin", "users"] as const;
const USER_DETAIL_QUERY_KEY = ["admin", "users", "detail"] as const;
const USER_LOGS_QUERY_KEY = ["admin", "users", "logs"] as const;
const USER_REFERRALS_QUERY_KEY = ["admin", "users", "referrals"] as const;

export class AdminUsersError extends Error {
  payload: AdminErrorResponse;

  constructor(message: string, payload: AdminErrorResponse) {
    super(message);
    this.payload = payload;
  }
}

export function createUsersStoreQueries({
  api,
  at,
  queryClient,
}: {
  api: AdminApi;
  at: TranslateFn;
  queryClient?: AdminQueryClient | null;
}) {
  function usersListParams(s: AdminStoreState): URLSearchParams {
    const params = new URLSearchParams({
      page: String(s.usersPage),
      page_size: String(s.usersPageSize),
    });
    if (s.usersQuery.trim()) params.set("q", s.usersQuery.trim());
    if (s.usersFilter && s.usersFilter !== "all") params.set("filter", s.usersFilter);
    if (s.usersPanelStatus && s.usersPanelStatus !== "all")
      params.set("panel_status", s.usersPanelStatus);
    if (s.usersPremiumTraffic && s.usersPremiumTraffic !== "all") {
      params.set("premium_traffic", s.usersPremiumTraffic);
    }
    if (s.usersSort) params.set("sort", s.usersSort);
    if (s.usersTariffFilter && s.usersTariffFilter !== "all")
      params.set("tariff_filter", s.usersTariffFilter);
    writeUsersExtensionFilters(params, s.usersExtensionFilters);
    for (const key of USERS_ADVANCED_FILTER_KEYS) {
      const value = s.usersAdvancedFilters[key];
      if (value) params.set(key, value);
    }
    return params;
  }

  function usersListQueryKey(s: AdminStoreState): AdminQueryKey {
    return [
      USERS_QUERY_KEY[0],
      USERS_QUERY_KEY[1],
      {
        filter: s.usersFilter,
        page: s.usersPage,
        pageSize: s.usersPageSize,
        advancedFilters: s.usersAdvancedFilters,
        panelStatus: s.usersPanelStatus,
        premiumTraffic: s.usersPremiumTraffic,
        tariffFilter: s.usersTariffFilter,
        extensionFilters: s.usersExtensionFilters,
        query: s.usersQuery.trim(),
        sort: s.usersSort,
      },
    ];
  }

  async function requestUsers(
    s: AdminStoreState,
    matching = false
  ): Promise<AdminUsersListResponse> {
    const params = usersListParams(s);
    if (matching) params.set("matching", "1");
    const data = (await api(buildAdminUsersPath(params))) as
      AdminUsersListResponse | AdminErrorResponse;
    if (!data?.ok) {
      throw new AdminUsersError(adminErrorMessage(data, at, "load_failed"), data);
    }
    return data;
  }

  async function queryUsers(s: AdminStoreState, refresh: boolean): Promise<AdminUsersListResponse> {
    return fetchAdminQuery({
      queryClient,
      queryKey: usersListQueryKey(s),
      queryFn: () => requestUsers(s),
      refresh,
    });
  }

  function userDetailQueryKey(userId: number | string): AdminQueryKey {
    return [USER_DETAIL_QUERY_KEY[0], USER_DETAIL_QUERY_KEY[1], USER_DETAIL_QUERY_KEY[2], userId];
  }

  async function requestUserDetail(userId: number | string): Promise<AdminUserDetailResponse> {
    const res = (await api(buildAdminUserPath(userId))) as
      AdminUserDetailResponse | AdminErrorResponse;
    if (!res?.ok) {
      throw new AdminUsersError(adminErrorMessage(res, at, "load_failed"), res);
    }
    return res;
  }

  function queryUserDetail(
    userId: number | string,
    refresh = false
  ): Promise<AdminUserDetailResponse> {
    return fetchAdminQuery({
      queryClient,
      queryKey: userDetailQueryKey(userId),
      queryFn: () => requestUserDetail(userId),
      refresh,
    });
  }

  function userLogsQueryKey(userId: number | string, page: number, sort: string): AdminQueryKey {
    return [
      USER_LOGS_QUERY_KEY[0],
      USER_LOGS_QUERY_KEY[1],
      USER_LOGS_QUERY_KEY[2],
      userId,
      page,
      sort,
    ];
  }

  async function requestUserLogs(
    userId: number | string,
    page: number,
    sort: string
  ): Promise<AdminLogsResponse> {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(USER_LOGS_PAGE_SIZE),
      user_id: String(userId),
      sort,
    });
    const data = (await api(buildAdminUserLogsPath(params))) as
      AdminLogsResponse | AdminErrorResponse;
    if (!data?.ok) {
      throw new AdminUsersError(adminErrorMessage(data, at, "load_failed"), data);
    }
    return data;
  }

  function queryUserLogs(
    userId: number | string,
    page: number,
    sort: string
  ): Promise<AdminLogsResponse> {
    return fetchAdminQuery({
      queryClient,
      queryKey: userLogsQueryKey(userId, page, sort),
      queryFn: () => requestUserLogs(userId, page, sort),
    });
  }

  function userReferralsQueryKey(
    userId: number | string,
    page: number,
    pageSize: number,
    sort: string
  ): AdminQueryKey {
    return [
      USER_REFERRALS_QUERY_KEY[0],
      USER_REFERRALS_QUERY_KEY[1],
      USER_REFERRALS_QUERY_KEY[2],
      userId,
      page,
      pageSize,
      sort,
    ];
  }

  async function requestUserReferrals(
    userId: number | string,
    page: number,
    pageSize: number,
    sort: string
  ): Promise<AdminUserReferralsResponse> {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
      sort,
    });
    const data = (await api(buildAdminUserReferralsPath(userId, params))) as
      AdminUserReferralsResponse | AdminErrorResponse;
    if (!data?.ok) {
      throw new AdminUsersError(adminErrorMessage(data, at, "load_failed"), data);
    }
    return data;
  }

  function queryUserReferrals(
    userId: number | string,
    page: number,
    pageSize: number,
    sort: string
  ): Promise<AdminUserReferralsResponse> {
    return fetchAdminQuery({
      queryClient,
      queryKey: userReferralsQueryKey(userId, page, pageSize, sort),
      queryFn: () => requestUserReferrals(userId, page, pageSize, sort),
    });
  }

  function invalidateUsersQueries(userId?: number | string): void {
    invalidateAdminQuery(queryClient, USERS_QUERY_KEY);
    if (userId === undefined || userId === null) return;
    const normalizedUserId = Number(userId);
    if (Number.isFinite(normalizedUserId)) {
      invalidateAdminQuery(queryClient, userDetailQueryKey(normalizedUserId));
    } else {
      invalidateAdminQuery(queryClient, userDetailQueryKey(userId));
    }
    invalidateAdminQuery(queryClient, [
      USER_LOGS_QUERY_KEY[0],
      USER_LOGS_QUERY_KEY[1],
      USER_LOGS_QUERY_KEY[2],
      userId,
    ]);
    invalidateAdminQuery(queryClient, [
      USER_REFERRALS_QUERY_KEY[0],
      USER_REFERRALS_QUERY_KEY[1],
      USER_REFERRALS_QUERY_KEY[2],
      userId,
    ]);
  }

  function loadUserErrorMessage(error: unknown): string {
    if (error instanceof AdminUsersError) {
      return adminErrorMessage(error.payload, at, "load_failed");
    }
    if (error instanceof Error) return error.message;
    return String(error || "load_failed");
  }

  return {
    invalidateUsersQueries,
    loadUserErrorMessage,
    queryUserDetail,
    queryUserLogs,
    queryUserReferrals,
    queryUsers,
    async loadMatchingUsers(s: AdminStoreState, onToast: (message: string) => void) {
      try {
        const result = await requestUsers({ ...s, usersQuery: s.usersAppliedQuery }, true);
        if (result.matching_users) return result.matching_users;
        onToast(at("load_failed"));
      } catch (error) {
        onToast(loadUserErrorMessage(error));
      }
      return null;
    },
  };
}
