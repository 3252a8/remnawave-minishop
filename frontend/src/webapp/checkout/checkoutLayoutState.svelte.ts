/**
 * Selection rules of a templated purchase window: which scenario it is, which
 * tariffs can be chosen, and what is selected when it opens. Prices, quotes
 * and payments stay in the purchase dialog; this only moves the selection the
 * dialog already owns (tariff key, plan, step).
 */
import type { CheckoutLayout, CheckoutScenario } from "$lib/checkout/layout.js";
import {
  currentCheckoutDevice,
  isTrafficPlan,
  preselectIndex,
  resolveCheckoutScenario,
  withNeededBlocks,
  type CheckoutDevice,
} from "$lib/checkout/resolve.js";
import { billingDurationDays } from "$lib/webapp/subscriptionPeriods.js";
import { yieldsToPurchase } from "$lib/webapp/subscriptionSources.js";
import { isTrialPaymentPlan, planKey } from "$lib/webapp/tariffs.js";
import type { PlanView, SubscriptionView, TariffView, Translate } from "$lib/webapp/types.js";
import { buildTariffOptions, plansOfTariff } from "./checkoutTariffs.js";
import { createPromoInUse } from "./promoInUse.svelte.js";
import { withoutRepeats } from "./uniqueKeys.js";

type SelectionPatch = { tariffKey?: string; plan?: PlanView | null; step?: string };

export type CheckoutLayoutStateDeps = {
  layout: () => CheckoutLayout | null;
  /** A gift: every tariff of the catalog, for someone else. */
  gift?: () => boolean;
  open: () => boolean;
  plans: () => PlanView[];
  tariffMode: () => boolean;
  singleTariffMode: () => boolean;
  catalog: () => TariffView[];
  subscription: () => SubscriptionView;
  selectedTariffKey: () => string;
  selectedPlan: () => PlanView | null;
  /** The window was opened for exactly this plan (a link with a period): keep it. */
  planRequested?: () => boolean;
  /** The price holds paid add-ons from the first frame, or a promo code: show their blocks. */
  addonsCharged?: () => boolean;
  promoInUse?: () => boolean;
  select: (patch: SelectionPatch) => void;
};

export function createCheckoutLayoutState(deps: CheckoutLayoutStateDeps) {
  let device = $state<CheckoutDevice>(currentCheckoutDevice());

  // A trial or a shared access is not bought yet: its customer makes a first purchase, of any tariff.
  const renewing = $derived(
    Boolean(deps.subscription()?.active) && !yieldsToPurchase(deps.subscription())
  );
  const scenario = $derived<CheckoutScenario>(
    deps.gift?.() ? "gift" : renewing ? "renewal" : "first_purchase"
  );
  /** This screen's own settings (purchase, renewal or gift). */
  const screen = $derived.by(() => {
    const layout = deps.layout();
    return layout ? resolveCheckoutScenario(layout, scenario) : null;
  });
  // A trial plan keeps the classic summary.
  const chosen = $derived(isTrialPaymentPlan(deps.selectedPlan()) ? null : screen);
  const promoInUse = createPromoInUse(deps.open, () => Boolean(deps.promoInUse?.()));
  // What the price already contains stays visible, whatever the template leaves out.
  const resolved = $derived(
    chosen &&
      withNeededBlocks(chosen, [
        ...(deps.addonsCharged?.() ? [{ type: "addons" as const, view: "stepper" }] : []),
        ...(promoInUse.visible ? [{ type: "promo" as const, view: "row" }] : []),
      ])
  );
  /** As in the classic window: a renewal keeps the current tariff. */
  const tariffChoice = $derived.by(() => {
    if (!deps.tariffMode() || deps.singleTariffMode()) return false;
    const subscription = deps.subscription();
    const catalog = deps.catalog();
    if (deps.gift?.()) return catalog.length > 1;
    if (renewing && catalog.some((tariff) => tariff.key === subscription.tariff_key)) {
      return false;
    }
    return catalog.length > 1;
  });
  /** A renewal of the customer's own tariff: it is still sold, so there is nothing to choose. */
  const renewsOwnTariff = $derived.by(() => {
    const key = String(deps.subscription()?.tariff_key || "");
    return (
      scenario === "renewal" && !tariffChoice && Boolean(key) && deps.selectedTariffKey() === key
    );
  });
  const visibleTariffs = $derived.by(() => {
    const catalog = deps.catalog();
    if (tariffChoice) return catalog;
    const key = deps.selectedTariffKey();
    return catalog.filter((tariff) => tariff.key === key);
  });
  // Whatever the catalog repeats, the window opens: a plan is chosen by its key.
  const periodPlans = $derived(
    withoutRepeats(
      deps.tariffMode() ? plansOfTariff(deps.plans(), deps.selectedTariffKey()) : deps.plans(),
      planKey
    )
  );

  /** The plan the screen's rule selects: the last paid length, else the first listed. */
  function preselected(plans: PlanView[]): PlanView | null {
    if (!plans.length) return null;
    const lastDays = deps.gift?.() ? 0 : Number(deps.subscription()?.last_paid_duration_days || 0);
    const index = preselectIndex(
      plans,
      screen?.preselect || "last_paid",
      (plan) => lastDays > 0 && !isTrafficPlan(plan) && billingDurationDays(plan) === lastDays
    );
    return plans[Math.max(0, index)] || null;
  }

  /** The tariff to open with when the store chose none. */
  function openingTariff(): string {
    const catalog = deps.catalog();
    const lastPaid = String((!deps.gift?.() && deps.subscription()?.last_paid_tariff_key) || "");
    if (screen?.preselect === "last_paid" && catalog.some((tariff) => tariff.key === lastPaid)) {
      return lastPaid;
    }
    return (catalog.find((tariff) => tariff.is_default) || catalog[0])?.key || "";
  }

  function selectTariff(key: string): void {
    if (!key || key === deps.selectedTariffKey()) return;
    const plans = plansOfTariff(deps.plans(), key);
    const current = deps.selectedPlan();
    // Keep the same length when the new tariff has it: switching tariffs
    // should not reset a chosen year back to a month.
    const sameLength = current
      ? plans.find(
          (plan) =>
            Number(plan.months || 0) === Number(current.months || 0) &&
            Number(plan.duration_days || 0) === Number(current.duration_days || 0)
        )
      : null;
    deps.select({ tariffKey: key, plan: sameLength || preselected(plans), step: "checkout" });
  }

  // On every opening: pick a tariff when none is chosen yet and apply the
  // template's preselection. The classic window would first show a tariff
  // list; a template shows tariffs and periods together, so the window is
  // always in its checkout step.
  let wasOpen = false;
  $effect(() => {
    const open = deps.open();
    const layout = deps.layout();
    if (!open) {
      wasOpen = false;
      return;
    }
    if (wasOpen || !layout) return;
    wasOpen = true;
    device = currentCheckoutDevice();
    const plan = deps.selectedPlan();
    if (isTrialPaymentPlan(plan)) return;
    let key = deps.selectedTariffKey();
    if (deps.tariffMode() && !key) key = openingTariff();
    const plans = deps.tariffMode() ? plansOfTariff(deps.plans(), key) : deps.plans();
    const requested =
      deps.planRequested?.() && plan
        ? plans.find((item) => planKey(item) === planKey(plan))
        : undefined;
    deps.select({ tariffKey: key, plan: requested || preselected(plans), step: "checkout" });
  });

  return {
    get device() {
      return device;
    },
    get scenario() {
      return scenario;
    },
    get resolved() {
      return resolved;
    },
    /** The template itself offers add-ons; a block added for a charged limit needs no step. */
    get offersAddons() {
      return Boolean(chosen?.blocks.some((block) => block.type === "addons"));
    },
    /**
     * The limits are on screen, in their own block or on the renewed tariff: the
     * add-on sliders need no summary of their own.
     */
    get showsLimits() {
      return Boolean(
        chosen?.blocks.some(
          (block) =>
            (block.type === "limits" && block.view !== "hidden") ||
            (renewsOwnTariff && Boolean(block.current) && block.current !== "none")
        )
      );
    },
    get tariffChoice() {
      return tariffChoice;
    },
    get renewsOwnTariff() {
      return renewsOwnTariff;
    },
    get visibleTariffs() {
      return visibleTariffs;
    },
    get periodPlans() {
      return periodPlans;
    },
    selectTariff,
    tariffOptions: (t: Translate, lang: string, method: string) =>
      buildTariffOptions(
        visibleTariffs,
        deps.plans(),
        deps.layout()?.tariffs || {},
        t,
        lang,
        method
      ),
  };
}
