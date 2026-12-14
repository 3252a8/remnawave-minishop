import {
  CHECKOUT_SCENARIOS,
  defaultCheckoutLayout,
  type CheckoutBlock,
  type CheckoutScenario,
} from "$lib/checkout/layout";
import { builtinCheckoutLayout } from "$lib/checkout/builtins";
import { resolveCheckoutScenario } from "$lib/checkout/resolve";
import { describe, expect, it } from "vitest";

import {
  badgeMonthChoices,
  badgeNeverShown,
  blockLook,
  blockView,
  cardFactChoices,
  cardFacts,
  newBlock,
  offersAddonResult,
  offersAddonsExpanded,
  offersCardAlign,
  offersCurrentTariff,
  offersFigures,
  offersRibbon,
  pictureChoices,
  tariffPicture,
  withTariffPicture,
  setBlockView,
  showsCurrentTariff,
  soldPeriodMonths,
  toggleCardFact,
  tryBlockView,
  updateBlock,
  type KeptMark,
} from "./checkoutLayoutEditorBlocks";

const layout = defaultCheckoutLayout;
const types = (value: readonly CheckoutBlock[]) => value.map((block) => block.type);

describe("block views", () => {
  it("takes the mark away with the view that brought it", () => {
    const visit = (badge: CheckoutBlock["badge"], ...views: string[]) =>
      views.reduce<{ blocks: CheckoutBlock[]; kept: KeptMark | null }>(
        ({ blocks, kept }, view) => tryBlockView(blocks, 0, view, "first_purchase", kept),
        { blocks: [{ type: "periods", view: "tiles", badge }], kept: null }
      );
    expect(visit("none", "featured").blocks[0].badge).toBe("auto");
    expect(visit("none", "featured", "list").blocks[0]).toMatchObject({
      view: "list",
      badge: "none",
    });
    expect(visit(undefined, "featured", "tiles").blocks).toEqual([
      { type: "periods", view: "tiles" },
    ]);
    // A mark that was there stays, and so does one the owner chose on the way.
    expect(visit(6, "featured", "list").blocks[0].badge).toBe(6);
    expect(visit("auto", "featured", "list").blocks[0].badge).toBe("auto");
    const featured = visit("none", "featured");
    const chosen = updateBlock(featured.blocks, 0, { badge: 12 });
    const left = tryBlockView(chosen, 0, "list", "first_purchase", featured.kept);
    expect(left).toMatchObject({ blocks: [{ view: "list", badge: 12 }], kept: null });
  });

  it("accepts only views the block supports and falls back to the default", () => {
    const base = layout().blocks;
    const tariffs = types(base).indexOf("tariffs");
    expect(setBlockView(base, tariffs, "carousel", "first_purchase")[tariffs].view).toBe(
      "carousel"
    );
    expect(setBlockView(base, tariffs, "slider", "first_purchase")).toBe(base);
    expect(blockView({ type: "periods", view: "wheel" }, "first_purchase")).toBe("tiles");
  });

  it("keeps views of one screen on that screen", () => {
    const tariffs: CheckoutBlock[] = [{ type: "tariffs", view: "list" }];
    expect(setBlockView(tariffs, 0, "pair", "tariff_change")[0].view).toBe("pair");
    expect(setBlockView(tariffs, 0, "pair", "gift")).toBe(tariffs);
    expect(blockView({ type: "tariffs", view: "pair" }, "tariff_change")).toBe("pair");
    expect(blockView({ type: "tariffs", view: "pair" }, "renewal")).toBe("carousel");
    expect(blockView({ type: "addons", view: "cards" }, "addon")).toBe("cards");
    expect(blockView({ type: "addons", view: "cards" }, "gift")).toBe("sliders");
  });

  it("marks a period when the best one becomes large and leaves a chosen mark alone", () => {
    const featured = (badge?: CheckoutBlock["badge"]) =>
      setBlockView([{ type: "periods", view: "tiles", badge }], 0, "featured", "gift")[0];
    expect(featured("none")).toEqual({ type: "periods", view: "featured", badge: "auto" });
    expect(featured().badge).toBe("auto");
    expect(featured(12).badge).toBe(12);
    expect(setBlockView([featured(12)], 0, "list", "gift")[0].badge).toBe(12);
  });
});

describe("options a block offers", () => {
  it("orders card facts like the contract", () => {
    expect(toggleCardFact(["from_price"], "image")).toEqual(["image", "from_price"]);
    expect(toggleCardFact(["image", "from_price"], "image")).toEqual(["from_price"]);
  });

  it("lists only the card facts a view draws on a screen", () => {
    const all = [
      "image",
      "description",
      "traffic",
      "devices",
      "premium",
      "from_price",
      "label",
      "corner",
    ];
    const facts = (view: string, screen: CheckoutScenario, more?: Partial<CheckoutBlock>) =>
      cardFactChoices({ type: "tariffs", view, ...more }, screen);
    expect(facts("carousel", "first_purchase")).toEqual(all);
    expect(facts("grid", "gift")).toEqual(all);
    expect(facts("list", "renewal")).toEqual(all);
    expect(facts("grid", "tariff_change")).toEqual(all.filter((fact) => fact !== "from_price"));
    expect(facts("tabs", "first_purchase")).toEqual(["description"]);
    expect(facts("tabs", "tariff_change")).toEqual(["description"]);
    expect(facts("pair", "tariff_change")).toEqual(all.filter((fact) => fact !== "from_price"));
    // The customer's own tariff always names its limits: only the picture is a choice.
    expect(facts("tabs", "renewal", { current: "row" })).toEqual(["image"]);
    expect(facts("carousel", "renewal", { current: "card" })).toEqual(["image"]);
    // Over a picture the words of a tariff are written there too.
    const over = (block: Partial<CheckoutBlock>, screen: CheckoutScenario) =>
      cardFactChoices({ type: "tariffs", ...block }, screen, true);
    expect(over({ view: "tabs" }, "gift")).toEqual(["description", "label", "corner"]);
    expect(over({ view: "tabs", current: "row" }, "renewal")).toEqual(["image", "label"]);
    expect(over({ view: "tabs", current: "poster" }, "renewal")).toEqual([]);
    expect(facts("tabs", "renewal", { current: "none" })).toEqual(["description"]);
    expect(facts("tabs", "gift", { current: "row" })).toEqual(["description"]);
    // A ribbon is tied where the caption would be, and only on a gift's cards.
    expect(facts("grid", "gift", { ribbon: true })).not.toContain("label");
    expect(facts("list", "gift", { ribbon: true })).toContain("label");
    expect(facts("grid", "renewal", { ribbon: true })).toContain("label");
  });

  it("offers every option only on the screens and views that draw it", () => {
    const tariffs = (view: string, show?: CheckoutBlock["show"]): CheckoutBlock => ({
      type: "tariffs",
      view,
      show,
    });
    const addons: CheckoutBlock = { type: "addons", view: "stepper" };
    const on = (offers: typeof offersRibbon, block: CheckoutBlock) =>
      CHECKOUT_SCENARIOS.filter((screen) => offers(block, screen));

    expect(on(offersCurrentTariff, tariffs("tabs"))).toEqual(["renewal"]);
    expect(on(offersCurrentTariff, addons)).toEqual([]);
    expect(on(offersRibbon, tariffs("carousel"))).toEqual(["gift"]);
    expect(on(offersRibbon, tariffs("grid"))).toEqual(["gift"]);
    expect(on(offersRibbon, tariffs("list"))).toEqual([]);
    expect(on(offersAddonResult, addons)).toEqual(["addon"]);
    expect(on(offersAddonResult, tariffs("carousel"))).toEqual([]);

    expect(offersFigures(tariffs("carousel"), "first_purchase")).toBe(true);
    expect(offersFigures(tariffs("grid", ["devices"]), "gift")).toBe(true);
    expect(offersFigures(tariffs("grid", ["image", "label"]), "gift")).toBe(false);
    expect(offersFigures(tariffs("tabs"), "first_purchase")).toBe(false);
    expect(offersFigures(tariffs("pair"), "tariff_change")).toBe(false);
    const renewed: CheckoutBlock = {
      ...tariffs("carousel", ["image", "traffic"]),
      current: "card",
    };
    expect(offersFigures(renewed, "renewal")).toBe(false);
    expect(offersFigures(renewed, "first_purchase")).toBe(true);
    expect(offersFigures({ ...renewed, current: "none" }, "renewal")).toBe(true);
  });

  it("offers centred words only where there are cards", () => {
    const on = (key: string) => {
      const template = builtinCheckoutLayout(key)!;
      return CHECKOUT_SCENARIOS.filter((screen) =>
        offersCardAlign(resolveCheckoutScenario(template, screen).blocks, screen)
      );
    };
    expect(on("showcase")).toEqual(["first_purchase", "gift"]);
    expect(on("compact")).toEqual([]);
    expect(offersCardAlign([{ type: "periods", view: "cards" }], "renewal")).toBe(true);
  });

  it("knows when a renewal shows the customer's own tariff", () => {
    const tariffs: CheckoutBlock = { type: "tariffs", view: "tabs" };
    expect(showsCurrentTariff({ ...tariffs, current: "row" }, "renewal")).toBe(true);
    expect(showsCurrentTariff({ ...tariffs, current: "row" }, "first_purchase")).toBe(false);
    expect(showsCurrentTariff({ ...tariffs, current: "none" }, "renewal")).toBe(false);
    expect(showsCurrentTariff(tariffs, "renewal")).toBe(false);
  });

  it("describes a block by what the screen shows of it", () => {
    const tariffs: CheckoutBlock = {
      type: "tariffs",
      view: "carousel",
      show: ["corner", "image", "from_price"],
      image_overflow: true,
      current: "card",
      ribbon: true,
    };
    expect(blockLook(tariffs, "first_purchase")).toEqual({
      type: "tariffs",
      view: "carousel",
      show: ["image", "from_price", "corner"],
      image_overflow: true,
    });
    expect(blockLook(tariffs, "gift").ribbon).toBe(true);
    expect(blockLook(tariffs, "gift").current).toBeUndefined();
    expect(blockLook(tariffs, "renewal").current).toBe("card");
    // Left out and switched off are the same look.
    const addons: CheckoutBlock = { type: "addons", view: "sliders" };
    expect(blockLook({ ...addons, result: false }, "addon")).toEqual(blockLook(addons, "addon"));
    expect(blockLook({ ...addons, result: true }, "gift")).toEqual(blockLook(addons, "gift"));
    expect(blockLook({ type: "periods" }, "gift")).toEqual(
      blockLook({ type: "periods", view: "tiles", badge: "none", per_month: true }, "gift")
    );
  });

  it("keeps facts the new view does not offer", () => {
    const show = ["image", "locations", "from_price", "corner"] as const;
    const tabs = setBlockView(
      [{ type: "tariffs", view: "grid", show: [...show] }],
      0,
      "tabs",
      "gift"
    );
    expect(tabs[0].show).toEqual(show);
    expect(toggleCardFact(cardFacts(tabs[0]), "description")).toEqual([
      "image",
      "description",
      "locations",
      "from_price",
      "corner",
    ]);
    expect(newBlock("tariffs").show).toContain("description");
  });

  it("puts a picture inside or over the edge where the view allows it", () => {
    const choices = (view: string, screen: CheckoutScenario, more?: Partial<CheckoutBlock>) =>
      pictureChoices({ type: "tariffs", view, ...more }, screen);
    expect(choices("carousel", "gift")).toEqual(["none", "inside", "over"]);
    expect(choices("pair", "tariff_change")).toEqual(["none", "inside", "over"]);
    expect(choices("list", "gift")).toEqual(["none", "inside"]);
    expect(choices("tabs", "gift")).toEqual([]);
    expect(choices("carousel", "renewal", { current: "card" })).toEqual(["none", "inside"]);

    const block: CheckoutBlock = { type: "tariffs", view: "grid", show: ["description"] };
    expect(tariffPicture(block, "gift")).toBe("none");
    const over = { ...block, ...withTariffPicture(block, "over") };
    expect(over).toMatchObject({ show: ["image", "description"], image_overflow: true });
    expect(tariffPicture(over, "gift")).toBe("over");
    // A row has no edge to rise over, yet the choice comes back with cards.
    expect(tariffPicture({ ...over, view: "list" }, "gift")).toBe("inside");
    const inside = { ...over, ...withTariffPicture(over, "inside") };
    expect([tariffPicture(inside, "gift"), inside.image_overflow]).toEqual(["inside", undefined]);
    const none = { ...over, ...withTariffPicture(over, "none") };
    expect([tariffPicture(none, "gift"), none.image_overflow]).toEqual(["none", true]);
  });

  it("offers open add-ons only where sliders go with a period", () => {
    const sliders = { type: "addons", view: "sliders" } as const;
    expect(CHECKOUT_SCENARIOS.filter((screen) => offersAddonsExpanded(sliders, screen))).toEqual([
      "first_purchase",
      "renewal",
      "gift",
    ]);
    expect(offersAddonsExpanded({ ...sliders, view: "stepper" }, "renewal")).toBe(false);
  });
});

describe("the period of the best value badge", () => {
  type Catalog = Parameters<typeof soldPeriodMonths>[0];
  const catalog = (...tariffs: object[]) => ({ tariffs, currency: "rub" }) as Catalog;

  it("comes from the periods enabled tariffs sell", () => {
    expect(soldPeriodMonths(null)).toBeNull();
    expect(soldPeriodMonths(catalog())).toBeNull();
    const sold = soldPeriodMonths(
      catalog(
        {
          key: "months",
          enabled_periods: [3, 1, 24],
          prices_rub: { 1: 100, 3: 250 },
          prices_stars: { 24: 900 },
        },
        {
          key: "days",
          period_unit: "day",
          enabled_periods: [7, 180, 365],
          prices: { rub: { 7: 50, 180: 500, 365: 900 } },
        },
        { key: "usd", enabled_periods: [9], prices: { usd: { 9: 5 } } },
        { key: "off", enabled: false, enabled_periods: [5], prices_rub: { 5: 1 } },
        { key: "gb", billing_model: "traffic", enabled_periods: [8], prices_rub: { 8: 1 } }
      )
    );
    expect(sold).toEqual([7 / 30, 1, 3, 6, 12, 24]);
    expect(badgeMonthChoices(sold, "auto")).toEqual([1, 3, 6, 12, 24]);
  });

  it("keeps the stored choice and tells when nobody will see it", () => {
    expect(badgeMonthChoices(null, undefined)).toEqual([1, 3, 6, 12]);
    expect(badgeMonthChoices([1, 12], 6)).toEqual([1, 6, 12]);
    expect(badgeNeverShown([1, 12], 6)).toBe(true);
    expect(badgeNeverShown([1, 12], 12)).toBe(false);
    expect(badgeNeverShown([1, 12], "auto")).toBe(false);
    expect(badgeNeverShown(null, 6)).toBe(false);
  });
});
