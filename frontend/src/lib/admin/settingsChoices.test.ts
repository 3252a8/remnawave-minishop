import { describe, expect, it } from "vitest";
import { currencyChoices, languageChoices } from "./settingsChoices";

describe("choices of the shop's language and currency", () => {
  it("offers the installed languages and keeps a saved one it does not know", () => {
    const installed = [
      { code: "ru", label: "Russian", base: true },
      { code: "de", label: "" },
    ];
    expect(languageChoices(installed, "ru")).toEqual([
      { value: "ru", label: "Russian" },
      { value: "de", label: "de" },
    ]);
    expect(languageChoices(installed, "uk").at(-1)).toEqual({ value: "uk", label: "uk" });
    expect(languageChoices([], "")).toEqual([]);
  });

  it("names the currencies in the panel's language", () => {
    const items = currencyChoices("en");
    expect(items[0]).toEqual({ value: "RUB", label: "RUB · Russian Ruble" });
    expect(items.find((item) => item.value === "USDT")?.label).toBe("USDT");
    expect(new Set(items.map((item) => item.value)).size).toBe(items.length);
  });
});
