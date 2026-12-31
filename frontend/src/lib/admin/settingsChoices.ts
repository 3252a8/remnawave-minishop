import type { TranslationLanguage } from "./stores/translationsStore";

type Choice = { value: string; label: string };

/** The languages the shop has texts in; a saved one it does not know stays in the list. */
export function languageChoices(
  languages: readonly TranslationLanguage[],
  current: string
): Choice[] {
  const items = languages.map(({ code, label }) => ({ value: code, label: label || code }));
  if (current && !items.some((item) => item.value === current))
    items.push({ value: current, label: current });
  return items;
}

/** What the payment systems of the shop take most often; any other code can be typed. */
const CURRENCIES = [
  "RUB",
  "USD",
  "EUR",
  "UAH",
  "KZT",
  "BYN",
  "UZS",
  "KGS",
  "AMD",
  "AZN",
  "GEL",
  "TRY",
  "GBP",
  "CNY",
  "USDT",
] as const;

export function currencyChoices(language: string): Choice[] {
  const names = new Intl.DisplayNames([language || "en"], { type: "currency", fallback: "code" });
  return CURRENCIES.map((code) => {
    // The browser names the currencies of states only: they have codes of three letters.
    const name = code.length === 3 ? names.of(code) : code;
    return { value: code, label: name && name !== code ? `${code} · ${name}` : code };
  });
}
