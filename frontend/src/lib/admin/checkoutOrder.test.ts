import { describe, expect, it } from "vitest";

import { builtinCheckoutLayout, BUILTIN_CHECKOUT_LAYOUT_KEYS } from "$lib/checkout/builtins";
import {
  CHECKOUT_FLOWS,
  CHECKOUT_SCENARIOS,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutFlow,
  type CheckoutLayout,
  type CheckoutScenario,
} from "$lib/checkout/layout";
import {
  checkoutWindowSteps,
  isPinnedSummary,
  resolveCheckoutScenario,
} from "$lib/checkout/resolve";
import { showsCurrentTariff } from "./checkoutLayoutEditorBlocks";
import {
  addRow,
  addableBlocks,
  moveRow,
  nearestPlace,
  nextPlace,
  orderContext,
  orderKey,
  orderPlan,
  removedBlock,
  removeRow,
  type OrderContext,
  type OrderPlan,
} from "./checkoutOrder";
import { editBlocks, openTemplate } from "./checkoutEdits";
import { screenBlocks } from "./checkoutScreens";

const setScreenBlocks = (
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  blocks: CheckoutBlock[]
) => editBlocks(openTemplate(layout), screen, blocks).layout;
const text = (ru: string): CheckoutBlock => ({ type: "text", view: "plain", text: { ru } });
const block = (type: CheckoutBlockType, view?: string): CheckoutBlock => ({ type, view });
const name = (item: CheckoutBlock) => item.text?.ru || `${item.type}:${item.view}`;

/** What CheckoutWindow.svelte draws for a screen of the Mini App: step by step, the button last. */
function drawn(layout: CheckoutLayout, screen: CheckoutScenario, ctx: OrderContext): string[][] {
  const { blocks } = resolveCheckoutScenario(layout, screen);
  const own = blocks.find((item) => showsCurrentTariff(item, screen));
  const body = blocks.filter(
    (item) => item.type !== "header" && item.view !== "hidden" && !(item.type === "limits" && own)
  );
  // One tariff is no choice: its block holds its step for the text before it, drawing nothing.
  const seen = (item: CheckoutBlock) =>
    item.type !== "tariffs" ||
    Boolean(own) ||
    ctx.tariffs > 1 ||
    !ctx.skip ||
    (item.view === "poster" && ctx.flow === "single");
  const addons = body.some((item) => item.type === "addons");
  const steps =
    ctx.flow === "steps"
      ? checkoutWindowSteps(body, own, { ...ctx, addons }, ctx.skip).map((step) => step.blocks)
      : [body];
  const lines = steps.map((items) =>
    items.filter((item) => seen(item) && !isPinnedSummary(item)).map(name)
  );
  const pinned = body.find(isPinnedSummary);
  return pinned ? [...lines, [name(pinned)]] : lines;
}

/** The same from the rows of the editor. */
function listed(plan: OrderPlan, blocks: CheckoutBlock[], screen: CheckoutScenario): string[][] {
  const seen = (rows: OrderPlan["after"]) =>
    rows.filter((row) => !row.reason).map((row) => name(row.block));
  const button = resolveCheckoutScenario(
    setScreenBlocks(builtinCheckoutLayout("classic")!, screen, blocks),
    screen
  ).blocks.find((item) => item.type === "summary")!;
  const lines = plan.zones.map((zone) => seen(zone.rows));
  if (isPinnedSummary(button)) return [...lines, [name(button)]];
  lines[lines.length - 1].push(name(button), ...seen(plan.after));
  return lines;
}

const CASES = BUILTIN_CHECKOUT_LAYOUT_KEYS.flatMap((key) =>
  CHECKOUT_SCENARIOS.flatMap((screen) =>
    CHECKOUT_FLOWS.filter((flow) => flow === "single" || screen !== "balance_topup").map(
      (flow) => [key, screen, flow] as const
    )
  )
);

describe("the order of a screen", () => {
  it.each(CASES)("of %s, %s, %s is what the window draws, move by move", (key, screen, flow) => {
    const base = { ...builtinCheckoutLayout(key)!, flow };
    const start = screenBlocks(base, screen);
    const summary = start.findIndex((item) => item.type === "summary");
    // Own words and a divider in the middle, and a text below the button.
    const lists = [
      start,
      [
        ...start.slice(0, 2),
        text("сверху"),
        ...start.slice(2, summary),
        block("divider", "line"),
        ...start.slice(summary),
        text("снизу"),
      ],
    ];
    let moves = 0;
    const shops = [undefined, { tariffs: 1, periods: 1, description: true }];
    for (const [blocks, shop] of lists.flatMap((list) =>
      shops.map((shop) => [list, shop] as const)
    )) {
      const layout = setScreenBlocks(base, screen, blocks);
      const ctx = orderContext(resolveCheckoutScenario(layout, screen), shop);
      const plan = orderPlan(blocks, ctx);
      const before = drawn(layout, screen, ctx);
      expect(listed(plan, blocks, screen)).toEqual(before);
      for (const row of [...plan.zones.flatMap((zone) => zone.rows), ...plan.after]) {
        for (const direction of [-1, 1] as const) {
          const place = nextPlace(blocks, ctx, row.at, direction);
          expect(place !== null, `${name(row.block)} ${direction}`).toBe(
            direction < 0 ? row.up : row.down
          );
          if (place === null) continue;
          moves += 1;
          const next = moveRow(blocks, ctx, row.at, place);
          const after = drawn(setScreenBlocks(base, screen, next), screen, ctx);
          expect(after, `${name(row.block)} ${direction}`).not.toEqual(before);
          expect(listed(orderPlan(next, ctx), next, screen)).toEqual(after);
          // Only this row moved, and the list holds the blocks it held.
          const rest = (lines: string[][]) =>
            lines.map((line) => line.filter((item) => item !== name(row.block)));
          expect(rest(after)).toEqual(rest(before));
          const kept = blocks.filter((item) => item.view !== "hidden");
          expect(next.map(name).sort()).toEqual(kept.map(name).sort());
          expect(next.at(0)?.type).toBe("header");
        }
      }
    }
    expect(moves).toBeGreaterThan(0);
  });

  const ctx = (flow: CheckoutFlow, screen: CheckoutScenario = "first_purchase"): OrderContext => ({
    screen,
    flow,
    skip: true,
    tariffs: 3,
    periods: 3,
    description: true,
  });
  const rows = (plan: OrderPlan) =>
    plan.zones.map((zone) => zone.rows.map((row) => row.block.type));
  const LIST: CheckoutBlock[] = [
    block("header", "bar"),
    block("tariffs", "list"),
    block("periods", "list"),
    block("addons", "stepper"),
    block("methods", "list"),
    block("summary", "bar"),
  ];

  it("keeps a block in its step and lets own text into any", () => {
    const blocks = [...LIST.slice(0, 5), text("слова"), LIST[5]];
    const steps = ctx("steps");
    const plan = orderPlan(blocks, steps);
    expect(plan.zones.map((zone) => zone.id)).toEqual(["tariff", "period", "payment"]);
    expect(rows(plan)).toEqual([["tariffs"], ["periods", "addons"], ["methods", "text"]]);
    const indexOf = (type: CheckoutBlockType, list = blocks) =>
      list.findIndex((item) => item.type === type);
    const movable = plan.zones.flatMap((zone) => zone.rows).map((row) => [row.up, row.down]);
    expect(movable).toEqual([
      [false, false],
      [false, true],
      [true, false],
      [false, true],
      [true, false],
    ]);
    // Up from the last step to the very top, one visible move at a time.
    const seen: string[][][] = [];
    let list = blocks;
    for (;;) {
      const place = nextPlace(list, steps, indexOf("text", list), -1);
      if (place === null) break;
      list = moveRow(list, steps, indexOf("text", list), place);
      seen.push(rows(orderPlan(list, steps)));
    }
    expect(seen).toEqual([
      [["tariffs"], ["periods", "addons"], ["text", "methods"]],
      [["tariffs"], ["periods", "text", "addons"], ["methods"]],
      [["tariffs"], ["text", "periods", "addons"], ["methods"]],
      [["text", "tariffs"], ["periods", "addons"], ["methods"]],
    ]);
  });

  it("drops a row at the nearest place it may take", () => {
    const steps = ctx("steps");
    // Headings count: 0 "Tariff", 1 tariffs, 2 "Period", 3 periods, 4 addons, 5 "Payment", 6 methods.
    expect(nearestPlace(LIST, steps, 3, 0)).toBe(3);
    expect(nearestPlace(LIST, steps, 3, 6)).toBe(4);
    expect(nearestPlace(LIST, steps, 1, 6)).toBe(1);
    expect(moveRow(LIST, steps, 1, 6)).toBe(LIST);
    expect(nearestPlace(LIST, ctx("single"), 1, 6)).toBe(3);
  });

  it("jumps over rows nobody sees", () => {
    const blocks = [LIST[0], LIST[1], block("description", "plain"), ...LIST.slice(2)];
    const dark = { ...ctx("single"), description: false };
    const plan = orderPlan(blocks, dark);
    expect(plan.zones[0].rows.map((row) => row.reason)).toEqual([
      null,
      "description",
      null,
      null,
      null,
    ]);
    expect(plan.zones[0].rows[1]).toMatchObject({ up: false, down: false, hideable: true });
    const moved = moveRow(blocks, dark, 1, nextPlace(blocks, dark, 1, 1)!);
    expect(moved.map((item) => item.type).indexOf("tariffs")).toBeGreaterThan(
      moved.map((item) => item.type).indexOf("periods")
    );
  });

  it("says why a row is not in the window", () => {
    const reasons = (blocks: CheckoutBlock[], context: OrderContext) =>
      Object.fromEntries(
        orderPlan(blocks, context)
          .zones.flatMap((zone) => zone.rows)
          .filter((row) => row.reason)
          .map((row) => [row.block.type, row.reason])
      );
    const renewal = { ...ctx("single", "renewal"), tariffs: 1 };
    const own: CheckoutBlock = { ...LIST[1], current: "card" };
    const limits = block("limits", "list");
    expect(reasons([LIST[0], own, limits, ...LIST.slice(2)], renewal)).toEqual({
      limits: "limits_in_current",
    });
    expect(reasons(LIST, renewal)).toEqual({ tariffs: "tariff_sold" });
    expect(reasons(LIST, { ...renewal, skip: false })).toEqual({});
    expect(reasons(LIST, { ...ctx("single"), tariffs: 1 })).toEqual({ tariffs: "one_tariff" });
    const empty: CheckoutBlock = { type: "text", view: "plain", text: {} };
    expect(reasons([...LIST.slice(0, 5), empty, LIST[5]], ctx("steps"))).toEqual({
      text: "no_text",
    });
  });

  it("keeps the renewed tariff at the top of its step", () => {
    const blocks: CheckoutBlock[] = [
      LIST[0],
      LIST[2],
      { ...LIST[1], current: "row" },
      ...LIST.slice(3),
    ];
    const renewal = { ...ctx("steps", "renewal"), tariffs: 1 };
    const plan = orderPlan(blocks, renewal);
    expect(rows(plan)).toEqual([["tariffs", "periods", "addons"], ["methods"]]);
    expect(plan.zones[0].rows[0]).toMatchObject({ first: true, up: false, down: false });
    expect(orderPlan(blocks, { ...renewal, flow: "single" }).zones[0].rows[1]).toMatchObject({
      first: false,
      up: true,
      down: true,
    });
  });

  it("leaves what stands under an inline button and lets nothing new there", () => {
    const inline = [...LIST.slice(0, 5), block("summary", "inline"), text("под кнопкой")];
    const single = ctx("single");
    const plan = orderPlan(inline, single);
    expect(plan.after.map((row) => [row.block.type, row.up, row.down])).toEqual([
      ["text", true, false],
    ]);
    expect(nextPlace(inline, single, 4, 1)).toBeNull();
    const raised = moveRow(inline, single, 6, nextPlace(inline, single, 6, -1)!);
    expect(raised.map((item) => item.type).slice(-2)).toEqual(["text", "summary"]);
    // A pinned button has nothing under it: the customer sees the same text above.
    const pinned = [...inline.slice(0, 5), LIST[5], inline[6]];
    expect(orderPlan(pinned, single).after).toEqual([]);
    expect(rows(orderPlan(pinned, single))[0].at(-1)).toBe("text");
  });

  it("adds a block where the screen has it and takes it out again", () => {
    const single = ctx("single");
    expect(addableBlocks(LIST, "first_purchase")).toEqual([
      "description",
      "limits",
      "promo",
      "balance",
      "text",
      "divider",
    ]);
    const limits = addRow(LIST, single, "limits");
    expect(limits.blocks.map((item) => item.type).slice(1, 4)).toEqual([
      "tariffs",
      "limits",
      "periods",
    ]);
    expect(limits.blocks[2]).toEqual({ type: "limits", view: "list" });
    expect(removeRow(limits.blocks, single, 2)).toEqual(LIST);
    expect(removeRow(LIST, single, 1)).toBe(LIST);
    const words = addRow(LIST, single, "text");
    expect([words.key, words.blocks.at(-1)?.type]).toEqual(["text#0", "summary"]);
    // A hidden view is the same as no block: it is offered and replaced.
    const hidden = [...LIST.slice(0, 2), block("limits", "hidden"), ...LIST.slice(2)];
    expect(addableBlocks(hidden, "first_purchase")).toContain("limits");
    expect(orderKey(hidden, single)).toBe(orderKey(LIST, single));
    expect(addRow(hidden, single, "limits").blocks).toEqual(limits.blocks);
  });

  it("draws text before a tariff nobody chooses where the window does", () => {
    const one = { ...ctx("steps"), tariffs: 1 };
    const limits = block("limits", "list");
    const about = block("description", "plain");
    const blocks = [LIST[0], limits, about, ...LIST.slice(1)];
    const plan = orderPlan(blocks, one);
    const seen = plan.zones[0].rows.filter((row) => !row.reason).map((row) => row.block.type);
    const layout = { ...builtinCheckoutLayout("steps")!, blocks };
    expect(drawn(layout, "first_purchase", one)[0].map((item) => item.split(":")[0])).toEqual(seen);
    expect(seen.slice(0, 2)).toEqual(["description", "limits"]);
  });

  it("puts a block back to its place with its look and words", () => {
    const single = ctx("single");
    const promo: CheckoutBlock = { type: "promo", view: "row", label: { ru: "Есть код?" } };
    const words = text("слова");
    const blocks = [LIST[0], promo, words, ...LIST.slice(1)];
    const memory = removedBlock(blocks, single, 1);
    const without = removeRow(blocks, single, 1);
    expect(addRow(without, single, "promo", memory).blocks).toEqual(blocks);
    // The block after it is gone or moved: it stands before the next one that stayed.
    const fewer = without.filter((item) => item !== words);
    expect(addRow(fewer, single, "promo", memory).blocks[1]).toEqual(promo);
  });
});
