import { adminErrorMessage } from "../errors.js";
import type { NotificationPreferences } from "../../webapp/notificationPreferences.js";
import { buildAdminUserActionPath } from "../../webapp/publicApi.js";
import type { AdminApi, AdminStoreState, ToastFn, TranslateFn } from "./usersStoreState.js";

type ApplyState = (updater: (snapshot: AdminStoreState) => AdminStoreState) => void;

export function createUsersStoreNotificationPreferenceActions({
  api,
  onToast,
  at,
  readStateSnapshot,
  applyState,
  invalidateUsersQueries,
  reportUserActionError = (error: unknown) =>
    onToast(
      adminErrorMessage(
        error,
        at,
        at("error_service_unavailable", {}, "The service is unavailable. Try again later.")
      )
    ),
}: {
  api: AdminApi;
  onToast: ToastFn;
  at: TranslateFn;
  readStateSnapshot: () => AdminStoreState;
  applyState: ApplyState;
  invalidateUsersQueries: (userId?: number | string) => void;
  reportUserActionError?: (error: unknown) => void;
}) {
  async function updateUserNotificationPreferences(
    preferences: NotificationPreferences
  ): Promise<void> {
    const snapshot = readStateSnapshot();
    if (!snapshot.openedUser || snapshot.userActionBusy) return;
    const targetUserId = snapshot.openedUser.user_id;
    applyState((state) => ({ ...state, userActionBusy: true }));
    try {
      const response = await api(
        buildAdminUserActionPath(targetUserId, "notification-preferences"),
        { method: "PATCH", body: JSON.stringify(preferences) }
      );
      if (!response?.ok) {
        onToast(adminErrorMessage(response, at));
        return;
      }
      const responsePreferences = (
        response as unknown as { notification_preferences: NotificationPreferences }
      ).notification_preferences;
      invalidateUsersQueries(targetUserId);
      applyState((state) =>
        state.openedUser?.user_id === targetUserId && state.openedUserDetail
          ? {
              ...state,
              openedUserDetail: {
                ...state.openedUserDetail,
                notification_preferences: responsePreferences,
              },
            }
          : state
      );
      onToast(at("user_notifications_saved", {}, "Notification preferences saved"));
    } catch (error) {
      reportUserActionError(error);
    } finally {
      applyState((state) => ({ ...state, userActionBusy: false }));
    }
  }

  async function updateReferralRewardChoice(choice: "days" | "balance"): Promise<boolean> {
    const snapshot = readStateSnapshot();
    if (!snapshot.openedUser || snapshot.userActionBusy) return false;
    const id = snapshot.openedUser.user_id;
    applyState((state) => ({ ...state, userActionBusy: true }));
    try {
      const response = await api(buildAdminUserActionPath(id, "referral-preference"), {
        method: "PATCH",
        body: JSON.stringify({ choice }),
      });
      if (!response?.ok) return false;
      invalidateUsersQueries(id);
      applyState((state) => {
        const detail = state.openedUserDetail;
        if (state.openedUser?.user_id !== id || !detail?.referral) return state;
        return {
          ...state,
          openedUserDetail: { ...detail, referral: { ...detail.referral, reward_choice: choice } },
        };
      });
      return true;
    } catch {
      return false;
    } finally {
      applyState((state) => ({ ...state, userActionBusy: false }));
    }
  }

  return { updateUserNotificationPreferences, updateReferralRewardChoice };
}
