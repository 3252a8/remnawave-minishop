import { builtinCheckoutLayout, BUILTIN_CHECKOUT_LAYOUT_KEYS } from "$lib/checkout/builtins";
import {
  CHECKOUT_BACKDROPS,
  CHECKOUT_DESKTOP_WINDOWS,
  CHECKOUT_SCENARIO_BLOCKS,
  CHECKOUT_SCENARIOS,
  defaultCheckoutLayout,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutLayout,
  type CheckoutScenario,
} from "$lib/checkout/layout";
import { requiredBlocksFor, resolveCheckoutScenario } from "$lib/checkout/resolve";
import { describe, expect, it } from "vitest";

import {
  blockView,
  offeredViews,
  setBlockView,
  tryBlockView,
  updateBlock,
  type KeptMark,
} from "./checkoutLayoutEditorBlocks";
import {
  editBlocks,
  editSettings,
  openTemplate,
  resetTab,
  takeScreenFrom,
  type EditedTemplate,
} from "./checkoutEdits";
import {
  addRow,
  addableBlocks,
  moveRow,
  nextPlace,
  orderContext,
  removeRow,
} from "./checkoutOrder";
import {
  changedTabs,
  screenBlocks,
  shownBlocks,
  type CheckoutScreenPatch,
} from "./checkoutScreens";

const PURCHASE: CheckoutScenario = "first_purchase";
const OTHERS = CHECKOUT_SCENARIOS.filter((screen) => screen !== PURCHASE);
const NONE = { window: false, order: false, look: false, behave: false };

const open = (key = "") =>
  openTemplate(
    key
      ? { ...builtinCheckoutLayout(key)!, key: "mine" }
      : { ...defaultCheckoutLayout(), key: "mine" }
  );
const shown = ({ layout }: EditedTemplate, screen: CheckoutScenario) =>
  shownBlocks(screenBlocks(layout, screen), screen);
const types = (template: EditedTemplate, screen: CheckoutScenario) =>
  shown(template, screen).map((block) => block.type);
const blockOf = (template: EditedTemplate, screen: CheckoutScenario, type: CheckoutBlockType) =>
  shown(template, screen).find((block) => block.type === type);
const viewOf = (template: EditedTemplate, screen: CheckoutScenario, type: CheckoutBlockType) =>
  blockOf(template, screen, type)?.view;
const contextOf = ({ layout }: EditedTemplate, screen: CheckoutScenario) =>
  orderContext(resolveCheckoutScenario(layout, screen));

type Edit = (template: EditedTemplate) => EditedTemplate;
/** An edit of a screen's list, as the tabs make it. */
function edit(
  screen: CheckoutScenario,
  type: CheckoutBlockType,
  change: (blocks: CheckoutBlock[], at: number, template: EditedTemplate) => CheckoutBlock[]
): Edit {
  return (template) => {
    const blocks = screenBlocks(template.layout, screen);
    const at = blocks.findIndex((block) => block.type === type);
    return editBlocks(template, screen, change(blocks, at, template));
  };
}
const look = (screen: CheckoutScenario, type: CheckoutBlockType, view: string) =>
  edit(screen, type, (blocks, at) => setBlockView(blocks, at, view, screen));
const option = (screen: CheckoutScenario, type: CheckoutBlockType, patch: Partial<CheckoutBlock>) =>
  edit(screen, type, (blocks, at) => updateBlock(blocks, at, patch));
const step = (screen: CheckoutScenario, type: CheckoutBlockType, direction: 1 | -1) =>
  edit(screen, type, (blocks, at, template) => {
    const ctx = contextOf(template, screen);
    const place = nextPlace(blocks, ctx, at, direction);
    return place === null ? blocks : moveRow(blocks, ctx, at, place);
  });
const hide = (screen: CheckoutScenario, type: CheckoutBlockType) =>
  edit(screen, type, (blocks, at, template) => removeRow(blocks, contextOf(template, screen), at));
const add = (screen: CheckoutScenario, type: CheckoutBlockType) =>
  edit(
    screen,
    type,
    (blocks, _at, template) => addRow(blocks, contextOf(template, screen), type).blocks
  );
const run = (template: EditedTemplate, ...edits: Edit[]) =>
  edits.reduce((value, change) => change(value), template);

describe("a screen and the purchase it repeats", () => {
  it("is as it was when a look of purchase is changed and put back", () => {
    for (const key of BUILTIN_CHECKOUT_LAYOUT_KEYS) {
      const start = open(key);
      for (const { type, view } of shown(start, PURCHASE)) {
        for (const other of offeredViews(type, PURCHASE)) {
          const there = look(PURCHASE, type, other)(start);
          const back = run(
            there,
            edit(PURCHASE, type, () => start.layout.blocks)
          );
          expect(back.layout, `${key}: ${type} ${view} → ${other} → ${view}`).toEqual(start.layout);
        }
      }
    }
  });

  it("is as it was when purchase's order and blocks are changed and put back", () => {
    for (const key of BUILTIN_CHECKOUT_LAYOUT_KEYS) {
      const start = open(key);
      for (const { type } of shown(start, PURCHASE)) {
        for (const change of [
          step(PURCHASE, type, 1),
          step(PURCHASE, type, -1),
          hide(PURCHASE, type),
        ]) {
          const back = run(
            start,
            change,
            edit(PURCHASE, type, () => start.layout.blocks)
          );
          expect(back.layout, `${key}: ${type}`).toEqual(start.layout);
        }
      }
    }
  });

  it("keeps its own choice while purchase passes it and comes to it", () => {
    const own = look("renewal", "periods", "cards")(open());
    const same = look(PURCHASE, "periods", "cards")(own);
    expect(changedTabs(same.layout, "renewal")).toEqual(NONE);
    const past = look(PURCHASE, "periods", "list")(same);
    expect(viewOf(past, "renewal", "periods")).toBe("cards");
    // Set to what purchase has now, it repeats purchase again.
    const let_go = run(past, look("renewal", "periods", "list"), look(PURCHASE, "periods", "row"));
    expect(viewOf(let_go, "renewal", "periods")).toBe("row");
    expect(let_go.layout.scenarios.renewal).toBeUndefined();
  });

  it("keeps a setting of its own the same way", () => {
    const set =
      (screen: CheckoutScenario, phone: "sheet" | "page"): Edit =>
      (template) =>
        editSettings(template, screen, { window: { phone } });
    const passed = run(open(), set("gift", "page"), set(PURCHASE, "page"), set(PURCHASE, "sheet"));
    expect(resolveCheckoutScenario(passed.layout, "gift").window.phone).toBe("page");
    expect(run(passed, set("gift", "sheet")).layout.scenarios.gift).toBeUndefined();
  });

  it("follows purchase in every option that was not changed on it", () => {
    const before = run(open(), step("renewal", "promo", -1), look("renewal", "periods", "cards"));
    const after = run(
      before,
      look(PURCHASE, "methods", "tiles"),
      look(PURCHASE, "periods", "list"),
      option(PURCHASE, "periods", { per_month: false })
    );
    expect(viewOf(after, "renewal", "methods")).toBe("tiles");
    // One changed option of a block is one difference: the rest of it is purchase's.
    expect(blockOf(after, "renewal", "periods")).toMatchObject({ view: "cards", per_month: false });
    expect(changedTabs(after.layout, "renewal")).toEqual({ ...NONE, order: true, look: true });
    expect(types(after, "renewal")).toEqual(types(before, "renewal"));

    // With purchase's order it takes a new order and a new set too.
    const dressed = look("renewal", "periods", "cards")(open());
    const moved = step(PURCHASE, "promo", -1)(dressed);
    expect(changedTabs(moved.layout, "renewal")).toEqual({ ...NONE, look: true });
    expect(types(hide(PURCHASE, "limits")(dressed), "renewal")).not.toContain("limits");
  });

  it("keeps a block only it has, whatever purchase changes", () => {
    const start = run(open("showcase"), add("gift", "limits"), look("gift", "limits", "inline"));
    const saved = openTemplate(start.layout);
    for (const template of [start, saved]) {
      const edited = look(PURCHASE, "promo", "field")(template);
      expect(types(edited, "gift")).toContain("limits");
      expect(viewOf(edited, "gift", "limits")).toBe("inline");
      expect(viewOf(edited, "gift", "promo")).toBe("field");
    }
    const look_back = resetTab(look("gift", "promo", "field")(saved), "gift", "look");
    expect(types(look_back, "gift")).toEqual(types(saved, "gift"));
  });

  it("keeps an order of its own that steps draw like purchase's", () => {
    const own = step("addon", "methods", -1)(open("classic"));
    const moved = types(own, "addon");
    expect(moved).not.toEqual(types(open("classic"), "addon"));
    const flow =
      (to: "steps" | "single"): Edit =>
      (template) =>
        editSettings(template, PURCHASE, { flow: to });
    // Saved and opened again while it goes by steps, then on one screen as before.
    const again = openTemplate(flow("steps")(own).layout);
    const back = flow("single")(again);
    expect(types(back, "addon")).toEqual(moved);
    expect(changedTabs(back.layout, "addon").order).toBe(true);
    expect(types(look(PURCHASE, "promo", "row")(back), "addon")).toEqual(moved);
  });

  it("has the blocks it cannot be paid without, also when purchase hides them", () => {
    for (const key of BUILTIN_CHECKOUT_LAYOUT_KEYS) {
      const hidden = hide(PURCHASE, "addons")(open(key));
      expect(types(hidden, "addon"), key).toContain("addons");
      // The editor lists what the window draws, and a change of it can be saved.
      expect(types(hidden, "addon")).toEqual(
        resolveCheckoutScenario(hidden.layout, "addon").blocks.map((block) => block.type)
      );
      const moved = run(hidden, step("addon", "methods", -1), step("addon", "methods", 1));
      expect(types(moved, "addon")).toEqual(types(hidden, "addon"));
    }
  });

  it("keeps a screen an older template hid blocks on", () => {
    const stored: CheckoutLayout = {
      ...defaultCheckoutLayout(),
      scenarios: { gift: { hide: ["promo"] } },
    };
    const template = openTemplate(stored);
    expect(template.layout.scenarios).toEqual(stored.scenarios);
    const edited = look(PURCHASE, "methods", "tiles")(template);
    expect(edited.layout.scenarios).toEqual(stored.scenarios);
    expect(types(look("gift", "periods", "list")(edited), "gift")).not.toContain("promo");
    expect(types(add("gift", "promo")(edited), "gift")).toContain("promo");
  });
});

// ---------------------------------------------------------------------------
// Random edits

/** A repeatable sequence of numbers (mulberry32): a failed run can be run again. */
function random(seed: number) {
  let state = seed;
  const next = () => {
    state = (state + 0x6d2b79f5) | 0;
    let value = Math.imul(state ^ (state >>> 15), 1 | state);
    value = (value + Math.imul(value ^ (value >>> 7), 61 | value)) ^ value;
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
  return <T>(items: readonly T[]): T => items[Math.floor(next() * items.length)];
}
type Pick = ReturnType<typeof random>;

const OPTIONS: Partial<CheckoutBlock>[] = [
  { figures: true },
  { figures: undefined },
  { image_overflow: true },
  { current: "row" },
  { current: "card" },
  { current: undefined },
  { ribbon: true },
  { badge: "none" },
  { badge: 6 },
  { per_month: false },
  { per_month: true },
  { expanded: true },
  { result: true },
  { show: ["image", "traffic"] },
  { label: { ru: "Подпись" } },
];
const SETTINGS: CheckoutScreenPatch[] = [
  { flow: "steps" },
  { flow: "single" },
  { window: { phone: "page" } },
  { window: { phone: "sheet" } },
  { window: { desktop: "wide" } },
  { density: "compact" },
  { typography: { title: "xl" } },
  { typography: { price: "s" } },
  { motion: "none" },
  { haptics: "heavy" },
  { haptics: "off" },
  { skip_single_choice: false },
];

/** One change the editor offers on a screen; its choice is made beforehand. */
function anyEdit(pick: Pick, screen: CheckoutScenario): Edit {
  const type = pick(CHECKOUT_SCENARIO_BLOCKS[screen]);
  const kind = pick(["look", "look", "option", "up", "down", "hide", "add", "settings"] as const);
  const view = pick(offeredViews(type, screen));
  const patch = pick(OPTIONS);
  const settings = pick(SETTINGS);
  if (kind === "settings") {
    const { flow, ...rest } = settings;
    const allowed = screen === "balance_topup" ? rest : settings;
    return flow && allowed === rest
      ? (template) => template
      : (template) => editSettings(template, screen, allowed);
  }
  return (template) => {
    const there = types(template, screen).includes(type);
    if (kind === "add") {
      const offered = addableBlocks(screenBlocks(template.layout, screen), screen);
      return offered.includes(type) ? add(screen, type)(template) : template;
    }
    if (!there) return template;
    if (kind === "look") return look(screen, type, view)(template);
    if (kind === "option") return option(screen, type, patch)(template);
    if (kind === "hide") return hide(screen, type)(template);
    return step(screen, type, kind === "up" ? -1 : 1)(template);
  };
}

/** Purchase set to a template's purchase in one jump. */
const jump =
  ({ layout: to }: EditedTemplate): Edit =>
  (template) => {
    const { scenarios: _scenarios, ...purchase } = to;
    const { scenarios, blocks } = template.layout;
    return editBlocks(
      { ...template, layout: { ...purchase, scenarios, blocks } },
      PURCHASE,
      purchase.blocks
    );
  };

function expectWhole(template: EditedTemplate) {
  for (const screen of CHECKOUT_SCENARIOS) {
    const list = types(template, screen);
    for (const type of requiredBlocksFor(screen)) expect(list, screen).toContain(type);
    const drawn = resolveCheckoutScenario(template.layout, screen).blocks;
    expect(drawn.filter((block) => block.view !== "hidden").map((block) => block.type)).toEqual(
      list
    );
    const stored = template.layout.scenarios[screen]?.blocks;
    if (stored)
      for (const type of requiredBlocksFor(screen)) {
        expect(stored.map((block) => block.type)).toContain(type);
      }
  }
}

describe("random edits", () => {
  const SEEDS = Array.from({ length: 150 }, (_, seed) => seed);

  it.each(SEEDS)("give the same screens whatever way purchase took (%i)", (seed) => {
    const pick = random(seed);
    let direct = open(pick(BUILTIN_CHECKOUT_LAYOUT_KEYS));
    let roundabout = direct;
    for (let round = 0; round < 6; round += 1) {
      // Purchase wanders, also there and back, and ends where the other one jumps to.
      const target = run(roundabout, ...Array.from({ length: 4 }, () => anyEdit(pick, PURCHASE)));
      const detour = run(target, ...Array.from({ length: 4 }, () => anyEdit(pick, PURCHASE)));
      roundabout = jump(target)(detour);
      direct = jump(target)(direct);
      expect(roundabout.layout).toEqual(direct.layout);
      expectWhole(roundabout);
      for (let count = 0; count < 3; count += 1) {
        const change = anyEdit(pick, pick(OTHERS));
        roundabout = change(roundabout);
        direct = change(direct);
      }
      expect(roundabout.layout).toEqual(direct.layout);
      expectWhole(roundabout);
    }
  });

  it.each(SEEDS)("keep order and look apart when one of them goes back (%i)", (seed) => {
    const pick = random(1000 + seed);
    const screen = pick(OTHERS);
    let template = open(pick(BUILTIN_CHECKOUT_LAYOUT_KEYS));
    for (let count = 0; count < 14; count += 1) {
      template = anyEdit(pick, pick([PURCHASE, screen, screen]))(template);
    }
    // The same in an editor opened anew.
    for (const value of [template, openTemplate(template.layout)]) {
      const look_back = resetTab(value, screen, "look");
      expect(types(look_back, screen)).toEqual(types(value, screen));
      expect(changedTabs(look_back.layout, screen).look).toBe(false);
      const order_back = resetTab(value, screen, "order");
      expect(changedTabs(order_back.layout, screen).order).toBe(false);
      for (const block of shown(order_back, screen)) {
        const was = blockOf(value, screen, block.type);
        if (was && block.type !== "divider") expect(block).toEqual(was);
      }
      expectWhole(look_back);
      expectWhole(order_back);
    }
  });

  it.each(SEEDS)("are not changed by saving and opening again (%i)", (seed) => {
    const pick = random(2000 + seed);
    let template = open(pick(BUILTIN_CHECKOUT_LAYOUT_KEYS));
    for (let count = 0; count < 14; count += 1) {
      template = anyEdit(pick, pick(CHECKOUT_SCENARIOS))(template);
    }
    const again = openTemplate(template.layout);
    for (const screen of OTHERS) {
      expect(shown(again, screen), screen).toEqual(shown(template, screen));
      const taken = takeScreenFrom(open("classic"), screen, template.layout);
      expect(types(taken, screen)).toEqual(types(template, screen));
    }
  });
});

describe("trying everything and going back", () => {
  it("leaves every built-in template as it was opened", () => {
    for (const key of BUILTIN_CHECKOUT_LAYOUT_KEYS.filter((name) => name !== "classic")) {
      const before = open(key);
      for (const screen of CHECKOUT_SCENARIOS) {
        let template = before;
        const resolved = resolveCheckoutScenario(before.layout, screen);
        for (const block of shown(before, screen)) {
          let kept: KeptMark | null = null;
          for (const view of [...offeredViews(block.type, screen), blockView(block, screen)]) {
            const list = screenBlocks(template.layout, screen);
            const at = list.findIndex((item) => item.type === block.type);
            const tried = tryBlockView(list, at, view, screen, kept);
            ({ kept } = tried);
            template = editBlocks(template, screen, tried.blocks);
          }
        }
        for (const backdrop of [...CHECKOUT_BACKDROPS, resolved.backdrop]) {
          template = editSettings(template, screen, { backdrop });
        }
        for (const desktop of [...CHECKOUT_DESKTOP_WINDOWS, resolved.window.desktop]) {
          template = editSettings(template, screen, { window: { desktop } });
        }
        const now = resolveCheckoutScenario(template.layout, screen);
        expect(now, `${key} ${screen}`).toEqual(resolved);
      }
    }
  });
});
