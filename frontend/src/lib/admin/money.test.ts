import { describe, expect, it } from "vitest";

import { fmtMoney, fmtQuantity, moneySymbol } from "./format";
import { currencyScale, fmtMinorMoney, majorInputToMinor, minorToMajorInput } from "./money";

const NBSP = String.fromCharCode(160);

describe("minor and major money units", () => {
  it.each([
    ["RUB", 2],
    ["usd", 2],
    ["JPY", 0],
    ["KWD", 3],
    ["", 2],
  ])("knows the minor-unit scale of %s", (currency, scale) => {
    expect(currencyScale(currency)).toBe(scale);
  });

  it.each([
    [7500, 2, "75"],
    [1234, 2, "12.34"],
    [5, 2, "0.05"],
    [0, 2, "0"],
    ["2500", 2, "25"],
    [150, 0, "150"],
    [1500, 3, "1.5"],
    ["", 2, ""],
    [null, 2, ""],
    [undefined, 2, ""],
    ["abc", 2, ""],
  ])("shows %s minor units at scale %s as %s", (minor, scale, text) => {
    expect(minorToMajorInput(minor, scale)).toBe(text);
  });

  it.each([
    ["75", 2, 7500],
    [75, 2, 7500],
    ["12.34", 2, 1234],
    ["12,34", 2, 1234],
    [0.29, 2, 29],
    ["0", 2, 0],
    ["150", 0, 150],
    ["1.5", 3, 1500],
    ["", 2, ""],
    ["  ", 2, ""],
    [null, 2, ""],
    ["1e400", 2, ""],
  ])("stores %s at scale %s as %s minor units", (value, scale, minor) => {
    expect(majorInputToMinor(value, scale)).toBe(minor);
  });

  it("round-trips every cent of a large amount", () => {
    for (const minor of [1, 99, 1001, 123456789, 10 ** 15]) {
      expect(majorInputToMinor(minorToMajorInput(minor, 2), 2)).toBe(minor);
    }
  });
});

describe("admin money and quantity text", () => {
  it("prints the rouble sign and keeps other codes", () => {
    expect(moneySymbol("rub")).toBe("₽");
    expect(moneySymbol("USD")).toBe("USD");
    expect(moneySymbol(null)).toBe("");
  });

  it("keeps two decimals and a no-break space before the sign", () => {
    expect(fmtMoney(75, "RUB")).toBe(`75.00${NBSP}₽`);
    expect(fmtMinorMoney(15000, "RUB")).toBe(`150.00${NBSP}₽`);
    expect(fmtMinorMoney(250, "USD")).toBe(`2.50${NBSP}USD`);
    expect(fmtMinorMoney(1500, "JPY")).toBe(`1${NBSP}500.00${NBSP}JPY`);
  });

  it.each([
    [3.5, "3.5"],
    [5, "5"],
    [1.25, "1.25"],
    [0.0004, "0"],
    [1024, `1${NBSP}024`],
    [-2.5, "-2.5"],
    [10, "10"],
    [100, "100"],
  ])("prints %s with a dot decimal", (value, text) => {
    expect(fmtQuantity(value)).toBe(text);
  });
});
