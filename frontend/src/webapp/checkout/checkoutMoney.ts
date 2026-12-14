/**
 * `formatMoney` in pieces, for a number that rolls: the whole part changes digit by
 * digit, the kopecks and the currency follow it. A sum written beside plain text of
 * the same window has to look the same, whatever the browser's own number format is.
 */
import { formatMoney } from "$lib/webapp/formatters.js";

export type MoneyParts = {
  whole: number;
  /** ".50" or nothing. */
  fraction: string;
  /** " ₽", as the cabinet writes it. */
  sign: string;
  /** The figures without the currency: "1 284.50". */
  figures: string;
  /** The whole text, the same as `formatMoney` gives. */
  text: string;
};

export function moneyParts(amount: number, currency: string): MoneyParts {
  // Sums of decimals carry a tail no currency has.
  const value = Math.round(Number(amount || 0) * 1000) / 1000;
  // A third digit (some currencies have one) is part of the price: it is never rounded away.
  const cents = value.toFixed(2);
  const [whole, digits = ""] = (Number(cents) === value ? cents : String(value)).split(".");
  const fraction = Number(digits) ? `.${digits}` : "";
  const sign = formatMoney(0, currency).slice(1);
  const figures = `${formatMoney(whole, currency).slice(0, -sign.length)}${fraction}`;
  return { whole: Number(whole), fraction, sign, figures, text: `${figures}${sign}` };
}
