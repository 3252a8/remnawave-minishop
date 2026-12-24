/**
 * How one limit changes with the tariff: both values and whether the customer gets
 * more or less. Only comparable values are called more or less: gigabytes a month
 * against a one-time package are shown as they are.
 */
import type { CheckoutAddonKind, TariffLimitFact } from "$lib/webapp/tariffs.js";

export type LimitTone = "more" | "less" | "same" | "unclear";
export type LimitState = "unknown" | "none" | "unlimited" | "limited" | "range";
export type LimitSide = { state: LimitState; units: number; text: string };
export type LimitChange = {
  kind: CheckoutAddonKind;
  from: LimitSide;
  to: LimitSide;
  tone: LimitTone;
  /** The name with its period ("Traffic per month") when it fits both values. */
  label: string;
};

const KINDS: readonly CheckoutAddonKind[] = ["devices", "traffic", "premium_traffic"];

function factOf(facts: readonly TariffLimitFact[], kind: CheckoutAddonKind) {
  return facts.find((item) => item.kind === kind);
}

function side(fact: TariffLimitFact | undefined): LimitSide {
  if (fact?.unavailable) return { state: "none", units: 0, text: "" };
  if (!fact?.known) return { state: "unknown", units: 0, text: "" };
  if (fact.valueText) return { state: "range", units: fact.units, text: fact.valueText };
  if (fact.unlimited) return { state: "unlimited", units: 0, text: "" };
  return { state: "limited", units: fact.units, text: "" };
}

function weight(value: LimitSide): number {
  return value.state === "unlimited" ? Infinity : value.units;
}

function tone(from: LimitSide, to: LimitSide, samePeriod: boolean): LimitTone {
  if (from.state === "unknown" || to.state === "unknown") return "unclear";
  if (from.state === "range" || to.state === "range" || !samePeriod) return "unclear";
  if (weight(from) === weight(to)) return "same";
  return weight(to) > weight(from) ? "more" : "less";
}

/** Whether a tariff says anything about a limit: a row nobody fills is not drawn. */
export function limitKinds(tariffs: readonly (readonly TariffLimitFact[])[]): CheckoutAddonKind[] {
  return KINDS.filter((kind) =>
    tariffs.some((facts) => {
      const state = side(factOf(facts, kind)).state;
      return state !== "unknown" && state !== "none";
    })
  );
}

export function limitChange(
  kind: CheckoutAddonKind,
  fromFacts: readonly TariffLimitFact[],
  toFacts: readonly TariffLimitFact[]
): LimitChange {
  const fromFact = factOf(fromFacts, kind);
  const toFact = factOf(toFacts, kind);
  const from = side(fromFact);
  const to = side(toFact);
  const named = [
    from.state === "limited" ? fromFact?.label : "",
    to.state === "limited" ? toFact?.label : "",
  ].filter(Boolean) as string[];
  const samePeriod = named.length < 2 || named[0] === named[1];
  const ranged = from.state === "range" || to.state === "range";
  return {
    kind,
    from,
    to,
    tone: tone(from, to, samePeriod),
    label: samePeriod && !ranged ? named[0] || "" : "",
  };
}
