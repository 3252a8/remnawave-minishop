import { builtinCheckoutLayout } from "$lib/checkout/builtins";
import { defaultCheckoutLayout, type CheckoutLayout } from "$lib/checkout/layout";
import { describe, expect, it } from "vitest";

import {
  CHECKOUT_NAME_LIMIT,
  nameIn,
  oneName,
  cornerMark,
  isTariffLookError,
  parseLayoutFile,
  setTariffAppearance,
  tariffLookKey,
  withClassicSettings,
  withCurrentTariffKeys,
} from "./checkoutLayoutEditor";
import {
  copiedName as copiedNameWithin,
  isDraftDirty as isLayoutDirty,
  setLocalizedValue,
  valueSignature as layoutSignature,
} from "$lib/builder/draft";

const copiedName = (name: string, wrap: (name: string) => string) =>
  copiedNameWithin(name, wrap, CHECKOUT_NAME_LIMIT);

function layout(): CheckoutLayout {
  return { ...defaultCheckoutLayout(), key: "mine", name: { ru: "Мой" } };
}

describe("classic's store settings", () => {
  it("draw classic as the server does and go back without a trace", () => {
    const classic = builtinCheckoutLayout("classic")!;
    const settings = {
      methodsMode: "dropdown",
      addonsExpanded: false,
      valueAnimation: true,
    } as const;
    expect(withClassicSettings(classic, settings)).toEqual(classic);
    const changed = withClassicSettings(classic, {
      methodsMode: "buttons",
      addonsExpanded: true,
      valueAnimation: false,
    });
    expect(changed.animate_values).toBe(false);
    expect(changed.blocks.filter((block, index) => block !== classic.blocks[index])).toEqual([
      { type: "addons", view: "sliders", expanded: true },
      { type: "methods", view: "grid" },
    ]);
    expect(withClassicSettings(changed, settings)).toEqual(classic);
  });
});

describe("tariff appearance", () => {
  it("drops empty values and trims the corner mark to two characters", () => {
    let value = setTariffAppearance(layout(), "pro", { accent: "#19e68c", corner: " ABC " });
    expect(value.tariffs.pro).toEqual({ accent: "#19e68c", corner: "AB" });
    expect(cornerMark("🔥🔥🔥")).toBe("🔥🔥");
    value = setTariffAppearance(value, "pro", { accent: undefined, corner: "" });
    expect(value.tariffs.pro).toBeUndefined();
  });

  it("removes an emptied language and an emptied label", () => {
    const label = setLocalizedValue({ ru: "Хит" }, "ru", "  ", 40);
    expect(label).toBeUndefined();
    expect(setLocalizedValue(undefined, "en", "Popular", 3)).toEqual({ en: "Pop" });
  });

  it("keeps the look of a renamed tariff and moves it to the new key on a change", () => {
    const base = { ...layout(), tariffs: { old: { corner: "O" }, older: { corner: "X" } } };
    const former = ["older", "old"];
    expect(tariffLookKey(base.tariffs, "pro", former)).toBe("old");
    expect(tariffLookKey({ ...base.tariffs, pro: {} }, "pro", former)).toBe("pro");
    expect(tariffLookKey(base.tariffs, "new")).toBe("new");

    const changed = setTariffAppearance(base, "pro", { accent: "#19e68c" }, former);
    expect(changed.tariffs).toEqual({ pro: { corner: "O", accent: "#19e68c" } });
    expect(base.tariffs.old).toEqual({ corner: "O" });
    // Emptied, the former look does not come back.
    const emptied = setTariffAppearance(base, "pro", { corner: "" }, former);
    expect(emptied.tariffs).toEqual({});
  });

  it("shows the preview every look under the current key", () => {
    const base = { ...layout(), tariffs: { old: { corner: "O" }, base: { corner: "B" } } };
    const catalog = [{ key: "pro", legacy_keys: ["old"] }, { key: "base" }];
    expect(withCurrentTariffKeys(base, catalog).tariffs).toEqual({
      pro: { corner: "O" },
      base: { corner: "B" },
    });
    expect(withCurrentTariffKeys(base, [{ key: "base" }])).toBe(base);
    expect(withCurrentTariffKeys(base, undefined)).toBe(base);
  });

  it("matches an error path by the whole key", () => {
    expect(isTariffLookError("tariffs.pro.accent", ["pro"])).toBe(true);
    expect(isTariffLookError("tariffs.old.accent", ["pro", "old"])).toBe(true);
    expect(isTariffLookError("tariffs.pro-max.accent", ["pro"])).toBe(false);
  });
});

describe("dirty tracking", () => {
  it("ignores key order and notices real changes", () => {
    const base = layout();
    const saved = layoutSignature(base);
    const reordered = JSON.parse(
      JSON.stringify(Object.fromEntries(Object.entries(base).reverse()))
    ) as CheckoutLayout;
    expect(isLayoutDirty(reordered, saved)).toBe(false);
    expect(isLayoutDirty({ ...base, motion: "none" }, saved)).toBe(true);
    expect(isLayoutDirty(null, saved)).toBe(false);
  });
});

describe("import", () => {
  it("reads a layout or an exported item and rejects other files", () => {
    const text = JSON.stringify(layout());
    expect("layout" in parseLayoutFile(text)).toBe(true);
    expect("layout" in parseLayoutFile(JSON.stringify({ layout: layout() }))).toBe(true);
    expect(parseLayoutFile("{")).toEqual({ error: "checkout_layout_import_not_json" });
    expect(parseLayoutFile("[1]")).toEqual({ error: "checkout_layout_import_not_layout" });
    expect(parseLayoutFile('{"a":1}')).toEqual({ error: "checkout_layout_import_not_layout" });
  });
});

describe("the name of a copy", () => {
  const ru = (name: string) => `${name} — копия`;
  it("fits the limit whole, the name is shortened", () => {
    expect(copiedName("Витрина", ru)).toBe("Витрина — копия");
    for (const length of [52, 53, 60]) {
      const name = copiedName("Я".repeat(length), ru);
      expect([...name].length).toBeLessThanOrEqual(CHECKOUT_NAME_LIMIT);
      expect(name.endsWith(" — копия")).toBe(true);
    }
    expect(copiedName("Я".repeat(60), ru)).toContain("…");
    // Signs outside the basic plane count as one, as the server counts them.
    expect([...copiedName("🎁".repeat(60), ru)].length).toBeLessThanOrEqual(CHECKOUT_NAME_LIMIT);
    expect(copiedName("🎁".repeat(60), ru)).not.toContain("\ufffd");
  });

  it("keeps one name, under the admin's language, that every language reads", () => {
    expect(oneName("Витрина к празднику", "ru")).toEqual({ ru: "Витрина к празднику" });
    expect(oneName("   ", "ru")).toEqual({});
    expect([...(oneName("Я".repeat(80), "en").en ?? "")].length).toBe(CHECKOUT_NAME_LIMIT);
    expect(nameIn({ ru: "Моя витрина", en: "My showcase" }, "en")).toBe("My showcase");
    expect(nameIn({ ru: "Моя витрина" }, "en")).toBe("Моя витрина");
    expect(nameIn({ en: "Showcase" }, "ru")).toBe("Showcase");
    expect(nameIn(undefined, "ru")).toBe("");
  });
});
