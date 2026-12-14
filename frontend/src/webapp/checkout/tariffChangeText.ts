/** The words of a tariff change in a templated window: the tiles of its options. */
import { formatTrafficGb } from "$lib/webapp/formatters.js";
import { unitPluralBucket } from "$lib/webapp/plurals.js";
import type { PlanView, TariffChangeAction, Translate } from "$lib/webapp/types.js";
import { periodShortLabel } from "./checkoutTariffs.js";

/** One way to change the tariff as a tile: what it is, the price or the result, what it means. */
export type TariffChangeTile = { label: string; value: string; hint: string };

/** The term of a paid period; the server names it, older payloads only give its length. */
function periodTitle(action: TariffChangeAction, t: Translate, lang: string): string {
  return String(action.title || "").trim() || periodShortLabel(action as PlanView, t, lang);
}

function daysText(days: number, t: Translate, lang: string): string {
  return t(`wa_co_days_${unitPluralBucket(days, lang)}`, { count: days });
}

/** A number and its word stay on one line of a narrow tile. */
function unbroken(text: string): string {
  return text.replace(/(\d) (?=\S)/g, "$1\u00a0");
}

/** What happens to the term when the remaining days are counted again. */
function recalcHint(action: TariffChangeAction, t: Translate, lang: string): string {
  const after = Number(action.days_after || 0);
  const now = Number(action.remaining_days || 0);
  // Without the current term there is nothing to compare with.
  if (!(now > 0)) return "";
  if (after === now) return t("wa_co_change_same_days");
  return t(after < now ? "wa_co_change_shorter" : "wa_co_change_longer", {
    days: daysText(now, t, lang),
  });
}

/**
 * Every action the server sends (`_serialize_tariff_change_target`), from its own
 * fields. An unknown one still shows its title and price: a tile never hides a charge.
 */
export function tariffChangeTile(
  action: TariffChangeAction,
  words: TariffChangeWords
): TariffChangeTile {
  const tile = tileOf(action, words);
  return { label: tile.label, value: unbroken(tile.value), hint: unbroken(tile.hint) };
}

type TariffChangeWords = {
  /** The price in the currency of the chosen payment method. */
  price: string;
  /** When the subscription ends now, dd.mm.yyyy; empty when it is unknown. */
  endDate: string;
  t: Translate;
  lang: string;
};

function tileOf(
  action: TariffChangeAction,
  { price, endDate, t, lang }: TariffChangeWords
): TariffChangeTile {
  const gigabytes = (value: unknown) => formatTrafficGb(Number(value || 0));
  switch (String(action.mode || "")) {
    case "recalc_days":
      return {
        label: t("wa_co_change_free"),
        value: daysText(Number(action.days_after || 0), t, lang),
        hint: recalcHint(action, t, lang),
      };
    case "convert_days_to_gb":
      return {
        label: t("wa_co_change_free"),
        value: gigabytes(action.converted_gb),
        hint: Number(action.remaining_days)
          ? t("wa_co_change_instead", { days: Number(action.remaining_days) })
          : "",
      };
    case "paid_diff":
      return {
        label: t("wa_co_change_paid"),
        value: price,
        hint: endDate ? t("wa_co_change_until", { date: endDate }) : t("wa_co_change_same_days"),
      };
    case "buy_package":
      return {
        label: `+${gigabytes(action.traffic_gb)}`,
        value: price,
        hint: t("wa_co_change_after_payment"),
      };
    case "buy_period":
      return {
        label: periodTitle(action, t, lang),
        value: price,
        hint: t("wa_co_change_after_payment"),
      };
  }
  const paid = action.kind === "payment";
  const title = String(action.title || action.mode || "");
  return paid
    ? { label: title, value: price, hint: t("wa_co_change_after_payment") }
    : { label: "", value: title, hint: "" };
}
