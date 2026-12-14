import { describe, expect, it } from "vitest";
import { builtinCheckoutLayout } from "./builtins.js";
import { demoCheckoutLayout, demoCheckoutPlans } from "./demoData.js";
import {
  CHECKOUT_BLOCK_VIEWS,
  CHECKOUT_SCENARIO_BLOCKS,
  CHECKOUT_SCENARIO_FLOWS,
  CHECKOUT_SCENARIOS,
  defaultCheckoutLayout,
} from "./layout.js";
import {
  bestPerMonthIndex,
  checkoutBlockViews,
  checkoutSteps,
  isClassicCheckoutLayout,
  isFreePlan,
  isTrafficPlan,
  localizedText,
  normalizeCheckoutLayout,
  periodBadgeIndex,
  periodMonths,
  periodSavingPercent,
  preselectIndex,
  requiredBlocksFor,
  resolveCheckoutScenario,
  rollsValues,
  withNeededBlocks,
} from "./resolve.js";
import { checkoutLayoutFromConfig } from "./configLayout.js";

const plans = [
  { months: 1, price: 190 },
  { months: 3, price: 550 },
  { months: 6, price: 990 },
  { months: 12, price: 1790 },
];

describe("normalizeCheckoutLayout", () => {
  it("returns null for anything but an object", () => {
    expect(normalizeCheckoutLayout(null)).toBeNull();
    expect(normalizeCheckoutLayout("showcase")).toBeNull();
    expect(normalizeCheckoutLayout([])).toBeNull();
  });

  it("falls back to defaults for unknown values", () => {
    const layout = normalizeCheckoutLayout({
      key: "x",
      window: { phone: "popup", desktop: "page" },
      flow: "wizard",
      motion: "bouncy",
      density: 3,
      typography: { title: "xxl", price: "l" },
      blocks: [
        { type: "periods", view: "wheel" },
        { type: "confetti" },
        { type: "tariffs", view: "carousel", show: ["image", "rainbow"], image_overflow: 1 },
        "nope",
      ],
    })!;
    expect(layout.window).toEqual({ phone: "center", desktop: "page" });
    expect(layout.flow).toBe("single");
    expect(layout.motion).toBe("smooth");
    expect(layout.density).toBe("regular");
    expect(layout.typography).toEqual({
      title: "m",
      price: "l",
      card_align: "start",
      title_font: "theme",
    });
    expect(layout.blocks).toEqual([
      { type: "periods", view: "tiles" },
      { type: "tariffs", view: "carousel", show: ["image"] },
    ]);
  });

  it("keeps only safe tariff appearance values", () => {
    const layout = normalizeCheckoutLayout({
      tariffs: {
        a: { image: "javascript:alert(1)", accent: "red", corner: "ABC", label: { ru: " Хит " } },
        b: { image: "/api/checkout-layouts/assets/ab.webp", accent: "#19E68C" },
      },
    })!;
    expect(layout.tariffs.a).toEqual({ corner: "AB", label: { ru: "Хит" } });
    expect(layout.tariffs.b).toEqual({
      image: "/api/checkout-layouts/assets/ab.webp",
      accent: "#19e68c",
    });
  });

  it("reads the window, the light and the block options, and ignores garbage in them", () => {
    const layout = normalizeCheckoutLayout({
      window: { phone: "wide", desktop: "wide" },
      backdrop: "tariff",
      blocks: [
        { type: "tariffs", figures: true, current: "card", ribbon: true, result: true },
        { type: "addons", view: "stepper", result: true, figures: true },
      ],
      scenarios: {
        renewal: { window: { phone: "wide", desktop: "wide" }, backdrop: "glow" },
        gift: { backdrop: "none", blocks: [{ type: "tariffs", figures: 1, current: "full" }] },
      },
    })!;
    // A phone has no room for two columns.
    expect(layout.window).toEqual({ phone: "center", desktop: "wide" });
    expect(layout.backdrop).toBe("tariff");
    expect(layout.blocks).toEqual([
      { type: "tariffs", view: "carousel", figures: true, current: "card", ribbon: true },
      { type: "addons", view: "stepper", result: true },
    ]);
    expect(layout.scenarios.renewal).toEqual({
      window: { phone: "center", desktop: "wide" },
      backdrop: "none",
    });
    expect(layout.scenarios.gift?.blocks).toEqual([
      { type: "tariffs", view: "carousel", current: "none" },
    ]);
    // Templates saved before backdrops had no light.
    expect(normalizeCheckoutLayout({})!.backdrop).toBe("none");
    expect(normalizeCheckoutLayout({ backdrop: true })!.backdrop).toBe("none");
  });

  it("uses default blocks when the list is empty", () => {
    expect(normalizeCheckoutLayout({ blocks: [] })!.blocks).toEqual(defaultCheckoutLayout().blocks);
  });
});

describe("classic", () => {
  it("treats null and the classic key as the legacy window", () => {
    expect(isClassicCheckoutLayout(null)).toBe(true);
    expect(isClassicCheckoutLayout(builtinCheckoutLayout("classic"))).toBe(true);
    expect(isClassicCheckoutLayout(builtinCheckoutLayout("steps"))).toBe(false);
  });

  it("reads the config key", () => {
    expect(checkoutLayoutFromConfig({})).toBeNull();
    expect(checkoutLayoutFromConfig({ checkoutLayout: null })).toBeNull();
    expect(checkoutLayoutFromConfig({ checkoutLayout: { key: "classic" } })).toBeNull();
    expect(checkoutLayoutFromConfig({ checkoutLayout: { key: "showcase" } })?.key).toBe("showcase");
  });
});

describe("resolveCheckoutScenario", () => {
  it("keeps required blocks even when hidden or missing", () => {
    const layout = normalizeCheckoutLayout({
      blocks: [{ type: "promo", view: "row" }],
      scenarios: { renewal: { hide: ["tariffs", "promo", "methods"] } },
    })!;
    const types = resolveCheckoutScenario(layout, "renewal").blocks.map((block) => block.type);
    expect(types).toEqual(["header", "tariffs", "periods", "methods", "summary"]);
  });

  it("adds strategy only to tariff change and drops it elsewhere", () => {
    const layout = normalizeCheckoutLayout({
      blocks: [{ type: "header" }, { type: "strategy" }, { type: "methods" }],
    })!;
    expect(
      resolveCheckoutScenario(layout, "first_purchase").blocks.map((block) => block.type)
    ).not.toContain("strategy");
    expect(
      resolveCheckoutScenario(layout, "tariff_change").blocks.map((block) => block.type)
    ).toEqual(["header", "tariffs", "strategy", "methods", "summary"]);
  });

  it("applies scenario window, flow and block overrides", () => {
    const showcase = builtinCheckoutLayout("showcase")!;
    const change = resolveCheckoutScenario(showcase, "tariff_change");
    // A screen keeps only the blocks it can draw: the change has no periods.
    expect(change.blocks.map((block) => block.type)).toEqual([
      "header",
      "tariffs",
      "compare",
      "strategy",
      "methods",
      "summary",
    ]);
    const layout = { ...showcase, scenarios: { renewal: { window: { phone: "sheet" as const } } } };
    expect(resolveCheckoutScenario(layout, "renewal").window).toEqual({
      phone: "sheet",
      desktop: "wide",
    });
  });

  it("lights each screen as it says and keeps two columns off a balance top-up", () => {
    const layout = normalizeCheckoutLayout({
      window: { phone: "page", desktop: "wide" },
      backdrop: "tariff",
      scenarios: {
        gift: { backdrop: "none", window: { desktop: "page" } },
        balance_topup: { window: { desktop: "wide" } },
      },
    })!;
    for (const scenario of CHECKOUT_SCENARIOS) {
      const { window, backdrop } = resolveCheckoutScenario(layout, scenario);
      expect(backdrop).toBe(scenario === "gift" ? "none" : "tariff");
      const desktop = { gift: "page", balance_topup: "center" }[scenario as string] || "wide";
      expect(window).toEqual({ phone: "page", desktop });
    }
    // Following the template, a top-up is centred too.
    const plain = { ...layout, scenarios: {} };
    expect(resolveCheckoutScenario(plain, "balance_topup").window.desktop).toBe("center");
  });

  it("draws a view of one screen only there", () => {
    expect(checkoutBlockViews("tariffs", "tariff_change")).toEqual(CHECKOUT_BLOCK_VIEWS.tariffs);
    expect(checkoutBlockViews("tariffs", "renewal")).not.toContain("pair");
    expect(checkoutBlockViews("addons", "addon")).toContain("cards");
    expect(checkoutBlockViews("addons", "gift")).not.toContain("cards");
    const blocks = [
      { type: "header" },
      { type: "tariffs", view: "pair" },
      { type: "addons", view: "cards" },
      { type: "methods" },
    ];
    const view = (raw: unknown, scenario: (typeof CHECKOUT_SCENARIOS)[number], type: string) =>
      resolveCheckoutScenario(normalizeCheckoutLayout(raw)!, scenario).blocks.find(
        (block) => block.type === type
      )?.view;
    // Purchase's list cannot hold them, so neither can the screens that follow it.
    for (const scenario of ["first_purchase", "renewal", "tariff_change", "gift"] as const) {
      expect(view({ blocks }, scenario, "tariffs")).toBe("carousel");
    }
    expect(view({ blocks }, "addon", "addons")).toBe("sliders");
    const own = { scenarios: { tariff_change: { blocks }, addon: { blocks }, gift: { blocks } } };
    expect(view(own, "tariff_change", "tariffs")).toBe("pair");
    expect(view(own, "addon", "addons")).toBe("cards");
    expect(view(own, "gift", "tariffs")).toBe("carousel");
    expect(view(own, "gift", "addons")).toBe("sliders");
  });

  it("gives each screen its own look and haptics", () => {
    const showcase = builtinCheckoutLayout("showcase")!;
    const layout = {
      ...showcase,
      haptics: "light" as const,
      scenarios: {
        renewal: { typography: { price: "l" as const }, density: "compact" as const },
        tariff_change: { haptics: "off" as const, motion: "none" as const },
      },
    };
    const renewal = resolveCheckoutScenario(layout, "renewal");
    expect(renewal.typography).toEqual({ ...showcase.typography, price: "l" });
    expect(renewal.density).toBe("compact");
    expect(renewal.haptics).toBe("light");
    const change = resolveCheckoutScenario(layout, "tariff_change");
    expect(change.haptics).toBe("off");
    expect(change.motion).toBe("none");
    expect(change.typography).toEqual(showcase.typography);
  });

  it("rolls digits unless the screen or its motion says no", () => {
    const layout = normalizeCheckoutLayout({
      animate_values: "yes",
      scenarios: {
        renewal: { animate_values: false },
        gift: { motion: "none", animate_values: true },
      },
    })!;
    // Templates saved before the field existed (or with garbage in it) keep rolling them.
    expect(layout.animate_values).toBe(true);
    expect(rollsValues(resolveCheckoutScenario(layout, "first_purchase"))).toBe(true);
    expect(rollsValues(resolveCheckoutScenario(layout, "renewal"))).toBe(false);
    expect(rollsValues(resolveCheckoutScenario(layout, "gift"))).toBe(false);
    const still = { ...layout, animate_values: false };
    expect(rollsValues(resolveCheckoutScenario(still, "balance_topup"))).toBe(false);
    // The choice outlives "no motion" and comes back with it.
    expect(resolveCheckoutScenario(layout, "gift").animate_values).toBe(true);
  });

  it("never draws two pay buttons", () => {
    const layout = normalizeCheckoutLayout({
      blocks: [{ type: "summary" }, { type: "summary", view: "sticky" }],
    })!;
    const summaries = resolveCheckoutScenario(layout, "first_purchase").blocks.filter(
      (block) => block.type === "summary"
    );
    expect(summaries).toHaveLength(1);
  });

  it("gives an add-on purchase its add-ons and a gift its tariff and period", () => {
    // "steps" has no add-on block: an add-on window would have nothing to buy.
    const steps = builtinCheckoutLayout("steps")!;
    const addon = resolveCheckoutScenario(steps, "addon").blocks.map((block) => block.type);
    expect(addon).toContain("addons");
    expect(addon.indexOf("addons")).toBeLessThan(addon.indexOf("methods"));
    const gift = resolveCheckoutScenario(
      normalizeCheckoutLayout({ blocks: [{ type: "methods" }, { type: "summary" }] })!,
      "gift"
    ).blocks.map((block) => block.type);
    expect(gift).toEqual(["header", "tariffs", "periods", "delivery", "methods", "summary"]);
  });
});

describe("blocks of one screen", () => {
  const resolve = (raw: unknown, scenario: (typeof CHECKOUT_SCENARIOS)[number]) =>
    resolveCheckoutScenario(normalizeCheckoutLayout(raw)!, scenario).blocks.map(
      (block) => `${block.type}:${block.view}`
    );
  const purchase = [
    { type: "header" },
    { type: "tariffs", view: "tabs" },
    { type: "periods", view: "switch" },
    { type: "promo", view: "row" },
    { type: "methods", view: "row" },
    { type: "summary", view: "sticky" },
  ];

  it("come to screens that follow purchase, at the places the pieces had", () => {
    expect(resolve({ blocks: purchase }, "gift")).toEqual([
      "header:bar",
      "tariffs:tabs",
      "periods:switch",
      "delivery:row",
      "promo:row",
      "methods:row",
      "summary:sticky",
    ]);
    expect(resolve({ blocks: purchase }, "balance_topup")).toEqual([
      "header:bar",
      "amount:field",
      "methods:row",
      "summary:sticky",
    ]);
    expect(resolve({ blocks: purchase }, "tariff_change")).toEqual([
      "header:bar",
      "tariffs:tabs",
      "compare:table",
      "strategy:cards",
      "methods:row",
      "summary:sticky",
    ]);
    for (const scenario of ["first_purchase", "renewal", "addon"] as const) {
      expect(resolve({ blocks: purchase }, scenario).join()).not.toMatch(/amount|delivery|compare/);
    }
  });

  it("come to a screen's own list saved without them and cannot be hidden", () => {
    const scenarios = {
      gift: {
        hide: ["delivery", "promo"],
        blocks: [
          { type: "tariffs" },
          { type: "periods" },
          { type: "text", text: { en: "Hi" } },
          { type: "promo" },
          { type: "methods" },
        ],
      },
      balance_topup: {
        hide: ["amount"],
        blocks: [{ type: "text", text: { en: "Hi" } }, { type: "methods" }],
      },
      tariff_change: { blocks: [{ type: "tariffs" }, { type: "summary" }] },
    };
    expect(resolve({ scenarios }, "gift")).toEqual([
      "header:bar",
      "tariffs:carousel",
      "periods:tiles",
      "text:plain",
      "delivery:row",
      "methods:select",
      "summary:inline",
    ]);
    expect(resolve({ scenarios }, "balance_topup")).toEqual([
      "header:bar",
      "amount:field",
      "text:plain",
      "methods:select",
      "summary:inline",
    ]);
    expect(resolve({ scenarios }, "tariff_change")).toEqual([
      "header:bar",
      "tariffs:carousel",
      "compare:table",
      "strategy:cards",
      "methods:select",
      "summary:inline",
    ]);
  });

  it("stay where the template puts them, once, and off purchase itself", () => {
    const blocks = [
      { type: "header" },
      { type: "delivery", view: "tiles" },
      { type: "tariffs" },
      { type: "periods" },
      { type: "methods" },
      { type: "amount", view: "hero" },
      { type: "amount" },
      { type: "summary" },
    ];
    expect(resolve({ blocks }, "gift").slice(0, 3)).toEqual([
      "header:bar",
      "delivery:tiles",
      "tariffs:carousel",
    ]);
    expect(resolve({ blocks }, "balance_topup")).toEqual([
      "header:bar",
      "methods:select",
      "amount:hero",
      "summary:inline",
    ]);
    expect(resolve({ blocks }, "first_purchase")).toEqual([
      "header:bar",
      "tariffs:carousel",
      "periods:tiles",
      "methods:select",
      "summary:inline",
    ]);
  });
});

describe("what each screen can show", () => {
  it("lets the owner place every block a screen needs", () => {
    // A required block the editor does not offer would be added back at a
    // place the owner never chose.
    for (const scenario of CHECKOUT_SCENARIOS) {
      for (const type of requiredBlocksFor(scenario)) {
        expect(CHECKOUT_SCENARIO_BLOCKS[scenario]).toContain(type);
      }
    }
  });

  it("keeps the renewal tariff and the gift add-ons where the owner put them", () => {
    const layout = normalizeCheckoutLayout({
      blocks: [
        { type: "header" },
        { type: "periods" },
        { type: "addons", view: "stepper" },
        { type: "methods" },
        { type: "tariffs", view: "tabs" },
        { type: "summary" },
      ],
    })!;
    expect(resolveCheckoutScenario(layout, "renewal").blocks.map((block) => block.type)).toEqual([
      "header",
      "periods",
      "addons",
      "methods",
      "tariffs",
      "summary",
    ]);
    expect(resolveCheckoutScenario(layout, "gift").blocks.map((block) => block.type)).toContain(
      "addons"
    );
  });

  it("uses only the flows a screen supports", () => {
    const layout = normalizeCheckoutLayout({ flow: "steps", scenarios: {} })!;
    expect(CHECKOUT_SCENARIO_FLOWS.balance_topup).toEqual(["single"]);
    expect(resolveCheckoutScenario(layout, "balance_topup").flow).toBe("single");
    for (const scenario of CHECKOUT_SCENARIOS) {
      expect(CHECKOUT_SCENARIO_FLOWS[scenario][0]).toBe("single");
      if (scenario !== "balance_topup") {
        expect(resolveCheckoutScenario(layout, scenario).flow).toBe("steps");
      }
    }
    const own = normalizeCheckoutLayout({ scenarios: { addon: { flow: "steps" } } })!;
    expect(resolveCheckoutScenario(own, "addon").flow).toBe("steps");
    expect(resolveCheckoutScenario(own, "first_purchase").flow).toBe("single");
  });
});

describe("periods", () => {
  it("finds the lowest price per month", () => {
    expect(bestPerMonthIndex(plans)).toBe(3);
    expect(periodBadgeIndex(plans, "auto")).toBe(3);
    expect(periodBadgeIndex(plans, "none")).toBe(-1);
    expect(periodBadgeIndex(plans, 6)).toBe(2);
    expect(periodBadgeIndex([plans[0]], "auto")).toBe(-1);
    // Counted per 30 days, like the price shown under each period.
    expect(periodSavingPercent(plans, 3)).toBe(23);
  });

  it("does not mark anything when every period costs the same per month", () => {
    expect(
      periodBadgeIndex(
        [
          { months: 1, price: 100 },
          { months: 3, price: 300 },
        ],
        "auto"
      )
    ).toBe(-1);
  });

  it("preselects by rule", () => {
    const shuffled = [plans[2], plans[0], plans[3], plans[1]];
    expect(preselectIndex(shuffled, "shortest")).toBe(1);
    expect(preselectIndex(shuffled, "longest")).toBe(2);
    expect(preselectIndex(shuffled, "best_per_month")).toBe(2);
    expect(preselectIndex(shuffled, "last_paid", (plan) => plan.months === 6)).toBe(0);
    // Nothing paid yet: the first period in the owner's order.
    expect(preselectIndex(shuffled, "last_paid")).toBe(0);
    expect(preselectIndex([], "shortest")).toBe(-1);
  });

  it("reads traffic packages as gigabytes, not months", () => {
    // The server repeats the gigabytes in `months`.
    const packages = [
      { sale_mode: "traffic_package", months: 50, traffic_gb: 50, price: 250 },
      { sale_mode: "traffic_package", months: 200, traffic_gb: 200, price: 400 },
    ];
    expect(packages.map(isTrafficPlan)).toEqual([true, true]);
    expect(periodMonths(packages[0])).toBe(0);
    expect(periodBadgeIndex(packages, "auto")).toBe(1);
    expect(periodSavingPercent(packages, 1)).toBe(60);
    expect(periodBadgeIndex(packages, 50)).toBe(-1);
    expect(preselectIndex(packages, "longest")).toBe(1);
    expect(isTrafficPlan({ sale_mode: "subscription", billing_model: "period" })).toBe(false);
  });

  it("does not take a Stars-only plan for a free or the cheapest one", () => {
    const starsOnly = { months: 12, price: 0, stars_price: 900 };
    expect(isFreePlan(starsOnly)).toBe(false);
    expect(isFreePlan({ months: 1, price: 0 })).toBe(true);
    const mixed = [{ months: 1, price: 200 }, { months: 3, price: 450 }, starsOnly];
    expect(bestPerMonthIndex(mixed)).toBe(1);
    expect(
      periodBadgeIndex(
        [
          { months: 1, price: 0, stars_price: 100 },
          { months: 3, price: 0, stars_price: 210 },
        ],
        "auto"
      )
    ).toBe(1);
  });

  it("counts day-based plans in months", () => {
    expect(
      preselectIndex(
        [
          { duration_days: 90, price: 1 },
          { duration_days: 7, price: 1 },
        ],
        "shortest"
      )
    ).toBe(1);
  });
});

describe("checkoutSteps", () => {
  const blocks = resolveCheckoutScenario(builtinCheckoutLayout("steps")!, "first_purchase").blocks;

  it("splits tariff, period and payment", () => {
    const steps = checkoutSteps(blocks, { tariffs: 3, periods: 4, addons: false }, true);
    expect(steps.map((step) => step.id)).toEqual(["tariff", "period", "payment"]);
    expect(steps[2].blocks.map((block) => block.type)).toEqual([
      "promo",
      "balance",
      "methods",
      "summary",
    ]);
  });

  it("skips single choices", () => {
    expect(
      checkoutSteps(blocks, { tariffs: 1, periods: 1, addons: false }, true).map((s) => s.id)
    ).toEqual(["payment"]);
    expect(
      checkoutSteps(blocks, { tariffs: 1, periods: 1, addons: true }, true).map((s) => s.id)
    ).toEqual(["period", "payment"]);
    expect(
      checkoutSteps(blocks, { tariffs: 1, periods: 1, addons: false }, false).map((s) => s.id)
    ).toEqual(["tariff", "period", "payment"]);
  });

  it("keeps a skipped period on the payment step, where it is named", () => {
    const steps = checkoutSteps(blocks, { tariffs: 2, periods: 1, addons: false }, true);
    expect(steps.map((step) => step.id)).toEqual(["tariff", "payment"]);
    expect(steps[1].blocks.map((block) => block.type)).toContain("periods");
  });

  it("moves text with the next block", () => {
    const layout = normalizeCheckoutLayout({
      blocks: [
        { type: "tariffs" },
        { type: "text", text: { en: "Hi" } },
        { type: "periods" },
        { type: "divider" },
      ],
    })!;
    const steps = checkoutSteps(
      resolveCheckoutScenario(layout, "first_purchase").blocks,
      { tariffs: 2, periods: 2, addons: false },
      true
    );
    expect(steps[1].blocks.map((block) => block.type)).toEqual(["text", "periods"]);
    expect(steps[2].blocks[0].type).toBe("divider");
  });

  it("chooses a gift's delivery on the payment step", () => {
    const gift = resolveCheckoutScenario(builtinCheckoutLayout("steps")!, "gift").blocks;
    const steps = checkoutSteps(gift, { tariffs: 3, periods: 4, addons: true }, true);
    expect(steps.map((step) => step.blocks.map((block) => block.type))).toEqual([
      ["tariffs"],
      ["limits", "periods", "addons"],
      ["delivery", "promo", "balance", "methods", "summary"],
    ]);
    // The showcase asks for it before the add-ons: they keep their own step.
    const showcase = resolveCheckoutScenario(builtinCheckoutLayout("showcase")!, "gift").blocks;
    const shown = checkoutSteps(showcase, { tariffs: 3, periods: 4, addons: true }, true);
    expect(shown[1].blocks.map((block) => block.type)).toEqual(["limits", "periods", "addons"]);
    expect(shown[2].blocks[0].type).toBe("delivery");
  });
});

describe("withNeededBlocks", () => {
  const needed = [
    { type: "addons" as const, view: "stepper" },
    { type: "promo" as const, view: "row" },
  ];

  it("adds charged add-ons and a promo code a template left out", () => {
    const layout = normalizeCheckoutLayout({
      blocks: [{ type: "tariffs" }, { type: "periods" }, { type: "methods" }, { type: "summary" }],
    })!;
    const resolved = resolveCheckoutScenario(layout, "renewal");
    const shown = withNeededBlocks(resolved, needed);
    expect(shown.blocks.map((block) => block.type)).toEqual([
      "header",
      "tariffs",
      "periods",
      "addons",
      "promo",
      "methods",
      "summary",
    ]);
    expect(new Set(shown.blocks.map((block) => block.id)).size).toBe(shown.blocks.length);
    // In steps the limit is shown before paying, without a step of its own.
    const steps = checkoutSteps(shown.blocks, { tariffs: 1, periods: 1, addons: false }, true);
    expect(steps.map((step) => step.id)).toEqual(["payment"]);
    expect(steps[0].blocks.map((block) => block.type)).toContain("addons");
  });

  it("shows a hidden promo block and leaves visible ones as they are", () => {
    const layout = normalizeCheckoutLayout({
      blocks: [
        { type: "addons", view: "sliders" },
        { type: "methods" },
        { type: "promo", view: "hidden" },
        { type: "summary" },
      ],
    })!;
    const shown = withNeededBlocks(resolveCheckoutScenario(layout, "first_purchase"), needed);
    const view = (type: string) => shown.blocks.filter((b) => b.type === type).map((b) => b.view);
    expect(view("addons")).toEqual(["sliders"]);
    expect(view("promo")).toEqual(["row"]);
  });

  it("changes nothing when nothing is needed", () => {
    const resolved = resolveCheckoutScenario(builtinCheckoutLayout("compact")!, "renewal");
    expect(withNeededBlocks(resolved, [])).toBe(resolved);
    expect(withNeededBlocks(resolved, needed)).toBe(resolved);
  });

  it("puts a gift's charged add-ons and promo code after its delivery", () => {
    const layout = normalizeCheckoutLayout({
      blocks: [{ type: "tariffs" }, { type: "periods" }, { type: "methods" }, { type: "summary" }],
    })!;
    const shown = withNeededBlocks(resolveCheckoutScenario(layout, "gift"), [
      { type: "addons", view: "stepper" },
      { type: "promo", view: "row" },
    ]);
    expect(shown.blocks.map((block) => block.type)).toEqual([
      "header",
      "tariffs",
      "periods",
      "delivery",
      "addons",
      "promo",
      "methods",
      "summary",
    ]);
  });
});

describe("demo", () => {
  it("has four tariffs with art and accents", () => {
    const layout = demoCheckoutLayout("showcase")!;
    expect(Object.keys(layout.tariffs)).toEqual(["trial", "base", "standard", "premium"]);
    expect(normalizeCheckoutLayout(layout)!.tariffs.standard.image).toMatch(
      /^data:image\/svg\+xml/
    );
    expect(new Set(demoCheckoutPlans().map((plan) => plan.tariff_key)).size).toBe(4);
  });

  it("takes the language codes the server keeps", () => {
    const layout = normalizeCheckoutLayout({
      name: { pt_BR: "a", "zh-Hans-CN": "b", ru: "c", r: "d", "1a": "e", "ru-": "f" },
    });
    expect(layout?.name).toEqual({ "pt-br": "a", "zh-hans-cn": "b", ru: "c" });
  });

  it("localizes with fallbacks", () => {
    expect(localizedText({ ru: "Хит", en: "Hit" }, "en-US")).toBe("Hit");
    expect(localizedText({ ru: "Хит" }, "de")).toBe("Хит");
    expect(localizedText({ en: "Hit", "pt-br": "Popular" }, "pt-BR")).toBe("Popular");
    expect(localizedText(undefined, "ru")).toBe("");
  });
});

describe("tariff pictures", () => {
  it("lists each picture once", async () => {
    const { checkoutImageUrls } = await import("./configLayout.js");
    const layout = demoCheckoutLayout("showcase")!;
    expect(checkoutImageUrls(layout)).toHaveLength(4);
    expect(checkoutImageUrls(null)).toEqual([]);
  });

  it("knows whether a window of the template needs the serif font", async () => {
    const { layoutFonts } = await import("./configLayout.js");
    const showcase = demoCheckoutLayout("showcase")!;
    expect(layoutFonts(null)).toEqual([]);
    expect(layoutFonts(showcase)).toEqual([]);
    expect(layoutFonts(demoCheckoutLayout("poster"))).toEqual(["serif"]);
    expect(layoutFonts(demoCheckoutLayout("prism"))).toEqual(["grotesque"]);
    const gift = { ...showcase.scenarios.gift, typography: { title_font: "serif" as const } };
    expect(layoutFonts({ ...showcase, scenarios: { ...showcase.scenarios, gift } })).toEqual([
      "serif",
    ]);
  });
});

describe("built-ins from the server", () => {
  it("compare and choose the transition before paying in every tariff change", () => {
    for (const key of ["classic", "steps", "compact", "showcase"]) {
      const types = resolveCheckoutScenario(
        builtinCheckoutLayout(key)!,
        "tariff_change"
      ).blocks.map((block) => block.type);
      expect(types.indexOf("compare")).toBeGreaterThan(0);
      expect(types.indexOf("strategy")).toBe(types.indexOf("compare") + 1);
      expect(types.indexOf("methods")).toBeGreaterThan(types.indexOf("strategy"));
    }
  });
});

describe("end date", () => {
  it("has none for traffic and free plans, but one for Stars-only plans", async () => {
    const { checkoutEndDateText } = await import("./endDate.js");
    const quote = { end_date: "2037-06-20T00:00:00Z" };
    expect(
      checkoutEndDateText(
        { sale_mode: "traffic_package", months: 50, traffic_gb: 50, price: 250 },
        null
      )
    ).toBe("");
    expect(checkoutEndDateText({ months: 1, price: 0 }, null, quote)).toBe("");
    expect(checkoutEndDateText({ months: 1, price: 0, stars_price: 100 }, null, quote)).toBe(
      "20.06.2037"
    );
  });

  it("starts from the payment when the store drops the trial's remaining days", async () => {
    const { checkoutEndDate } = await import("./endDate.js");
    const now = new Date("2026-12-11T10:00:00Z");
    const trial = { active: true, provider: "trial", end_date: "2026-12-14T10:00:00Z" };
    const end = (strategy: string) =>
      checkoutEndDate(
        { duration_days: 30 },
        { ...trial, trial_days_strategy: strategy },
        now
      )?.toISOString();
    expect(end("start_from_payment")).toBe("2027-01-10T10:00:00.000Z");
    expect(end("add_remaining")).toBe("2027-01-13T10:00:00.000Z");
  });

  it("extends an active subscription from its current end, like the server", async () => {
    const { checkoutEndDate, checkoutEndDateText, currentEndDateText } =
      await import("./endDate.js");
    const now = new Date("2026-12-11T10:00:00Z");
    const active = { active: true, end_date: "2037-05-15T16:49:25Z" };
    expect(checkoutEndDate({ months: 1 }, active, now)?.toISOString()).toBe(
      "2037-06-14T16:49:25.000Z"
    );
    expect(checkoutEndDate({ duration_days: 7 }, null, now)?.toISOString()).toBe(
      "2026-12-18T10:00:00.000Z"
    );
    expect(
      checkoutEndDate(
        { months: 1 },
        { active: true, end_date_text: "01.01.2020" },
        now
      )?.toISOString()
    ).toBe("2027-01-10T10:00:00.000Z");
    expect(checkoutEndDateText({ months: 1 }, active, { end_date: "2037-06-20T00:00:00Z" })).toBe(
      "20.06.2037"
    );
    expect(currentEndDateText({ active: true, end_date_text: "15.05.2037 16:49" })).toBe(
      "15.05.2037"
    );
    expect(currentEndDateText({ active: false, end_date: "2037-05-15T16:49:25Z" })).toBe("");
  });
});
