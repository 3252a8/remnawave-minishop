import { builtinCheckoutLayout, BUILTIN_CHECKOUT_LAYOUT_KEYS } from "$lib/checkout/builtins";
import {
  CHECKOUT_SCENARIO_BLOCKS,
  CHECKOUT_SCENARIOS,
  defaultCheckoutLayout,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutLayout,
  type CheckoutScenario,
} from "$lib/checkout/layout";
import { resolveCheckoutScenario, withTariffChangeBlocks } from "$lib/checkout/resolve";
import { describe, expect, it } from "vitest";

import { withClassicSettings } from "./checkoutLayoutEditor";
import { valueSignature as layoutSignature } from "$lib/builder/draft";
import { setBlockView, skipsSingleChoice, updateBlock } from "./checkoutLayoutEditorBlocks";
import {
  editBlocks,
  openTemplate,
  resetTab as resetOf,
  takeScreenFrom as takeFrom,
} from "./checkoutEdits";
import { moveRow, nextPlace, orderContext } from "./checkoutOrder";
import {
  changedTabs,
  errorMark,
  errorPlace,
  markedPlace,
  offersPreselect,
  offersPriceSize,
  offersSkip,
  offersTariffPicture,
  offersValueAnimation,
  pictureOnCards,
  openedLayout,
  patchScreen,
  sameScreen,
  screenBlocks,
  screenDesktopWindows,
  screenHasTariff,
  type CheckoutEditorTab,
} from "./checkoutScreens";

function layout(): CheckoutLayout {
  return { ...defaultCheckoutLayout(), key: "mine", name: { ru: "Мой" } };
}
const opened = (value: CheckoutLayout) => openTemplate(value).layout;
// One change of a template that was just opened.
const setScreenBlocks = (
  value: CheckoutLayout,
  screen: CheckoutScenario,
  blocks: CheckoutBlock[]
) => editBlocks(openTemplate(value), screen, blocks).layout;
const resetTab = (value: CheckoutLayout, screen: CheckoutScenario, tab: CheckoutEditorTab) =>
  resetOf(openTemplate(value), screen, tab).layout;
const takeScreenFrom = (value: CheckoutLayout, screen: CheckoutScenario, from: CheckoutLayout) =>
  takeFrom(openTemplate(value), screen, from).layout;
const types = (blocks: readonly CheckoutBlock[]) => blocks.map((block) => block.type);
const NONE = { window: false, order: false, look: false, behave: false };

/** One step up or down for a block, as the arrows of the order do. */
function move(
  value: CheckoutLayout,
  screen: CheckoutScenario,
  type: CheckoutBlockType,
  direction: 1 | -1
): CheckoutLayout {
  const blocks = screenBlocks(value, screen);
  const ctx = orderContext(resolveCheckoutScenario(value, screen));
  const at = types(blocks).indexOf(type);
  const place = nextPlace(blocks, ctx, at, direction);
  return setScreenBlocks(value, screen, moveRow(blocks, ctx, at, place!));
}
function view(
  value: CheckoutLayout,
  screen: CheckoutScenario,
  type: CheckoutBlockType,
  next: string
): CheckoutLayout {
  const blocks = screenBlocks(value, screen);
  const at = types(blocks).indexOf(type);
  return setScreenBlocks(value, screen, setBlockView(blocks, at, next, screen));
}
const viewOf = (value: CheckoutLayout, screen: CheckoutScenario, type: CheckoutBlockType) =>
  resolveCheckoutScenario(value, screen).blocks.find((block) => block.type === type)?.view;

describe("what a screen offers", () => {
  it("offer rolling digits and a price size only where a screen has them", () => {
    const on = (offers: typeof offersValueAnimation, key: string, desktop?: "wide") => {
      const template = builtinCheckoutLayout(key)!;
      if (desktop) template.window.desktop = desktop;
      return CHECKOUT_SCENARIOS.filter((screen) =>
        offers(resolveCheckoutScenario(template, screen))
      );
    };
    const always = ["first_purchase", "renewal", "balance_topup", "gift"];
    expect(on(offersValueAnimation, "classic")).toEqual(always);
    // The new limit rolls where a tariff change or an add-on purchase shows it.
    expect(on(offersValueAnimation, "compact")).toEqual([...CHECKOUT_SCENARIOS]);
    // Two columns end every screen with a total of its own.
    expect(on(offersValueAnimation, "classic", "wide")).toEqual([...CHECKOUT_SCENARIOS]);

    expect(on(offersPriceSize, "showcase")).toEqual([...CHECKOUT_SCENARIOS]);
    expect(on(offersPriceSize, "steps")).toEqual(["first_purchase", "renewal", "addon", "gift"]);
    expect(on(offersPriceSize, "compact")).toEqual([
      "first_purchase",
      "renewal",
      "tariff_change",
      "gift",
    ]);
    expect(on(offersPriceSize, "compact", "wide")).toEqual(
      CHECKOUT_SCENARIOS.filter((screen) => screen !== "balance_topup")
    );
  });

  it("offers the tariffs' pictures behind a window where the cards do not show them all", () => {
    const shown = (key: string, screen: CheckoutScenario, next?: string) => {
      const template = builtinCheckoutLayout(key)!;
      const value = next ? view(template, screen, "tariffs", next) : template;
      return resolveCheckoutScenario(value, screen);
    };
    const own = { chosen: true, missing: false };
    const purchase = shown("showcase", "first_purchase");
    expect(pictureOnCards(purchase)).toBe(true);
    expect(offersTariffPicture(purchase, [own, own])).toBe(false);
    // The template gives a picture to the rest, and shows it on their cards.
    expect(offersTariffPicture(purchase, [own, { chosen: false, missing: false }])).toBe(true);
    expect(offersTariffPicture(purchase, [own, { chosen: true, missing: true }])).toBe(true);
    expect(offersTariffPicture(purchase, [])).toBe(true);
    // A poster and tabs leave the place behind the window free; a top-up has no tariff.
    expect(pictureOnCards(shown("showcase", "first_purchase", "poster"))).toBe(false);
    expect(pictureOnCards(shown("showcase", "first_purchase", "tabs"))).toBe(false);
    expect(offersTariffPicture(shown("poster", "first_purchase"), [own])).toBe(true);
    expect(offersTariffPicture(shown("poster", "balance_topup"), [own])).toBe(false);
    // The customer's own tariff is a card on a renewal, whatever the choice looks like.
    expect(pictureOnCards(shown("compact", "renewal"))).toBe(true);
    expect(pictureOnCards(shown("poster", "renewal"))).toBe(false);
  });

  it("never skips two tariff cards", () => {
    const skips = (key: string) =>
      skipsSingleChoice(
        "tariff_change",
        screenBlocks(builtinCheckoutLayout(key)!, "tariff_change")
      );
    expect(skips("showcase")).toBe(false);
    expect(skips("steps")).toBe(true);
  });

  it("has a default choice only where there is something to choose", () => {
    expect(CHECKOUT_SCENARIOS.filter(offersPreselect)).toEqual([
      "first_purchase",
      "renewal",
      "gift",
    ]);
    const skips = (key: string) =>
      CHECKOUT_SCENARIOS.filter((screen) =>
        offersSkip(resolveCheckoutScenario(builtinCheckoutLayout(key)!, screen))
      );
    expect(skips("steps")).toEqual(["first_purchase", "renewal", "tariff_change", "gift"]);
    expect(skips("showcase")).toEqual(["first_purchase", "renewal", "gift"]);
    expect(
      CHECKOUT_SCENARIOS.filter((item) => screenDesktopWindows(item).includes("wide"))
    ).not.toContain("balance_topup");
    expect(CHECKOUT_SCENARIOS.filter((item) => !screenHasTariff(item))).toEqual(["balance_topup"]);
  });
});

describe("a screen that repeats purchase", () => {
  it("holds one field for one change and none when it is undone", () => {
    const base = patchScreen(layout(), "first_purchase", { window: { phone: "page" } });
    expect(base.window).toEqual({ phone: "page", desktop: "center" });
    expect(base.scenarios).toEqual({});
    for (const patch of [
      { window: { phone: "sheet" } },
      { window: { desktop: "wide" } },
      { typography: { price: "xl" } },
      { haptics: "heavy" },
      { animate_values: false },
      { backdrop: "tariff" },
    ] as const) {
      const value = patchScreen(base, "renewal", patch);
      expect(value.scenarios).toEqual({ renewal: patch });
      const field = Object.keys(patch)[0] as keyof typeof patch;
      const back = patchScreen(value, "renewal", { [field]: base[field] });
      expect(back.scenarios, field).toEqual({});
    }
  });

  it("compares with the value purchase really has on that screen", () => {
    const wide = patchScreen(layout(), "first_purchase", { window: { desktop: "wide" } });
    // Two columns are a centred window on a top-up: choosing it changes nothing.
    const topup = patchScreen(wide, "balance_topup", { window: { desktop: "center" } });
    expect(topup.scenarios).toEqual({});
    expect(
      patchScreen(wide, "balance_topup", { window: { desktop: "page" } }).scenarios.balance_topup
    ).toEqual({ window: { desktop: "page" } });
  });

  it("tells its tabs apart", () => {
    const base = layout();
    expect(changedTabs(base, "renewal")).toEqual(NONE);
    const changed = (value: CheckoutLayout) => changedTabs(value, "renewal");
    // A screen's own density and motion are of schema 1: no tab of the editor has them.
    expect(changed(patchScreen(base, "renewal", { density: "compact" }))).toEqual(NONE);
    expect(changed(patchScreen(base, "renewal", { motion: "none" }))).toEqual(NONE);
    expect(changed(patchScreen(base, "renewal", { typography: { title: "xl" } }))).toEqual({
      ...NONE,
      window: true,
    });
    expect(changed(move(base, "renewal", "promo", -1))).toEqual({ ...NONE, order: true });
    expect(changed(view(base, "renewal", "periods", "cards"))).toEqual({ ...NONE, look: true });
    // The same value written down by an earlier version is not a difference.
    const same = { ...base, scenarios: { renewal: { motion: "smooth", window: base.window } } };
    expect(changed(same as CheckoutLayout)).toEqual(NONE);
    // Neither is a setting the screen does not show.
    const idle = { ...base, scenarios: { balance_topup: { skip_single_choice: false } } };
    expect(changedTabs(idle, "balance_topup")).toEqual(NONE);
  });

  it("drops a list that reads like purchase's again", () => {
    const base = layout();
    const moved = move(base, "gift", "promo", -1);
    expect(moved.scenarios.gift?.blocks).toBeDefined();
    expect(move(moved, "gift", "promo", 1).scenarios).toEqual({});
    const seen = view(base, "gift", "methods", "tiles");
    expect(view(seen, "gift", "methods", "select").scenarios).toEqual({});
  });

  it("gives order and look back separately", () => {
    const own = view(move(layout(), "gift", "promo", -1), "gift", "periods", "featured");
    const tabs = changedTabs(own, "gift");
    expect([tabs.order, tabs.look]).toEqual([true, true]);
    const order = resetTab(own, "gift", "order");
    expect(changedTabs(order, "gift")).toEqual({ ...NONE, look: true });
    expect(viewOf(order, "gift", "periods")).toBe("featured");
    const look = resetTab(own, "gift", "look");
    expect(changedTabs(look, "gift")).toEqual({ ...NONE, order: true });
    expect(types(screenBlocks(look, "gift"))).toEqual(types(screenBlocks(own, "gift")));
    expect(viewOf(look, "gift", "periods")).toBe("tiles");
    expect(resetTab(look, "gift", "order").scenarios).toEqual({});
  });

  it("gives back exactly the fields of a tab", () => {
    let value = patchScreen(layout(), "renewal", { density: "compact", haptics: "off" });
    value = patchScreen(value, "renewal", { typography: { title: "l", price: "s" } });
    // The sizes of the print are the window's; density and haptics are no tab's now.
    expect(resetTab(value, "renewal", "window").scenarios.renewal).toEqual({
      density: "compact",
      haptics: "off",
    });
    expect(resetTab(value, "renewal", "look").scenarios.renewal).toEqual(value.scenarios.renewal);
    expect(resetTab(value, "renewal", "behave").scenarios.renewal?.haptics).toBe("off");
    expect(resetTab(value, "first_purchase", "window")).toEqual(value);
  });

  it("keeps own words on the screen they were written for", () => {
    const blocks = layout().blocks.map((block) =>
      block.type === "periods" ? { ...block, label: { ru: "Срок" } } : block
    );
    const value = setScreenBlocks(layout(), "first_purchase", [
      ...blocks.slice(0, -1),
      { type: "text", view: "plain", text: { ru: "Только для покупки" } },
      ...blocks.slice(-1),
    ]);
    for (const screen of ["renewal", "gift", "addon", "tariff_change"] as const) {
      expect(types(screenBlocks(value, screen))).not.toContain("text");
      expect(screenBlocks(value, screen).some((block) => block.label)).toBe(false);
      expect(changedTabs(value, screen)).toEqual(NONE);
    }
    const own = view(value, "renewal", "periods", "cards");
    expect(types(own.scenarios.renewal?.blocks || [])).not.toContain("text");
  });
});

describe("a screen from another template", () => {
  it("writes down only what purchase does not have", () => {
    const showcase = { ...builtinCheckoutLayout("showcase")!, key: "mine" };
    const classic = builtinCheckoutLayout("classic")!;
    const tariffs = { plus: { accent: "#19e68c" } };
    const value = takeScreenFrom({ ...showcase, tariffs }, "addon", classic);
    expect(sameScreen(value, "addon", classic)).toBe(true);
    expect(value.scenarios.addon?.flow).toBeUndefined();
    expect(value.scenarios.addon?.motion).toBeUndefined();
    for (const screen of ["first_purchase", "renewal", "tariff_change", "gift"] as const) {
      expect(sameScreen(value, screen, showcase)).toBe(true);
    }
    expect(value.tariffs).toEqual(tariffs);
    const edited = patchScreen(value, "addon", { typography: { title: "xl" } });
    expect(sameScreen(edited, "addon", classic)).toBe(false);
    // Purchase writes the template's own fields; a screen that repeats it changes too.
    const purchase = takeScreenFrom(value, "first_purchase", builtinCheckoutLayout("compact")!);
    expect(sameScreen(purchase, "renewal", builtinCheckoutLayout("compact")!)).toBe(true);
    expect(purchase.key).toBe("mine");
    const self = takeScreenFrom(showcase, "renewal", showcase);
    expect(self.scenarios.renewal).toBeUndefined();
  });

  it("take every screen of the showcase with its own blocks and options", () => {
    const showcase = builtinCheckoutLayout("showcase")!;
    let value: CheckoutLayout = { ...builtinCheckoutLayout("compact")!, key: "mine" };
    // Purchase goes last: the screens that follow it would change with it.
    for (const screen of [...CHECKOUT_SCENARIOS].reverse()) {
      expect(sameScreen(value, screen, showcase), screen).toBe(false);
      value = takeScreenFrom(value, screen, showcase);
      expect(sameScreen(value, screen, showcase), screen).toBe(true);
    }
    for (const screen of CHECKOUT_SCENARIOS) {
      expect(sameScreen(value, screen, showcase), screen).toBe(true);
    }
    const block = (screen: CheckoutScenario, type: string) =>
      screenBlocks(value, screen).find((item) => item.type === type);
    expect([value.window.desktop, value.backdrop]).toEqual(["wide", "tariff"]);
    expect(resolveCheckoutScenario(value, "gift").backdrop).toBe("tariff");
    expect(block("tariff_change", "tariffs")?.view).toBe("pair");
    expect(block("addon", "addons")).toEqual({ type: "addons", view: "cards", result: true });
    expect(block("balance_topup", "amount")?.view).toBe("hero");
    expect(block("gift", "delivery")?.view).toBe("tiles");
    expect(block("gift", "tariffs")?.ribbon).toBe(true);
    expect(block("renewal", "tariffs")?.current).toBe("card");
  });

  it("compare only what a screen shows", () => {
    const showcase = builtinCheckoutLayout("showcase")!;
    const edit = (patch: object, screen: "first_purchase" | "renewal") => {
      const blocks = screenBlocks(showcase, screen);
      const at = types(blocks).indexOf("tariffs");
      return setScreenBlocks(showcase, screen, updateBlock(blocks, at, patch));
    };
    // The ribbon and the customer's tariff are not a part of purchase.
    const purchase = edit({ ribbon: false, current: undefined }, "first_purchase");
    expect(sameScreen(purchase, "first_purchase", showcase)).toBe(true);
    expect(sameScreen(purchase, "renewal", showcase)).toBe(false);
    const plain = edit({ figures: undefined }, "first_purchase");
    expect(sameScreen(plain, "tariff_change", showcase)).toBe(true);
    expect(sameScreen(edit({ current: "row" }, "renewal"), "renewal", showcase)).toBe(false);
    expect(sameScreen({ ...showcase, backdrop: "none" }, "addon", showcase)).toBe(false);
  });

  it("bring classic's rolling digits choice along with its screen", () => {
    const still = withClassicSettings(builtinCheckoutLayout("classic")!, {
      methodsMode: "buttons",
      addonsExpanded: true,
      valueAnimation: false,
    });
    const value = takeScreenFrom(builtinCheckoutLayout("showcase")!, "gift", still);
    // Rolling numbers are the theme's now: a screen taken does not bring them.
    expect(value.scenarios.gift?.animate_values).toBeUndefined();
    expect(value.animate_values).toBe(true);
    const block = (type: string) => value.scenarios.gift?.blocks?.find((b) => b.type === type);
    expect(block("methods")?.view).toBe("grid");
    expect(block("addons")?.expanded).toBe(true);
  });
});

describe("a stored template", () => {
  it("opens without a change, every one of the built-ins", () => {
    for (const key of BUILTIN_CHECKOUT_LAYOUT_KEYS) {
      const value = builtinCheckoutLayout(key)!;
      expect(layoutSignature(openedLayout(value)), key).toBe(layoutSignature(value));
    }
  });

  it("drop a tariff change list the server used to write for every template", () => {
    const legacy = {
      ...layout(),
      scenarios: { tariff_change: { blocks: withTariffChangeBlocks(layout().blocks) } },
    };
    const cleaned = opened(legacy);
    expect(cleaned.scenarios.tariff_change).toBeUndefined();
    // Later versions kept only the blocks a tariff change shows: still the server's list.
    const trimmed = {
      ...layout(),
      scenarios: {
        tariff_change: {
          blocks: withTariffChangeBlocks(layout().blocks).filter((block) =>
            CHECKOUT_SCENARIO_BLOCKS.tariff_change.includes(block.type)
          ),
        },
      },
    };
    expect(opened(trimmed).scenarios.tariff_change).toBeUndefined();
    const own = setScreenBlocks(
      cleaned,
      "tariff_change",
      [...screenBlocks(cleaned, "tariff_change")].reverse()
    );
    expect(layoutSignature(opened(own))).toBe(layoutSignature(own));

    // Own words on both screens: a followed tariff change would lose them.
    const text: CheckoutBlock = { type: "text", view: "plain", text: { ru: "Свои слова" } };
    const worded = (extra: (blocks: CheckoutBlock[]) => CheckoutBlock[]) => {
      const blocks = extra(layout().blocks);
      const change = withTariffChangeBlocks(blocks);
      return opened({ ...layout(), blocks, scenarios: { tariff_change: { blocks: change } } });
    };
    const said = worded((blocks) => [...blocks, text]);
    expect(said.scenarios.tariff_change?.blocks).toContainEqual(text);
    const captioned = worded((blocks) =>
      blocks.map((block) => (block.type === "methods" ? { ...block, label: { ru: "Чем" } } : block))
    );
    const methods = screenBlocks(captioned, "tariff_change").find(({ type }) => type === "methods");
    expect(methods?.label).toEqual({ ru: "Чем" });
  });

  it("get the blocks a screen did not have when the template was saved", () => {
    const { backdrop: _backdrop, ...old } = layout();
    const gift = layout().blocks.filter((block) => block.type !== "description");
    const topup = layout().blocks.filter((block) =>
      ["header", "methods", "summary"].includes(block.type)
    );
    const stored = {
      ...old,
      scenarios: { gift: { blocks: gift }, balance_topup: { blocks: topup, flow: "single" } },
    } as unknown as CheckoutLayout;
    const opened = openedLayout(stored);
    expect(opened.backdrop).toBe("none");
    expect(types(opened.scenarios.balance_topup!.blocks!)).toEqual([
      "header",
      "amount",
      "methods",
      "summary",
    ]);
    expect(types(opened.scenarios.gift!.blocks!).slice(4, 6)).toEqual(["delivery", "addons"]);
    expect(stored.scenarios.gift!.blocks).toBe(gift);
    expect(types(screenBlocks(stored, "gift"))).toEqual(types(screenBlocks(opened, "gift")));
    // Opening changes nothing about a template that has them.
    const showcase = builtinCheckoutLayout("showcase")!;
    expect(layoutSignature(openedLayout(showcase))).toBe(layoutSignature(showcase));
  });

  it("shows a required block an older template tried to hide", () => {
    const value: CheckoutLayout = {
      ...layout(),
      scenarios: { gift: { hide: ["delivery", "promo"] } },
    };
    expect(types(screenBlocks(value, "gift"))).toContain("delivery");
    expect(types(screenBlocks(value, "gift"))).not.toContain("promo");
    expect(changedTabs(value, "gift").order).toBe(true);
    expect(resetTab(value, "gift", "order").scenarios).toEqual({});
  });
});

describe("validation errors", () => {
  it("lead to the tab and the block of the refused field", () => {
    const shared = { step: "template", tab: null, block: null };
    const on = (step: string, tab: string | null, block: number | null = null) => ({
      step,
      tab,
      block,
      section: null,
    });
    expect(errorPlace("tariffs.standard.accent")).toEqual({ ...shared, section: "looks" });
    expect(errorPlace("name.ru")).toEqual({ ...shared, section: "name" });
    expect(errorPlace("blocks.3.view")).toEqual(on("first_purchase", "look", 3));
    expect(errorPlace("blocks.3")).toEqual(on("first_purchase", "look", 3));
    expect(errorPlace("blocks.3.type")).toEqual(on("first_purchase", "order", 3));
    expect(errorPlace("flow")).toEqual(on("first_purchase", "window"));
    expect(errorPlace("density")).toEqual(on("first_purchase", "window"));
    expect(errorPlace("haptics")).toEqual(on("first_purchase", "behave"));
    expect(errorPlace("scenarios.renewal.blocks")).toEqual(on("renewal", "order"));
    expect(errorPlace("scenarios.renewal.blocks.2.badge")).toEqual(on("renewal", "look", 2));
    expect(errorPlace("scenarios.gift.typography.price")).toEqual(on("gift", "window"));
    expect(errorPlace("scenarios.gift.backdrop")).toEqual(on("gift", "look"));
    expect(errorPlace("special_style.radius")).toEqual({
      step: "style",
      tab: null,
      block: null,
      section: null,
    });
    expect(errorPlace("scenarios.gift")).toEqual(on("gift", null));
    for (const path of ["scenarios.unknown.blocks", "", "unknown.path"]) {
      expect(errorPlace(path)).toBeNull();
    }
  });

  it("mark the refused part until it is changed, wherever it stands", () => {
    const sent = layout();
    const at = types(sent.blocks).indexOf("promo");
    const mark = errorMark(sent, `blocks.${at}.view`);
    expect(markedPlace(sent, mark)?.block).toBe(at);
    const moved = move(sent, "first_purchase", "promo", -1);
    const now = types(moved.blocks).indexOf("promo");
    expect(now).not.toBe(at);
    expect(markedPlace(moved, mark)).toMatchObject({ block: now, tab: "look" });
    expect(markedPlace(view(moved, "first_purchase", "promo", "row"), mark)).toBeNull();

    const accent = errorMark(
      { ...sent, tariffs: { pro: { accent: "#12" } } },
      "tariffs.pro.accent"
    );
    const fixed = { ...sent, tariffs: { pro: { accent: "#123456" } } };
    const other = { ...sent, motion: "none" as const, tariffs: { pro: { accent: "#12" } } };
    expect(markedPlace(other, accent)?.section).toBe("looks");
    expect(markedPlace(fixed, accent)).toBeNull();
    // A list without a block it needs: the mark goes with the first change of the list.
    const list = errorMark(sent, "blocks");
    expect(markedPlace(view(sent, "first_purchase", "promo", "row"), list)?.tab).toBe("order");
    expect(markedPlace(moved, list)).toBeNull();
  });
});
