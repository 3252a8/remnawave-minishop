import { adminErrorMessage } from "../errors.js";
import { buildAdminUserActionPath } from "../../webapp/publicApi";
import type {
  AdminStoreState,
  AdminApi,
  SnapshotOptions,
  ToastFn,
  TranslateFn,
} from "./usersStoreState";

export type OfflinePaymentMethod = "card" | "cash" | "other";

/** A payment made outside the shop, as the administrator records it. */
export type OfflinePaymentDraft = {
  requestId: string;
  amount: number;
  currency: string;
  method: OfflinePaymentMethod;
  paidOn: string;
  note: string;
  /** Days bought; leave out to mark the active subscription, granted without payment, as paid. */
  periodDays?: number;
  tariffKey?: string;
  notifyUser?: boolean;
};

export function createUsersStoreOfflinePaymentAction({
  api,
  onToast,
  at,
  readStateSnapshot,
  applyState,
  invalidateUsersQueries,
  refreshOpenedUserDetail,
}: {
  api: AdminApi;
  onToast: ToastFn;
  at: TranslateFn;
  readStateSnapshot: () => AdminStoreState;
  applyState: (updater: (state: AdminStoreState) => AdminStoreState) => void;
  invalidateUsersQueries: (userId?: number | string) => void;
  refreshOpenedUserDetail: (options?: SnapshotOptions) => Promise<unknown>;
}) {
  async function recordOfflinePayment(draft: OfflinePaymentDraft): Promise<boolean> {
    const state = readStateSnapshot();
    if (!state.openedUser || state.userActionBusy) return false;
    const userId = state.openedUser.user_id;
    const extending = draft.periodDays !== undefined;
    applyState((current) => ({ ...current, userActionBusy: true }));
    let succeeded = false;
    try {
      const response = await api(buildAdminUserActionPath(userId, "offline-payment"), {
        method: "POST",
        body: JSON.stringify({
          request_id: draft.requestId,
          amount: draft.amount,
          currency: draft.currency,
          method: draft.method,
          paid_on: draft.paidOn,
          note: draft.note,
          ...(extending
            ? {
                period_days: draft.periodDays,
                tariff_key: draft.tariffKey || null,
                notify_user: draft.notifyUser ?? true,
              }
            : {}),
        }),
      });
      succeeded = Boolean(response?.ok);
      onToast(
        succeeded
          ? extending
            ? at("user_offline_payment_accepted", {}, "Payment recorded, subscription extended")
            : at("user_offline_payment_marked", {}, "Subscription marked as paid")
          : adminErrorMessage(response, at)
      );
    } catch (error) {
      onToast(adminErrorMessage(error, at));
    } finally {
      invalidateUsersQueries(userId);
      try {
        if (succeeded && readStateSnapshot().openedUser?.user_id === userId) {
          await refreshOpenedUserDetail({
            resetTrafficStrategy: false,
            resetPremium: false,
            resetRegular: false,
            resetHwid: false,
            resetGrant: false,
          });
        }
      } finally {
        applyState((current) => ({ ...current, userActionBusy: false }));
      }
    }
    return succeeded;
  }

  return { recordOfflinePayment };
}
