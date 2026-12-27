import { adminErrorMessage } from "../errors.js";
import { createAdminPerfSpan } from "../adminPerfMarks";
import { userDisplayName } from "../users.js";
import { snapshotForPayload } from "./snapshotForPayload.svelte";
import {
  KEEP_TRIAL_KEY,
  copyText,
  draftStateFromSubscription as _draftStateFromSubscription,
  isCurrentUserRequest,
  isTrialSubscription,
  openingUserModalState,
  pushUserPath,
  resolvePathContext,
  userFromRoute,
} from "./usersStoreHelpers";
import { defineRawStateProperty } from "./rawStateProperty";
import { AdminUsersError, createUsersStoreQueries } from "./usersStoreQueries";
import { createUsersStoreSquadOverrideActions } from "./usersStoreSquadOverrides";
import { createUsersStoreHwidResetAction } from "./usersStoreHwidReset";
import { createUsersStoreOfflinePaymentAction } from "./usersStoreOfflinePayment";
import { createUsersStoreSubscriptionActions } from "./usersStoreSubscriptionActions";
import { createUsersStoreNotificationPreferenceActions } from "./usersStoreNotificationPreferences";
import { createUsersStoreBalanceActions } from "./usersStoreBalanceActions";
import { createUsersStoreBulkActions } from "./usersStoreBulkActions";
import { buildAdminUserActionPath, buildAdminUserPath } from "../../webapp/publicApi";
import {
  USERS_PAGE_SIZE,
  closedUserModalState,
  createInitialUsersState,
  type AdminStoreState,
  type AdminUser,
  type AdminUserDetail,
  type OpenUserOptions,
  type PathContext,
  type SnapshotOptions,
  type UserLogRow,
  type UsersStoreOptions,
} from "./usersStoreState";

export type { AdminUser } from "./usersStoreState";

type RawUsersState = Pick<AdminStoreState, "users" | "userReferrals" | "userLogs">;
type ProxiedUsersState = Omit<AdminStoreState, keyof RawUsersState>;

export function createUsersStore({
  api,
  onToast,
  at,
  routePrefix = "",
  queryClient = null,
}: UsersStoreOptions) {
  const {
    users: initialUsers,
    userReferrals: initialUserReferrals,
    userLogs: initialUserLogs,
    ...initialProxiedState
  } = createInitialUsersState();
  let users = $state.raw<AdminUser[]>(initialUsers);
  let userReferrals = $state.raw<AdminUser[]>(initialUserReferrals);
  let userLogs = $state.raw<UserLogRow[]>(initialUserLogs);
  const state = $state<ProxiedUsersState>({ ...initialProxiedState });
  const stateKeys = Object.keys(initialProxiedState) as Array<keyof ProxiedUsersState>;
  const store = Object.create(state) as AdminStoreState;
  defineRawStateProperty(store, "users", {
    get: () => users,
    set: (value) => {
      users = value;
    },
  });
  defineRawStateProperty(store, "userReferrals", {
    get: () => userReferrals,
    set: (value) => {
      userReferrals = value;
    },
  });
  defineRawStateProperty(store, "userLogs", {
    get: () => userLogs,
    set: (value) => {
      userLogs = value;
    },
  });

  let _activeRef = "stats"; // fallback if active isn't tracked
  let _pathContext: PathContext = null;
  let _openUserRequestId = 0;
  let _loadUsersRequestId = 0;
  let _userLogsRequestId = 0;
  let _userReferralsRequestId = 0;
  const {
    invalidateUsersQueries,
    loadUserErrorMessage,
    queryUserDetail,
    queryUserLogs,
    queryUserReferrals,
    queryUsers,
    loadMatchingUsers,
  } = createUsersStoreQueries({ api, at, queryClient });

  function applyState(updater: (snapshot: AdminStoreState) => AdminStoreState): void {
    const current = readCurrentState();
    const next = updater(current);
    if (next === current) return;
    assignState(next);
  }

  function assignState(next: Partial<AdminStoreState>): void {
    const {
      users: nextUsers,
      userReferrals: nextUserReferrals,
      userLogs: nextUserLogs,
      ...nextState
    } = next;
    if (nextUsers !== undefined && nextUsers !== users) users = nextUsers;
    if (nextUserReferrals !== undefined && nextUserReferrals !== userReferrals) {
      userReferrals = nextUserReferrals;
    }
    if (nextUserLogs !== undefined && nextUserLogs !== userLogs) userLogs = nextUserLogs;
    Object.assign(state, nextState);
  }

  function readCurrentState(): AdminStoreState {
    return {
      ...(Object.fromEntries(stateKeys.map((key) => [key, state[key]])) as ProxiedUsersState),
      users,
      userReferrals,
      userLogs,
    } satisfies AdminStoreState;
  }

  function readStateSnapshot(): AdminStoreState {
    return snapshotForPayload(readCurrentState());
  }

  function reportUserActionError(error: unknown): void {
    onToast(
      adminErrorMessage(
        error,
        at,
        at("error_service_unavailable", {}, "The service is unavailable. Try again later.")
      )
    );
  }

  function _isCurrentUserRequest(s: AdminStoreState, requestId: number, userId: number | string) {
    return isCurrentUserRequest(s, requestId, userId, _openUserRequestId);
  }

  function _applyUserDetailSnapshot(
    s: AdminStoreState,
    res: AdminUserDetail,
    options: SnapshotOptions = {}
  ) {
    const {
      resetExtendTariff = true,
      resetTariffAction = true,
      resetTrafficStrategy = true,
      resetPremium = true,
      resetRegular = true,
      resetHwid = true,
      resetGrant = true,
      resetSquadOverrides = true,
    } = options;
    const sub = res.active_subscription || null;
    const draft = _draftStateFromSubscription(sub);
    const next: AdminStoreState = {
      ...s,
      openedUserDetail: res,
      openedUser: res.user ? { ...res.user, ...s.openedUser, ...res.user } : s.openedUser,
      userLogsUserId: res.user?.user_id ?? s.userLogsUserId,
    };

    if (resetExtendTariff) {
      next.userExtendMode = "days";
      next.userExtendDays = 30;
      next.userExtendEndDate = "";
      next.userExtendTariffKey = isTrialSubscription(sub)
        ? KEEP_TRIAL_KEY
        : draft.tariffKey ||
          (s.userExtendTariffKey === KEEP_TRIAL_KEY ? "" : s.userExtendTariffKey);
    }
    if (resetTariffAction) {
      next.userTariffActionKey = draft.tariffKey;
      next.userTariffActionBaselineKey = draft.tariffKey;
    }
    if (resetTrafficStrategy) {
      next.trafficStrategyDraft = draft.trafficStrategy;
      next.trafficStrategyBaseline = draft.trafficStrategy;
    }
    if (resetPremium) {
      next.premiumUnlimitedDraft = draft.premiumUnlimited;
      next.premiumBonusGbDraft = draft.premiumBonusGb;
      next.premiumUnlimitedBaseline = draft.premiumUnlimited;
      next.premiumBonusGbBaseline = draft.premiumBonusGb;
    }
    if (resetRegular) {
      next.regularUnlimitedDraft = draft.regularUnlimited;
      next.regularBonusGbDraft = draft.regularBonusGb;
      next.regularUnlimitedBaseline = draft.regularUnlimited;
      next.regularBonusGbBaseline = draft.regularBonusGb;
    }
    if (resetHwid) {
      next.hwidUnlimitedDraft = draft.hwidUnlimited;
      next.hwidDeviceLimitDraft = draft.hwidDeviceLimit;
      next.hwidUnlimitedBaseline = draft.hwidUnlimited;
      next.hwidDeviceLimitBaseline = draft.hwidDeviceLimit;
    }
    if (resetGrant) {
      next.grantTrafficGbDraft = "";
      next.grantTrafficKindDraft = "regular";
    }
    if (resetSquadOverrides) {
      const panelOverrides = res.panel_squad_overrides || null;
      const external = panelOverrides?.external || null;
      const mode = String(external?.mode || "inherit");
      next.userSquadOverrideDraft = "";
      next.userExternalSquadModeDraft = mode === "set" || mode === "cleared" ? mode : "inherit";
      next.userExternalSquadUuidDraft = String(
        external?.manual_uuid || (mode === "set" ? external?.effective_uuid || "" : "") || ""
      );
    }

    return next;
  }

  function setActive(active: string) {
    _activeRef = active;
  }

  function _setPathContext(context: PathContext | undefined) {
    _pathContext = resolvePathContext(_activeRef, context);
  }

  function _pushUserPath(userId: number | string | null, replace = false) {
    pushUserPath(_activeRef, _pathContext, userId, routePrefix, replace);
  }
  async function loadUsers({ refresh = false }: { refresh?: boolean } = {}) {
    const requestId = ++_loadUsersRequestId;
    const perf = createAdminPerfSpan("users");
    applyState((s) => ({ ...s, usersLoading: true, usersAppliedQuery: s.usersQuery }));
    const s = readStateSnapshot();

    try {
      const data = await queryUsers(s, refresh);
      perf.apiResponse();
      if (requestId === _loadUsersRequestId) {
        applyState((st) => ({
          ...st,
          users: data.users || [],
          usersTotal: data.total ?? (data.users || []).length,
          usersTariffOptions: data.tariff_options || [],
          usersExtensionColumns: data.extension_columns || [],
          usersExtensionFilterOptions: data.extension_filters || [],
          userBalanceEnabled: Boolean(data.user_balance_enabled),
          partnerBalanceEnabled: Boolean(data.partner_balance_enabled),
          balanceCurrency: String(data.balance_currency || "RUB"),
          balanceCurrencyScale: Number(data.balance_currency_scale || 0),
        }));
        perf.stateAssign();
        void perf.renderSettled();
      }
    } catch (error) {
      if (requestId !== _loadUsersRequestId) return;
      applyState((st) => ({ ...st, users: [], usersTotal: 0 }));
      const message = loadUserErrorMessage(error);
      if (message) onToast(message);
    } finally {
      if (requestId === _loadUsersRequestId) {
        applyState((st) => ({ ...st, usersLoading: false }));
      }
    }
  }

  async function openUser(userOrId: AdminUser | number | string, opts: OpenUserOptions = {}) {
    const userId: number | string =
      typeof userOrId === "object" && userOrId !== null ? userOrId.user_id : userOrId;
    if (!userId) return;
    const requestId = ++_openUserRequestId;
    _setPathContext(opts.pathContext);
    const openedUser = userFromRoute(userOrId);

    applyState((s) => ({
      ...s,
      ...openingUserModalState(openedUser, userId),
      userActionBusy: s.userActionBusy,
    }));

    if (!opts.skipPush) _pushUserPath(openedUser.minishop_id || userId);
    try {
      const res = await queryUserDetail(userId);
      applyState((s) => {
        if (!_isCurrentUserRequest(s, requestId, userId)) return s;
        return _applyUserDetailSnapshot(s, res);
      });
      if (res.user?.minishop_id && _isCurrentUserRequest(readCurrentState(), requestId, userId)) {
        _pushUserPath(res.user.minishop_id, true);
      }
    } catch (error) {
      if (error instanceof AdminUsersError) {
        let shouldClearPath = false;
        let shouldShowError = false;
        applyState((s) => {
          if (!_isCurrentUserRequest(s, requestId, userId)) return s;
          shouldShowError = true;
          shouldClearPath = true;
          _pathContext = null;
          return { ...s, ...closedUserModalState() };
        });
        if (shouldShowError) onToast(loadUserErrorMessage(error));
        if (shouldClearPath && !opts.skipPush) _pushUserPath(null);
      } else {
        onToast(loadUserErrorMessage(error));
      }
    } finally {
      applyState((s) => {
        if (!_isCurrentUserRequest(s, requestId, userId)) return s;
        return { ...s, userDetailLoading: false };
      });
    }
  }

  async function refreshOpenedUserDetail(options: SnapshotOptions = {}) {
    const snapshot = readStateSnapshot();
    const userId = Number(snapshot?.openedUser?.user_id || 0);
    if (!userId) return null;
    const requestId = _openUserRequestId;
    try {
      const res = await queryUserDetail(userId, true);
      applyState((s) => {
        if (!_isCurrentUserRequest(s, requestId, userId)) return s;
        return _applyUserDetailSnapshot(s, res, options);
      });
      return res;
    } catch (error) {
      if (error instanceof AdminUsersError) {
        onToast(loadUserErrorMessage(error));
        return error.payload;
      }
      onToast(loadUserErrorMessage(error));
      return null;
    }
  }

  function closeUser(opts: OpenUserOptions = {}) {
    let wasOpen = false;
    _openUserRequestId += 1;
    _userLogsRequestId += 1;
    _userReferralsRequestId += 1;
    applyState((s) => {
      wasOpen = Boolean(s.openedUser);
      return {
        ...s,
        ...closedUserModalState(),
      };
    });
    if (wasOpen && !opts.skipPush) _pushUserPath(null);
    _pathContext = null;
  }

  async function loadUserLogs(page: number) {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    const userId = s.openedUser.user_id;
    const requestId = ++_userLogsRequestId;
    const targetPage = Number.isFinite(page) ? Math.max(0, Math.floor(page)) : s.userLogsPage || 0;
    applyState((st) => ({
      ...st,
      userLogsLoading: true,
      userLogsPage: targetPage,
      userLogsUserId: userId,
    }));
    try {
      const data = await queryUserLogs(userId, targetPage, s.userLogsSort);
      applyState((st) => {
        if (requestId !== _userLogsRequestId || !st.openedUser || st.openedUser.user_id !== userId)
          return st;
        return {
          ...st,
          userLogs: data.logs || [],
          userLogsTotal: Number(data.total || 0),
          userLogsLoaded: true,
        };
      });
    } catch (error) {
      if (requestId !== _userLogsRequestId) return;
      onToast(loadUserErrorMessage(error));
    } finally {
      if (requestId === _userLogsRequestId) {
        applyState((st) => ({ ...st, userLogsLoading: false }));
      }
    }
  }

  function setUserLogsPage(page: number) {
    loadUserLogs(page);
  }

  function setUserLogsSort(sort: string) {
    applyState((state) => ({ ...state, userLogsSort: sort }));
    void loadUserLogs(0);
  }

  async function openUserReferrals(page = 0) {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    const userId = s.openedUser.user_id;
    const requestId = ++_userReferralsRequestId;
    const targetPage = Number.isFinite(page) ? Math.max(0, Math.floor(page)) : 0;
    applyState((st) => ({
      ...st,
      userReferralsOpen: true,
      userReferralsLoading: true,
      userReferralsPage: targetPage,
    }));
    try {
      const pageSize = s.userReferralsPageSize || USERS_PAGE_SIZE;
      const data = await queryUserReferrals(userId, targetPage, pageSize, s.userReferralsSort);
      applyState((st) => {
        if (
          requestId !== _userReferralsRequestId ||
          !st.openedUser ||
          st.openedUser.user_id !== userId
        )
          return st;
        return {
          ...st,
          userReferrals: data.invitees || [],
          userReferralsTotal: Number(data.total || 0),
          userReferralsPage: Number(data.page || 0),
          userReferralsPageSize: Number(data.page_size || st.userReferralsPageSize),
          userReferralsInviter: data.inviter || null,
        };
      });
    } catch (error) {
      if (requestId !== _userReferralsRequestId) return;
      onToast(loadUserErrorMessage(error));
    } finally {
      if (requestId === _userReferralsRequestId) {
        applyState((st) => ({ ...st, userReferralsLoading: false }));
      }
    }
  }

  function closeUserReferrals() {
    _userReferralsRequestId += 1;
    applyState((s) => ({
      ...s,
      userReferralsOpen: false,
    }));
  }

  function setUserReferralsPage(page: number) {
    openUserReferrals(page);
  }

  function setUserReferralsSort(sort: string) {
    applyState((state) => ({ ...state, userReferralsSort: sort }));
    void openUserReferrals(0);
  }

  function copyToClipboard(
    text: string | null | undefined,
    successMessage = at("link_copied", {}, "Link copied")
  ) {
    void copyText(text, successMessage, onToast);
  }

  function requestBanToggle() {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    if (s.openedUser.is_banned) {
      applyBanToggle(false);
    } else {
      applyState((st) => ({ ...st, userBanConfirmOpen: true }));
    }
  }

  async function applyBanToggle(banned: boolean) {
    const s = readStateSnapshot();
    const openedUser = s.openedUser;
    if (!openedUser) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const res = await api(buildAdminUserActionPath(openedUser.user_id, "ban"), {
        method: "POST",
        body: JSON.stringify({ banned }),
      });
      if (res?.ok) {
        invalidateUsersQueries(openedUser.user_id);
        applyState((st) => {
          const selected = st.openedUser?.user_id === openedUser.user_id;
          return {
            ...st,
            openedUser:
              selected && st.openedUser ? { ...st.openedUser, is_banned: banned } : st.openedUser,
            users: st.users.map((u: AdminUser) =>
              u.user_id === openedUser.user_id ? { ...u, is_banned: banned } : u
            ),
            userBanConfirmOpen: selected ? false : st.userBanConfirmOpen,
          };
        });
        onToast(
          banned ? at("user_banned", {}, "User banned") : at("user_unbanned", {}, "User unbanned")
        );
      } else onToast(adminErrorMessage(res, at));
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  async function sendTelegramProfileLink() {
    const s = readStateSnapshot();
    // A second click while the first request runs would send the admin a second Telegram message.
    if (!s.openedUser || s.userActionBusy) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const res = await api(
        buildAdminUserActionPath(s.openedUser.user_id, "telegram-profile-link"),
        {
          method: "POST",
        }
      );
      if (res?.ok) {
        invalidateUsersQueries(s.openedUser.user_id);
        onToast(at("user_tg_profile_link_sent", {}, "Link sent to Telegram"));
      } else {
        onToast(
          adminErrorMessage(res, at, at("user_tg_profile_link_failed", {}, "Failed to send link"))
        );
      }
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  async function extendUser() {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    const days = Number(s.userExtendDays);
    const byDate = s.userExtendMode === "date";
    if ((byDate && !s.userExtendEndDate) || (!byDate && (!Number.isInteger(days) || days === 0))) {
      return;
    }
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const body: Record<string, unknown> = {
        extend_hwid_devices: Boolean(s.userExtendHwidDevices),
      };
      if (byDate) body.end_date = s.userExtendEndDate;
      else body.days = days;
      if (s.userExtendTariffKey === KEEP_TRIAL_KEY) {
        body.keep_tariff = true;
      } else {
        if (s.userExtendTariffKey) body.tariff_key = s.userExtendTariffKey;
        if (s.userApplyTariffHwidLimit) body.apply_tariff_hwid_limit = true;
      }
      const res = await api(buildAdminUserActionPath(s.openedUser.user_id, "extend"), {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (res?.ok) {
        invalidateUsersQueries(s.openedUser.user_id);
        onToast(
          byDate
            ? at("subscription_end_date_changed", {}, "Subscription end date changed")
            : days > 0
              ? at("subscription_extended", { days }, "Subscription extended by {days} days")
              : at(
                  "subscription_shortened",
                  { days: Math.abs(days) },
                  "Subscription shortened by {days} days"
                )
        );
        await refreshOpenedUserDetail({
          resetTrafficStrategy: false,
          resetPremium: false,
          resetRegular: false,
          resetHwid: false,
          resetGrant: false,
        });
      } else onToast(adminErrorMessage(res, at));
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({
        ...st,
        userActionBusy: false,
        userApplyTariffHwidLimit: false,
      }));
    }
  }

  async function changeUserTariff() {
    const s = readStateSnapshot();
    if (!s.openedUser || !s.userTariffActionKey) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const res = await api(buildAdminUserActionPath(s.openedUser.user_id, "tariff"), {
        method: "POST",
        body: JSON.stringify({
          tariff_key: s.userTariffActionKey,
          apply_tariff_hwid_limit: Boolean(s.userApplyTariffHwidLimit),
        }),
      });
      if (
        res?.ok &&
        "subscription" in res &&
        res.subscription?.tariff_key === s.userTariffActionKey
      ) {
        invalidateUsersQueries(s.openedUser.user_id);
        const refreshed = await refreshOpenedUserDetail({
          resetPremium: false,
          resetRegular: false,
          resetHwid: false,
          resetGrant: false,
        });
        if (
          !refreshed?.ok ||
          readStateSnapshot().openedUserDetail?.active_subscription?.tariff_key !==
            s.userTariffActionKey
        ) {
          onToast(
            at(
              "user_tariff_verify_failed",
              {},
              "Could not verify the saved tariff. Refresh the user card and try again."
            )
          );
          return;
        }
        onToast(at("user_tariff_saved", {}, "Tariff saved"));
        if (_activeRef === "users") await loadUsers({ refresh: true });
      } else {
        onToast(
          res?.ok
            ? at(
                "user_tariff_verify_failed",
                {},
                "Could not verify the saved tariff. Refresh the user card and try again."
              )
            : adminErrorMessage(res, at)
        );
      }
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({
        ...st,
        userActionBusy: false,
        userApplyTariffHwidLimit: false,
        userTariffHwidConfirmOpen: false,
      }));
    }
  }

  async function resetTrialUser() {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const res = await api(buildAdminUserActionPath(s.openedUser.user_id, "reset-trial"), {
        method: "POST",
      });
      if (res?.ok) {
        invalidateUsersQueries(s.openedUser.user_id);
        onToast(at("trial_reset", {}, "Trial reset"));
        await refreshOpenedUserDetail({
          resetExtendTariff: false,
          resetTariffAction: false,
          resetTrafficStrategy: false,
          resetPremium: false,
          resetRegular: false,
          resetHwid: false,
          resetGrant: false,
        });
        if (_activeRef === "users") await loadUsers({ refresh: true });
      } else onToast(adminErrorMessage(res, at));
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  async function savePremiumTrafficOverride() {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const bonusGbRaw = s.premiumBonusGbDraft;
      const bonusGb =
        bonusGbRaw === "" || bonusGbRaw === null || bonusGbRaw === undefined
          ? 0
          : Number(bonusGbRaw);
      if (Number.isNaN(bonusGb) || bonusGb < 0) {
        onToast(at("premium_override_invalid_bonus", {}, "Invalid GB value"));
        return;
      }
      const res = await api(buildAdminUserActionPath(s.openedUser.user_id, "premium-override"), {
        method: "POST",
        body: JSON.stringify({
          unlimited: Boolean(s.premiumUnlimitedDraft),
          bonus_gb: bonusGb,
        }),
      });
      if (res?.ok) {
        invalidateUsersQueries(s.openedUser.user_id);
        onToast(at("premium_override_saved", {}, "✅ Premium override saved"));
        await refreshOpenedUserDetail({
          resetExtendTariff: false,
          resetTariffAction: false,
          resetTrafficStrategy: false,
          resetRegular: false,
          resetHwid: false,
          resetGrant: false,
        });
      } else {
        onToast(adminErrorMessage(res, at));
      }
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  async function saveRegularTrafficOverride() {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const regGbRaw = s.regularBonusGbDraft;
      const regularGb =
        regGbRaw === "" || regGbRaw === null || regGbRaw === undefined ? 0 : Number(regGbRaw);
      if (Number.isNaN(regularGb) || regularGb < 0) {
        onToast(at("regular_override_invalid_bonus", {}, "Invalid main traffic GB value"));
        return;
      }
      const res = await api(
        buildAdminUserActionPath(s.openedUser.user_id, "regular-traffic-override"),
        {
          method: "POST",
          body: JSON.stringify({
            unlimited: Boolean(s.regularUnlimitedDraft),
            regular_bonus_gb: regularGb,
          }),
        }
      );
      if (res?.ok) {
        invalidateUsersQueries(s.openedUser.user_id);
        onToast(at("regular_override_saved", {}, "Main traffic override saved"));
        await refreshOpenedUserDetail({
          resetExtendTariff: false,
          resetTariffAction: false,
          resetTrafficStrategy: false,
          resetPremium: false,
          resetHwid: false,
          resetGrant: false,
        });
      } else {
        onToast(adminErrorMessage(res, at));
      }
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  async function saveTrafficStrategy() {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    const trafficLimitStrategy = String(s.trafficStrategyDraft || "")
      .trim()
      .toUpperCase();
    if (!trafficLimitStrategy) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const res = await api(buildAdminUserActionPath(s.openedUser.user_id, "traffic-strategy"), {
        method: "POST",
        body: JSON.stringify({ traffic_limit_strategy: trafficLimitStrategy }),
      });
      if (res?.ok) {
        invalidateUsersQueries(s.openedUser.user_id);
        onToast(at("user_traffic_strategy_saved", {}, "Traffic reset strategy saved"));
        await refreshOpenedUserDetail({
          resetExtendTariff: false,
          resetTariffAction: false,
          resetPremium: false,
          resetRegular: false,
          resetHwid: false,
          resetGrant: false,
        });
      } else {
        onToast(adminErrorMessage(res, at));
      }
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  async function saveHwidDeviceLimit() {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const unlimited = Boolean(s.hwidUnlimitedDraft);
      const raw = s.hwidDeviceLimitDraft;
      const useDefault = !unlimited && (raw === "" || raw === null || raw === undefined);
      let limit = null;
      if (!unlimited && !useDefault) {
        limit = Number(raw);
        if (!Number.isInteger(limit) || limit < 0 || limit > 1_000_000) {
          onToast(
            at("hwid_limit_invalid", {}, "❌ Enter an integer device count from 0 to 1,000,000.")
          );
          return;
        }
      }
      const res = await api(buildAdminUserActionPath(s.openedUser.user_id, "hwid-device-limit"), {
        method: "POST",
        body: JSON.stringify({
          unlimited,
          use_default: useDefault,
          hwid_device_limit: unlimited ? 0 : limit,
        }),
      });
      if (res?.ok) {
        invalidateUsersQueries(s.openedUser.user_id);
        onToast(at("hwid_limit_saved", {}, "✅ HWID device limit saved"));
        await refreshOpenedUserDetail({
          resetExtendTariff: false,
          resetTariffAction: false,
          resetTrafficStrategy: false,
          resetPremium: false,
          resetRegular: false,
          resetGrant: false,
        });
      } else {
        onToast(adminErrorMessage(res, at));
      }
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  async function grantTraffic() {
    const s = readStateSnapshot();
    if (!s.openedUser) return;
    const gbRaw = s.grantTrafficGbDraft;
    const gb = Number(gbRaw);
    if (!gbRaw || Number.isNaN(gb) || gb <= 0) {
      onToast(
        at("traffic_grant_invalid_gb", {}, "❌ Enter a positive number of GB (up to 1,000,000).")
      );
      return;
    }
    const kind = s.grantTrafficKindDraft === "premium" ? "premium" : "regular";
    const userId = String(s.openedUser.minishop_id || "—");
    const user = userDisplayName(s.openedUser);
    const toastParams = { gb, user_id: userId, user };
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const res = await api(buildAdminUserActionPath(s.openedUser.user_id, "traffic-grant"), {
        method: "POST",
        body: JSON.stringify({ kind, gb }),
      });
      if (res?.ok) {
        invalidateUsersQueries(s.openedUser.user_id);
        onToast(
          kind === "premium"
            ? at(
                "traffic_grant_premium_done",
                toastParams,
                "✅ +{gb} GB of premium traffic granted to {user} (ID: {user_id})"
              )
            : at(
                "traffic_grant_regular_done",
                toastParams,
                "✅ +{gb} GB of regular traffic granted to {user} (ID: {user_id})"
              )
        );
        await refreshOpenedUserDetail({
          resetExtendTariff: false,
          resetTariffAction: false,
          resetTrafficStrategy: false,
          resetPremium: false,
          resetRegular: false,
          resetHwid: false,
        });
      } else {
        onToast(adminErrorMessage(res, at));
      }
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  async function deleteUser() {
    const s = readStateSnapshot();
    const openedUser = s.openedUser;
    if (!openedUser) return;
    applyState((st) => ({ ...st, userActionBusy: true }));
    try {
      const res = await api(buildAdminUserPath(openedUser.user_id), { method: "DELETE" });
      if (res?.ok) {
        invalidateUsersQueries(openedUser.user_id);
        onToast(at("user_deleted", {}, "User deleted"));
        applyState((st) => ({
          ...st,
          users: st.users.filter((u: AdminUser) => u.user_id !== openedUser.user_id),
        }));
        closeUser();
      } else onToast(adminErrorMessage(res, at));
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((st) => ({ ...st, userActionBusy: false }));
    }
  }

  function updateState(updates: Partial<AdminStoreState>) {
    if (!Object.keys(updates).length) return;
    assignState(updates);
  }

  const userActionDependencies = {
    api,
    onToast,
    at,
    readStateSnapshot,
    applyState,
    invalidateUsersQueries,
    refreshOpenedUserDetail,
  };
  const squadOverrideActions = createUsersStoreSquadOverrideActions(userActionDependencies);
  const hwidResetActions = createUsersStoreHwidResetAction(userActionDependencies);
  const offlinePaymentActions = createUsersStoreOfflinePaymentAction(userActionDependencies);
  const subscriptionActions = createUsersStoreSubscriptionActions({
    ...userActionDependencies,
    refreshUsersList: () => (_activeRef === "users" ? loadUsers({ refresh: true }) : undefined),
  });
  const notificationPreferenceActions =
    createUsersStoreNotificationPreferenceActions(userActionDependencies);
  const balanceActions = createUsersStoreBalanceActions({
    ...userActionDependencies,
    reportUserActionError,
  });

  return Object.assign(store, {
    updateState,
    invalidateUsersQueries,
    setActive,
    loadUsers,
    selectMatchingUsers: () => loadMatchingUsers(readStateSnapshot(), onToast),
    openUser,
    closeUser,
    copyToClipboard,
    requestBanToggle,
    applyBanToggle,
    sendTelegramProfileLink,
    extendUser,
    changeUserTariff,
    resetTrialUser,
    deleteUser,
    savePremiumTrafficOverride,
    saveRegularTrafficOverride,
    saveTrafficStrategy,
    saveHwidDeviceLimit,
    grantTraffic,
    ...createUsersStoreBulkActions(api, invalidateUsersQueries, () => loadUsers({ refresh: true })),
    ...balanceActions,
    ...squadOverrideActions,
    ...subscriptionActions,
    ...hwidResetActions,
    ...offlinePaymentActions,
    ...notificationPreferenceActions,
    loadUserLogs,
    setUserLogsSort,
    setUserLogsPage,
    openUserReferrals,
    closeUserReferrals,
    setUserReferralsPage,
    setUserReferralsSort,
  });
}

export type UsersStore = ReturnType<typeof createUsersStore>;
