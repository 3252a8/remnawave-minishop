// The ledger stores these scales in bot.services.partner_common.currency_scale.
const integerCurrencies = new Set(["CLP", "ISK", "JPY", "KRW", "PYG", "VND", "XTR"]);
const threeDecimalCurrencies = new Set(["BHD", "JOD", "KWD", "OMR", "TND"]);

export function currencyDisplay(currency: string, locale?: string) {
  const code = currency.toUpperCase();
  const digits = integerCurrencies.has(code) ? 0 : threeDecimalCurrencies.has(code) ? 3 : 2;
  const iso = /^[A-Z]{3}$/.test(code);
  const formatter = new Intl.NumberFormat(locale, {
    ...(iso ? { style: "currency", currency: code } : { style: "decimal" }),
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  function format(amount: string | number) {
    // Modern Intl accepts decimal strings without converting large totals to binary floats.
    const value = formatter.format(amount as number);
    return iso ? value : value + " " + code;
  }
  return { scale: digits, format, minor: (amount: number) => format(amount / 10 ** digits) };
}
