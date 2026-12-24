/** Add-on rules of the purchase dialog that do not depend on how it is drawn. */
import type { TariffLimitFact } from "$lib/webapp/tariffs.js";
import type {
  CheckoutAddonDefinition,
  CheckoutAddonKind,
  CheckoutAddonSelection,
  PlanView,
} from "$lib/webapp/types.js";
import { addonOptionFor } from "./checkoutDialogText.js";

export type AddonDefinitions = Partial<Record<CheckoutAddonKind, CheckoutAddonDefinition>>;

const KINDS: readonly CheckoutAddonKind[] = ["devices", "traffic", "premium_traffic"];

function costsMoney(option: { price?: number; stars_price?: number } | undefined): boolean {
  return Number(option?.price || 0) > 0 || Number(option?.stars_price || 0) > 0;
}

/**
 * Whether the window opens with paid add-ons: limits the customer already has
 * or ones a purchase link asks for. They are part of the price from the first
 * frame, so they must be visible even in a template without the add-on block.
 */
export function addonsChargedFromStart(
  definitions: AddonDefinitions,
  initial: CheckoutAddonSelection
): boolean {
  return KINDS.some((kind) => costsMoney(addonOptionFor(definitions, kind, initial)));
}

/** Whether there is anything to add: without it the block and its heading stay away. */
export function offersAddonChoice(definitions: AddonDefinitions, showPremium: boolean): boolean {
  return KINDS.some(
    (kind) =>
      (kind !== "premium_traffic" || showPremium) && (definitions[kind]?.options?.length ?? 0) > 1
  );
}

/** The selection a window opens with: the server's initial limits. */
export function initialAddonSelection(definitions: AddonDefinitions): CheckoutAddonSelection {
  const units = (kind: CheckoutAddonKind) =>
    Number(definitions[kind]?.initial_units ?? definitions[kind]?.base_units ?? 0) || null;
  return {
    device_count: Number(definitions.devices?.initial_units || 0),
    regular_limit_gb: units("traffic"),
    premium_limit_gb: units("premium_traffic"),
  };
}

/** A paid add-on, or a limit moved away from the one the window opened with. */
export function addonsDifferFromStart(
  definitions: AddonDefinitions,
  selection: CheckoutAddonSelection
): boolean {
  if (selection.device_count > 0) return true;
  return (["traffic", "premium_traffic"] as const).some((kind) => {
    const definition = definitions[kind];
    const option = addonOptionFor(definitions, kind, selection);
    if (!definition || !option) return false;
    const initialUnits = Number(definition.initial_units ?? definition.base_units ?? 0);
    return (
      Number(option.extra_units || 0) > 0 ||
      Math.abs(Number(option.total_units || 0) - initialUnits) > 1e-9
    );
  });
}

/** A plan with the chosen add-ons in its price. */
export function planWithAddons(
  plan: PlanView | null,
  definitions: AddonDefinitions,
  selection: CheckoutAddonSelection
): PlanView | null {
  if (!plan) return plan;
  const next: PlanView = { ...plan };
  for (const kind of KINDS) {
    const option = addonOptionFor(definitions, kind, selection);
    next.price = Number(next.price || 0) + Number(option?.price || 0);
    if (Number(next.stars_price || 0) > 0) {
      next.stars_price = Number(next.stars_price || 0) + Number(option?.stars_price || 0);
    }
  }
  return next;
}

/** Whether the chosen payment method cannot sell add-ons of this plan. */
export function methodRefusesAddons(plan: PlanView | null, methodId: string): boolean {
  const method = String(methodId || "").toLowerCase();
  return Boolean(
    method &&
    plan?.checkout_addons_unavailable_payment_method_ids?.some(
      (id) => String(id).toLowerCase() === method
    )
  );
}

/** Tariff limits with the amounts chosen right now, for a limits block next to the add-ons. */
export function limitFactsWithSelection(
  facts: readonly TariffLimitFact[],
  definitions: AddonDefinitions,
  selection: CheckoutAddonSelection
): TariffLimitFact[] {
  return facts.map((fact) => {
    const definition = definitions[fact.kind];
    if (!definition || definition.options.length < 2) return fact;
    const option = addonOptionFor(definitions, fact.kind, selection);
    const units = Number(option?.total_units ?? definition.base_units ?? 0);
    if (!(units > 0)) return fact;
    return { ...fact, units, known: true, unlimited: false, unavailable: false };
  });
}
