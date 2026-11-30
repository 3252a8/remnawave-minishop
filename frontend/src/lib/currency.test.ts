import { expect, it } from "vitest";

import { currencyDisplay } from "./currency";

it("keeps custom account currencies and exact forecast totals readable", () => {
  const custom = currencyDisplay("USDT", "en-US");
  expect(custom.minor(12345)).toBe("123.45 USDT");
  expect(custom.format("123456789012345678.09")).toBe("123,456,789,012,345,678.09 USDT");
});

it("uses the ledger precision even when browser defaults differ", () => {
  expect(currencyDisplay("XTR", "en-US").minor(123)).toContain("123");
  expect(currencyDisplay("BIF", "en-US").minor(123)).toContain("1.23");
  expect(currencyDisplay("KWD", "en-US").minor(123)).toContain("0.123");
});
