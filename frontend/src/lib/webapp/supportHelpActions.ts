import { connectLinkFromSubscription } from "./connectLinks.js";
import type { HelpActions } from "./supportHelp.js";
import { regularTrafficLimitVisible } from "./traffic.js";
import type { AppSettings, SubscriptionView, Translate, VoidAction } from "./types";

type HelpActionInput = {
  t: Translate;
  settings: AppSettings;
  subscription: SubscriptionView;
  devicesEnabled: boolean;
  trafficTopupUnlocked: boolean;
  payLabel: () => string;
  openInstall: VoidAction;
  openPayment: VoidAction;
  openTrafficTopup: VoidAction;
  openDevices: VoidAction;
  openPaymentHistory: VoidAction;
};

/**
 * The buttons under help articles this customer can use right now. They are named and
 * offered on the same terms as on the home screen, so an article never leads to a refusal.
 */
export function supportHelpActions({
  t,
  settings,
  subscription,
  devicesEnabled,
  trafficTopupUnlocked,
  payLabel,
  openInstall,
  openPayment,
  openTrafficTopup,
  openDevices,
  openPaymentHistory,
}: HelpActionInput): HelpActions {
  const canInstall =
    Boolean(subscription.active) &&
    (Boolean(settings.subscription_guides_enabled) ||
      Boolean(connectLinkFromSubscription(subscription)));
  return {
    ...(canInstall && { install: { label: t("wa_install_and_configure"), run: openInstall } }),
    renew: { label: payLabel(), run: openPayment },
    ...(trafficTopupUnlocked &&
      regularTrafficLimitVisible(subscription) && {
        traffic: { label: t("wa_add_traffic"), run: openTrafficTopup },
      }),
    ...(devicesEnabled && { devices: { label: t("wa_devices_title"), run: openDevices } }),
    payments: { label: t("wa_payment_history_title"), run: openPaymentHistory },
  };
}
