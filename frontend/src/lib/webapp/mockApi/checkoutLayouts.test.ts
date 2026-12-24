import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { builtinCheckoutLayout } from "$lib/checkout/builtins";
import type { CheckoutBlock, CheckoutLayout } from "$lib/checkout/layout";
import { checkoutLayoutsResponse } from "./checkoutLayouts";

type Answer = { ok: boolean; path?: string; item?: { layout: CheckoutLayout } };

const COPY = "/admin/checkout-layouts/my-showcase";

function save(patch: Partial<CheckoutLayout>): Answer {
  const layout = { ...builtinCheckoutLayout("compact")!, ...patch };
  return checkoutLayoutsResponse(COPY, {
    method: "PUT",
    body: JSON.stringify({ layout }),
  }) as Answer;
}

const PAYABLE: CheckoutBlock[] = [
  { type: "header" },
  { type: "tariffs" },
  { type: "periods" },
  { type: "methods" },
  { type: "summary" },
];

describe("demo checkout layouts", () => {
  beforeEach(() => {
    const values = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => values.set(key, value),
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  // The paths are the server's (tests/unit/test_checkout_layouts.py): the editor
  // opens the block they point at.
  it("refuse a view of another screen at the server's path", () => {
    const pair: CheckoutBlock[] = [
      PAYABLE[0],
      { type: "tariffs", view: "pair" },
      ...PAYABLE.slice(2),
    ];
    expect(save({ blocks: pair })).toMatchObject({ ok: false, path: "blocks.1.view" });
    expect(
      checkoutLayoutsResponse("/admin/checkout-layouts/import", {
        method: "POST",
        body: JSON.stringify({ layout: { blocks: pair } }),
      })
    ).toMatchObject({ ok: false, path: "blocks.1.view" });
    const gift: CheckoutBlock[] = [
      { type: "compare" },
      ...PAYABLE,
      { type: "addons", view: "cards" },
    ];
    expect(save({ scenarios: { gift: { blocks: gift } } }).path).toBe(
      "scenarios.gift.blocks.6.view"
    );
    expect(save({ scenarios: { tariff_change: { blocks: pair } } }).ok).toBe(true);
  });

  it("refuse unknown windows and backdrops", () => {
    const broken = (value: object) => save(value as Partial<CheckoutLayout>).path;
    expect(broken({ window: { phone: "wide", desktop: "wide" } })).toBe("layout.window.phone");
    expect(broken({ backdrop: "glow" })).toBe("layout.backdrop");
    expect(broken({ scenarios: { gift: { window: { phone: "wide" } } } })).toBe(
      "layout.scenarios.gift.window.phone"
    );
    expect(save({ window: { phone: "page", desktop: "wide" }, backdrop: "tariff" }).ok).toBe(true);
  });

  it("keep a template saved before backdrops dark, and a copy as its built-in is", () => {
    const { backdrop: _backdrop, ...whole } = builtinCheckoutLayout("showcase")!;
    const request = (layout: object, path = COPY, method = "PUT") =>
      (checkoutLayoutsResponse(path, { method, body: JSON.stringify({ layout }) }) as Answer).item!
        .layout.backdrop;
    const old = { ...whole, based_on: "showcase" };
    expect(request(old)).toBe("none");
    expect(request(old, "/admin/checkout-layouts/import", "POST")).toBe("none");
    // What a draft leaves out comes from its base, the light too.
    const { flow: _flow, ...partial } = old;
    expect(request(partial)).toBe("tariff");
    expect(request({ name: { ru: "Имя" } })).toBe("tariff");
    expect(request({ based_on: "compact", density: "regular" })).toBe("none");
  });

  it("base a copy of a copy on the built-in of both", () => {
    const copy = (key: string) =>
      checkoutLayoutsResponse("/admin/checkout-layouts", {
        method: "POST",
        body: JSON.stringify({ based_on: key, name: { en: "Copy" } }),
      }) as { item: { key: string; based_on: string; layout: CheckoutLayout } };
    const first = copy("showcase").item;
    const second = copy(first.key).item;
    expect([first.based_on, second.based_on]).toEqual(["showcase", "showcase"]);
    expect(second.layout.backdrop).toBe("tariff");
    // It saves on after the one it was made from is gone.
    checkoutLayoutsResponse(`/admin/checkout-layouts/${first.key}`, { method: "DELETE" });
    const saved = checkoutLayoutsResponse(`/admin/checkout-layouts/${second.key}`, {
      method: "PUT",
      body: JSON.stringify({ layout: second.layout }),
    }) as Answer;
    expect(saved.ok).toBe(true);
  });

  it("add the blocks of one screen to lists without them", () => {
    const { item } = save({
      scenarios: {
        gift: { blocks: PAYABLE },
        balance_topup: { blocks: [PAYABLE[0], PAYABLE[3], PAYABLE[4]] },
        tariff_change: { blocks: [PAYABLE[0], PAYABLE[1], PAYABLE[3], PAYABLE[4]] },
        renewal: { blocks: PAYABLE },
      },
    });
    const types = (screen: "gift" | "balance_topup" | "tariff_change" | "renewal") =>
      item!.layout.scenarios[screen]!.blocks!.map((block) => block.type);
    expect(types("gift")).toEqual([
      "header",
      "tariffs",
      "periods",
      "delivery",
      "methods",
      "summary",
    ]);
    expect(types("balance_topup")).toEqual(["header", "amount", "methods", "summary"]);
    expect(types("tariff_change")).toEqual([
      "header",
      "tariffs",
      "compare",
      "strategy",
      "methods",
      "summary",
    ]);
    expect(types("renewal")).toEqual(PAYABLE.map((block) => block.type));
  });

  it("still ask for the blocks a screen cannot be paid without", () => {
    expect(save({ blocks: PAYABLE.slice(1) }).path).toBe("blocks");
    expect(save({ scenarios: { balance_topup: { blocks: [{ type: "amount" }] } } }).path).toBe(
      "scenarios.balance_topup.blocks"
    );
  });
});
