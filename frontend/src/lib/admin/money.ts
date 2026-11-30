// Relative, not $lib: the docs-site Telegram demo imports the reward journal wording too.
import { currencyDisplay } from "../currency";
import { fmtMoney } from "./format";

/** Fraction digits of the ledger's minor unit: 2 for RUB and USD, 0 for JPY, 3 for KWD. */
export function currencyScale(currency?: string | null): number {
  return currencyDisplay(String(currency || "RUB")).scale;
}

/**
 * A stored amount in minor units (7500) as the major-unit text an admin edits ("75").
 * Blank and unparsable values stay blank, so an untouched field keeps its placeholder.
 */
export function minorToMajorInput(minor: unknown, scale: number): string {
  if (minor === null || minor === undefined || String(minor).trim() === "") return "";
  const value = Number(minor);
  return Number.isFinite(value) ? String(value / 10 ** scale) : "";
}

/**
 * Major-unit input ("75.5", "75,5" or 75.5) as the integer amount of minor units the
 * backend stores (7550). Blank and unparsable input returns "" so the field stays unset.
 */
export function majorInputToMinor(value: unknown, scale: number): number | "" {
  if (value === null || value === undefined) return "";
  const text = String(value).trim().replace(",", ".");
  if (!text) return "";
  const amount = Number(text);
  return Number.isFinite(amount) ? Math.round(amount * 10 ** scale) : "";
}

/** A ledger amount stored in minor units, printed like every other admin amount ("150.00 ₽"). */
export function fmtMinorMoney(minor: unknown, currency?: string | null): string {
  return fmtMoney(Number(minor || 0) / 10 ** currencyScale(currency), currency);
}
