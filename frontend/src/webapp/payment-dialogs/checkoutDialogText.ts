/** Title and caption rules of the purchase dialog (moved out of the component as is). */
import { isSubscriptionPlan } from "$lib/webapp/tariffs.js";
import type {
  CheckoutAddonDefinition,
  CheckoutAddonKind,
  CheckoutAddonSelection,
  PlanView,
  TariffView,
  Translate,
} from "$lib/webapp/types.js";

export type CheckoutDialogTextInput = {
  gift: boolean;
  trial: boolean;
  singleTariffMode: boolean;
  tariffMode: boolean;
  trafficMode: boolean;
  paymentStep: string;
  selectedTariff: TariffView | null;
  purchaseDescription: string;
  t: Translate;
};

export function checkoutDialogTitle(input: CheckoutDialogTextInput): string {
  const { gift, trial, singleTariffMode, selectedTariff, tariffMode, trafficMode, t } = input;
  if (gift) return t("wa_gift_buy_title");
  if (trial) return t("wa_trial_payment_title");
  if (singleTariffMode) {
    return selectedTariff?.billing_model === "traffic"
      ? t("wa_traffic_packages_title")
      : t("wa_subscription_title");
  }
  if (tariffMode) return t("wa_tariffs_title");
  return trafficMode ? t("wa_traffic_packages_title") : t("wa_subscription_title");
}

export function checkoutDialogDescription(input: CheckoutDialogTextInput): string {
  const { gift, trial, singleTariffMode, selectedTariff, tariffMode, trafficMode, t } = input;
  if (gift) return "";
  if (trial) return t("wa_trial_payment_description");
  if (tariffMode) {
    if (singleTariffMode) {
      return selectedTariff?.billing_model === "traffic"
        ? t("wa_traffic_packages_choose")
        : t("wa_subscription_choose_period");
    }
    return input.paymentStep === "checkout" && selectedTariff
      ? t("wa_tariff_choose_period_payment", { tariff: selectedTariff.title })
      : t("wa_tariffs_choose");
  }
  return trafficMode ? t("wa_traffic_packages_choose") : t("wa_subscription_choose_period");
}

export function showCheckoutPurchaseDescription(input: CheckoutDialogTextInput): boolean {
  if (input.trial) return false;
  if (!input.purchaseDescription.trim() || input.trafficMode) return false;
  if (!input.tariffMode) return true;
  if (input.paymentStep === "tariff") return false;
  return String(input.selectedTariff?.billing_model || "period").toLowerCase() !== "traffic";
}

export function showCompactCheckoutHeader(input: CheckoutDialogTextInput): boolean {
  if (input.gift) return false;
  if (input.trial) return false;
  if (input.trafficMode) return false;
  if (!input.tariffMode) return true;
  if (input.paymentStep === "tariff") return false;
  return String(input.selectedTariff?.billing_model || "period").toLowerCase() !== "traffic";
}

/** Add-ons a plan offers; Telegram Stars drop options without a Stars price. */
export function checkoutAddonDefinitionsFor(
  plan: PlanView | null,
  starsMethod: boolean
): Partial<Record<CheckoutAddonKind, CheckoutAddonDefinition>> {
  if (!isSubscriptionPlan(plan)) return {};
  const definitions = plan?.checkout_addons || {};
  if (!starsMethod) return definitions;
  const supported: Partial<Record<CheckoutAddonKind, CheckoutAddonDefinition>> = {};
  for (const kind of ["devices", "traffic", "premium_traffic"] as CheckoutAddonKind[]) {
    const definition = definitions[kind];
    if (!definition) continue;
    const options = definition.options.filter(
      (option) => Number(option.extra_units || 0) <= 0 || Number(option.stars_price || 0) > 0
    );
    if (options.length > 1) supported[kind] = { ...definition, options };
  }
  return supported;
}

type AddonDefinitions = Partial<Record<CheckoutAddonKind, CheckoutAddonDefinition>>;

/** The option matching the current selection (devices by extra units, traffic by total). */
export function addonOptionFor(
  definitions: AddonDefinitions,
  kind: CheckoutAddonKind,
  selection: CheckoutAddonSelection
) {
  const selected =
    kind === "devices"
      ? selection.device_count
      : kind === "traffic"
        ? selection.regular_limit_gb
        : selection.premium_limit_gb;
  return definitions[kind]?.options?.find(
    (option) =>
      Math.abs(
        Number(kind === "devices" ? option.extra_units || 0 : option.total_units || 0) -
          Number(selected || 0)
      ) < 1e-9
  );
}

/** A deep link's requested amount mapped onto an offered option, or the fallback. */
export function addonPresetValue(
  definitions: AddonDefinitions,
  kind: CheckoutAddonKind,
  requested: number | null,
  fallback: number | null
): number | null {
  if (requested == null) return fallback;
  const definition = definitions[kind];
  if (!definition) return fallback;
  const option = definition.options.find((candidate) => {
    const candidateValue =
      kind === "devices"
        ? Number(candidate.total_units ?? candidate.extra_units ?? 0)
        : Number(candidate.total_units || 0);
    return Math.abs(candidateValue - requested) < 1e-9;
  });
  if (!option) return fallback;
  return kind === "devices" ? Number(option.extra_units || 0) : Number(option.total_units || 0);
}

/** Which part of the payment controls a template block draws; no block = the classic set. */
export function checkoutPaymentPart(
  block: { type: string } | null
): "all" | "methods" | "promo" | "balance" | "summary" {
  if (!block) return "all";
  return (
    (["methods", "promo", "balance"] as const).find((part) => part === block.type) || "summary"
  );
}
