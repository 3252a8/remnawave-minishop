import type { BillingActions } from "./billingActions";
import { requestErrorMessage } from "./requestErrors";

type LoadData = (options: { fresh?: boolean; preserveView?: boolean }) => Promise<unknown>;
type Translate = (key: string) => string;

type SubscriptionReissueActionDeps = {
  billing: Pick<BillingActions, "postSubscriptionReissue">;
  getBusy: () => boolean;
  loadData: LoadData;
  refreshDevices: () => Promise<unknown> | unknown;
  setBusy: (busy: boolean) => void;
  setDialogOpen: (open: boolean) => void;
  showToast: (message: unknown) => void;
  t: Translate;
};

export function createSubscriptionReissueAction({
  billing,
  getBusy,
  loadData,
  refreshDevices,
  setBusy,
  setDialogOpen,
  showToast,
  t,
}: SubscriptionReissueActionDeps) {
  function openSubscriptionReissueDialog() {
    if (getBusy()) return;
    setDialogOpen(true);
  }

  function closeSubscriptionReissueDialog() {
    if (getBusy()) return;
    setDialogOpen(false);
  }

  async function confirmSubscriptionReissue() {
    if (getBusy()) return;
    setBusy(true);
    try {
      const response = await billing.postSubscriptionReissue();
      if (!response.ok) throw response;
      const deliveryChannel = String(response.delivery_channel || "app");
      showToast(
        deliveryChannel === "email"
          ? t("wa_subscription_reissue_done")
          : deliveryChannel === "telegram"
            ? t("wa_subscription_reissue_done_telegram")
            : t("wa_subscription_reissue_done_app")
      );
      setDialogOpen(false);
      await loadData({ fresh: true, preserveView: true });
      await refreshDevices();
    } catch (error: unknown) {
      showToast(
        requestErrorMessage(error, t, {
          fallbackKey: "wa_subscription_reissue_failed",
          codeKeys: { subscription_not_active: "wa_subscription_reissue_requires_subscription" },
        })
      );
    } finally {
      setBusy(false);
    }
  }

  return {
    openSubscriptionReissueDialog,
    closeSubscriptionReissueDialog,
    confirmSubscriptionReissue,
  };
}
