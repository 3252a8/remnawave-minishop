/** The numbers of a plate: a limit, a date or a sum with a word over each. */
import type { Translate } from "$lib/webapp/types.js";
import type { PlateCell } from "../parts/plate.js";
import { tariffPosterFigure, type CheckoutTariffFact } from "./checkoutTariffs.js";

/**
 * The limits of a tariff as cells. Beside the bars there is room for two: premium
 * traffic then has a row of its own.
 */
export function limitCells(
  facts: readonly CheckoutTariffFact[],
  beside: boolean,
  t: Translate,
  lang: string
): PlateCell[] {
  return facts.map((fact) => {
    const figure = tariffPosterFigure(fact, t, lang);
    const name = { devices: "wa_co_compare_devices", traffic: "wa_co_compare_traffic" };
    // "A month" says enough over the gigabytes; without a period they are named.
    const named = fact.kind === "devices" || (fact.kind === "traffic" && !fact.period);
    return {
      key: fact.kind,
      label: named ? t(name[fact.kind as keyof typeof name]) : figure.words,
      value: figure.value,
      wide: beside && fact.kind === "premium_traffic",
    };
  });
}
