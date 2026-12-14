import { describe, expect, it } from "vitest";
import { formatMoney } from "$lib/webapp/formatters.js";
import { moneyParts } from "./checkoutMoney.js";

describe("money in pieces", () => {
  it("reads exactly as formatMoney writes it", () => {
    for (const currency of ["RUB", "USD", "usdt"]) {
      for (const amount of [0, 5, 99.9, 300, 1284.5, 2284.05, 1234567.89]) {
        const { whole, fraction, sign, text } = moneyParts(amount, currency);
        expect(text).toBe(formatMoney(amount, currency));
        expect(text.startsWith(formatMoney(whole, currency).slice(0, -sign.length))).toBe(true);
        expect(text.endsWith(`${fraction}${sign}`)).toBe(true);
      }
    }
    expect(moneyParts(1284.5, "RUB")).toEqual({
      whole: 1284,
      fraction: ".50",
      sign: " ₽",
      figures: "1 284.50",
      text: "1 284.50 ₽",
    });
  });

  it("drops the tail of added decimals, never a digit of the price", () => {
    expect(moneyParts(0.1 + 0.2, "RUB").figures).toBe("0.30");
    expect(moneyParts(1.234, "KWD").figures).toBe("1.234");
  });
});
