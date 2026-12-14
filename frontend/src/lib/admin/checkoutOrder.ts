/**
 * The order of a checkout screen as its window draws it: what is fixed at the top
 * and the bottom, what stands between them, step by step when the purchase goes in
 * steps, and where each of those rows can go.
 *
 * Nothing here repeats the window's rules: every place a row could take is tried
 * through the grouping the window itself uses (`checkoutWindowSteps`), and only those
 * are offered that change what the customer sees and leave the other rows alone.
 */
import {
  CHECKOUT_SCENARIO_BLOCKS,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutFlow,
  type CheckoutScenario,
} from "$lib/checkout/layout";
import {
  previewCheckoutPlans,
  previewDefaultTariff,
  type CheckoutPreviewTariffs,
} from "$lib/checkout/previewTariffs";
import {
  checkoutStepOf,
  checkoutWindowSteps,
  isPinnedSummary,
  requiredBlocksFor,
  type CheckoutStepId,
  type ResolvedCheckout,
  type ResolvedCheckoutBlock,
} from "$lib/checkout/resolve";
import { sameValue } from "./checkoutLayoutEditor";
import {
  blockKeys,
  blockView,
  isHiddenBlock,
  isRepeatableBlock,
  newBlock,
  showsCurrentTariff,
  skipsSingleChoice,
} from "./checkoutLayoutEditorBlocks";

/** What decides how a screen's blocks are drawn, besides the blocks themselves. */
export type OrderContext = {
  screen: CheckoutScenario;
  flow: CheckoutFlow;
  /** A step or a block with a single choice is left out. */
  skip: boolean;
  /** How many tariffs and periods there are to choose between. */
  tariffs: number;
  periods: number;
  /** The store has a description and shows it. */
  description: boolean;
};

/** What the shop sells, where it is known. */
export type OrderShop = { tariffs: number; periods: number; description: boolean };
const USUAL_SHOP: OrderShop = { tariffs: 3, periods: 3, description: true };

/** The catalog as the preview draws it: demo tariffs stand in for an empty one. */
export function orderShop(
  catalog: CheckoutPreviewTariffs | null | undefined,
  description: boolean
): OrderShop {
  const plans = previewCheckoutPlans(catalog);
  if (!plans.length) return { ...USUAL_SHOP, description };
  const bought = previewDefaultTariff(catalog);
  return {
    tariffs: new Set(plans.map((plan) => plan.tariff_key)).size,
    periods: plans.filter((plan) => plan.tariff_key === bought).length,
    description,
  };
}

export function orderContext(
  resolved: Pick<ResolvedCheckout, "scenario" | "flow" | "skip_single_choice" | "blocks">,
  shop: OrderShop = USUAL_SHOP
): OrderContext {
  const screen = resolved.scenario;
  // A renewal keeps its tariff; a change offers every tariff but the customer's own.
  const others = (shop.tariffs > 1 ? shop : USUAL_SHOP).tariffs - 1;
  const tariffs = screen === "renewal" ? 1 : screen === "tariff_change" ? others : shop.tariffs;
  return {
    screen,
    flow: resolved.flow,
    skip: resolved.skip_single_choice && skipsSingleChoice(screen, resolved.blocks),
    tariffs: Math.max(1, tariffs),
    periods: screen === "tariff_change" || screen === "addon" ? 0 : shop.periods,
    description: shop.description,
  };
}

/** Why a row of the list is not in the window right now. */
export type UnseenReason =
  "description" | "limits_in_current" | "no_text" | "tariff_sold" | "one_tariff";

function unseenReason(
  block: CheckoutBlock,
  ownTariff: boolean,
  ctx: OrderContext
): UnseenReason | null {
  if (block.type === "description" && !ctx.description) return "description";
  if (block.type === "text" && !Object.values(block.text || {}).some((text) => text?.trim())) {
    return "no_text";
  }
  if (block.type === "limits" && ownTariff) return "limits_in_current";
  // A poster names the only tariff over its picture; steps name it with the period.
  const poster = blockView(block, ctx.screen) === "poster" && ctx.flow === "single";
  if (block.type === "tariffs" && !ownTariff && !poster && ctx.skip && ctx.tariffs < 2) {
    return ctx.screen === "renewal" ? "tariff_sold" : "one_tariff";
  }
  return null;
}

/** A block of the list that has a row; `at` is its index in the stored list. */
type Entry = { block: CheckoutBlock; at: number; reason: UnseenReason | null; own: boolean };
export type OrderZoneId = CheckoutStepId | "all";
type Zone = { id: OrderZoneId; entries: Entry[] };
/** `after`: what stands under a pay button that scrolls with the window. */
type Arrangement = { zones: Zone[]; after: Entry[] };

function entriesOf(blocks: readonly CheckoutBlock[], ctx: OrderContext): Entry[] {
  const allowed = CHECKOUT_SCENARIO_BLOCKS[ctx.screen];
  const own = blocks.some((block) => showsCurrentTariff(block, ctx.screen));
  return blocks.flatMap((block, at) =>
    block.type === "header" || !allowed.includes(block.type) || isHiddenBlock(block)
      ? []
      : [
          {
            block,
            at,
            reason: unseenReason(block, own, ctx),
            own: own && block.type === "tariffs",
          },
        ]
  );
}

function arrange(entries: readonly Entry[], ctx: OrderContext): Arrangement {
  const seen = entries.filter((entry) => !entry.reason);
  const button = seen.find((entry) => entry.block.type === "summary");
  const pinned =
    !button || isPinnedSummary({ ...button.block, view: blockView(button.block, ctx.screen) });
  const zones: Zone[] = [];
  const after: Entry[] = [];
  let below = false;
  const place = (zone: Zone, list: readonly Entry[]) => {
    for (const entry of list) {
      if (entry === button) below = !pinned;
      else (below ? after : zone.entries).push(entry);
    }
    zones.push(zone);
  };
  if (ctx.flow === "steps") {
    const resolved = new Map<ResolvedCheckoutBlock, Entry>();
    // A tariff there is no choice of is not drawn, yet text before it goes to its step.
    for (const entry of entries) {
      if (entry.reason && entry.block.type !== "tariffs") continue;
      const view = blockView(entry.block, ctx.screen);
      resolved.set({ ...entry.block, view, id: String(entry.at) }, entry);
    }
    const drawn = [...resolved.keys()];
    const own = drawn.find((block) => resolved.get(block)?.own);
    const addons = drawn.some((block) => block.type === "addons");
    const choices = { tariffs: ctx.tariffs, periods: ctx.periods, addons };
    for (const step of checkoutWindowSteps(drawn, own, choices, ctx.skip)) {
      place(
        { id: step.id, entries: [] },
        step.blocks.map((block) => resolved.get(block)!).filter((entry) => !entry.reason)
      );
    }
  } else {
    place({ id: "all", entries: [] }, seen);
  }
  // Rows the customer does not see keep their place in the list between those he does.
  const rank = new Map(entries.map((entry, index) => [entry, index]));
  for (const entry of entries.filter((item) => item.reason)) {
    const step = checkoutStepOf(entry.block.type) ?? stepBelow(entries, entry);
    const zone = zones.find((item) => item.id === step) || zones[step ? 0 : zones.length - 1];
    const above = zone.entries.filter((item) => rank.get(item)! < rank.get(entry)!).at(-1);
    zone.entries.splice(above ? zone.entries.indexOf(above) + 1 : 0, 0, entry);
  }
  return { zones, after };
}

/** The step of the first block below that has one: text goes along with it. */
function stepBelow(entries: readonly Entry[], entry: Entry): CheckoutStepId | null {
  for (const item of entries.slice(entries.indexOf(entry) + 1)) {
    const step = item.reason ? null : checkoutStepOf(item.block.type);
    if (step) return step;
  }
  return null;
}

/** What the customer sees, as a comparable line; `without` leaves one row out. */
function drawnKey({ zones, after }: Arrangement, without?: Entry): string {
  const line = (entries: readonly Entry[]) =>
    entries
      .filter((entry) => !entry.reason && entry !== without)
      .map((entry) => entry.at)
      .join(",");
  return [...zones.map((zone) => `${zone.id}:${line(zone.entries)}`), `/${line(after)}`].join("|");
}

/** The list written down the way it is drawn: steps one after another, the button last. */
function flatten(entries: readonly Entry[], ctx: OrderContext): Entry[] {
  const arrangement = arrange(entries, ctx);
  const button = entries.filter((entry) => entry.block.type === "summary");
  const flat = [
    ...arrangement.zones.flatMap((zone) => zone.entries),
    ...button,
    ...arrangement.after,
  ];
  // A text at the very end of an early step has no such line: the list stays as it is.
  return drawnKey(arrange(flat, ctx)) === drawnKey(arrangement) ? flat : [...entries];
}

/**
 * Back to the stored list. Blocks without a row go where they mean nothing: the
 * header first, those of other screens before the button. A hidden view is the same
 * as no block at all.
 */
function stored(
  entries: readonly Entry[],
  blocks: readonly CheckoutBlock[],
  ctx: OrderContext
): CheckoutBlock[] {
  const allowed = CHECKOUT_SCENARIO_BLOCKS[ctx.screen];
  const headers = blocks.filter((block) => block.type === "header");
  const foreign = blocks.filter((block) => !allowed.includes(block.type));
  const list = entries.map((entry) => entry.block);
  const button = list.findIndex((block) => block.type === "summary");
  const end = button < 0 ? list.length : button;
  return [...headers, ...list.slice(0, end), ...foreign, ...list.slice(end)];
}

/** Places a row can take, in the order of the window; the current one is among them. */
type Slot = { key: string; entries: Entry[]; place: number; current: boolean };

/** The place of a row among headings and rows, as the list on screen counts them. */
function placeOf({ zones }: Arrangement, entry: Entry): number {
  let place = 0;
  for (const zone of zones) {
    if (zone.id !== "all") place += 1;
    const index = zone.entries.indexOf(entry);
    if (index >= 0) return place + index;
    place += zone.entries.length;
  }
  return -1;
}

function slotsOf(entries: readonly Entry[], entry: Entry, ctx: OrderContext): Slot[] {
  const now = arrange(entries, ctx);
  const pinnedOwn = entry.own && ctx.flow === "steps";
  if (entry.reason || pinnedOwn || entry.block.type === "summary") return [];
  const others = drawnKey(now, entry);
  const currentKey = drawnKey(now);
  const rest = entries.filter((item) => item !== entry);
  const slots = new Map<string, Slot>();
  for (let index = 0; index <= rest.length; index += 1) {
    const next = [...rest.slice(0, index), entry, ...rest.slice(index)];
    const drawn = arrange(next, ctx);
    const key = drawnKey(drawn);
    if (slots.has(key) || drawnKey(drawn, entry) !== others) continue;
    const current = key === currentKey;
    const place = placeOf(drawn, entry);
    // Nothing new goes under the pay button; what is there may leave it.
    if (place < 0 && !current) continue;
    slots.set(key, { key, entries: current ? [...entries] : next, place, current });
  }
  const last = Number.MAX_SAFE_INTEGER;
  return [...slots.values()].sort(
    (a, b) => (a.place < 0 ? last : a.place) - (b.place < 0 ? last : b.place)
  );
}

export type OrderRow = {
  block: CheckoutBlock;
  /** What it is, whatever place it has (`blockKeys`). */
  key: string;
  /** Index in the stored list. */
  at: number;
  /** Which of the blocks of its type it is, from the top of the window. */
  ordinal: number;
  reason: UnseenReason | null;
  /** The renewed tariff by steps: always first in its step. */
  first: boolean;
  hideable: boolean;
  up: boolean;
  down: boolean;
};
export type OrderZone = { id: OrderZoneId; rows: OrderRow[] };
export type OrderPlan = {
  zones: OrderZone[];
  after: OrderRow[];
  header: number;
  button: number;
};

/** The rows of a screen's order, as the window draws them. */
export function orderPlan(blocks: readonly CheckoutBlock[], ctx: OrderContext): OrderPlan {
  const entries = flatten(entriesOf(blocks, ctx), ctx);
  const { zones, after } = arrange(entries, ctx);
  const required = requiredBlocksFor(ctx.screen);
  const counted = new Map<CheckoutBlockType, number>();
  const keys = blockKeys(blocks);
  const row = (entry: Entry): OrderRow => {
    const slots = slotsOf(entries, entry, ctx);
    const current = slots.findIndex((slot) => slot.current);
    const ordinal = counted.get(entry.block.type) ?? 0;
    counted.set(entry.block.type, ordinal + (entry.reason ? 0 : 1));
    return {
      block: entry.block,
      key: keys[entry.at],
      at: entry.at,
      ordinal,
      reason: entry.reason,
      first: entry.own && ctx.flow === "steps",
      hideable: !required.includes(entry.block.type),
      up: current > 0,
      down: current >= 0 && current < slots.length - 1,
    };
  };
  return {
    zones: zones.map((zone) => ({ id: zone.id, rows: zone.entries.map(row) })),
    after: after.map(row),
    header: blocks.findIndex((block) => block.type === "header"),
    button: blocks.findIndex((block) => block.type === "summary"),
  };
}

function withSlots<T>(
  blocks: readonly CheckoutBlock[],
  ctx: OrderContext,
  at: number,
  use: (slots: Slot[]) => T
): T {
  const entries = flatten(entriesOf(blocks, ctx), ctx);
  const entry = entries.find((item) => item.at === at);
  return use(entry ? slotsOf(entries, entry, ctx) : []);
}

/** The place one step up or down takes a row to, or null when there is none. */
export function nextPlace(
  blocks: readonly CheckoutBlock[],
  ctx: OrderContext,
  at: number,
  direction: 1 | -1
): number | null {
  return withSlots(blocks, ctx, at, (slots) => {
    const target = slots[slots.findIndex((slot) => slot.current) + direction];
    return slots.length && target ? target.place : null;
  });
}

/** The allowed place nearest to where a row is dropped. */
export function nearestPlace(
  blocks: readonly CheckoutBlock[],
  ctx: OrderContext,
  at: number,
  wanted: number
): number | null {
  return withSlots(blocks, ctx, at, (slots) => {
    const places = slots.filter((slot) => slot.place >= 0).map((slot) => slot.place);
    if (!places.length) return null;
    return places.reduce((best, place) =>
      Math.abs(place - wanted) < Math.abs(best - wanted) ? place : best
    );
  });
}

/** The list with a row moved to one of its places; the same list when it cannot go there. */
export function moveRow(
  blocks: CheckoutBlock[],
  ctx: OrderContext,
  at: number,
  place: number
): CheckoutBlock[] {
  return withSlots(blocks, ctx, at, (slots) => {
    const slot = slots.find((item) => item.place === place);
    if (!slot || slot.current) return blocks;
    return stored(flatten(slot.entries, ctx), blocks, ctx);
  });
}

/** Takes a row out of the window; a block the screen cannot be paid without stays. */
export function removeRow(blocks: CheckoutBlock[], ctx: OrderContext, at: number): CheckoutBlock[] {
  const block = blocks[at];
  if (!block || requiredBlocksFor(ctx.screen).includes(block.type)) return blocks;
  const rest = blocks.filter((_, index) => index !== at);
  return stored(flatten(entriesOf(rest, ctx), ctx), rest, ctx);
}

/** A block taken out of the window and the blocks that stood after it. */
export type RemovedBlock = { block: CheckoutBlock; next: CheckoutBlock[] };

export function removedBlock(
  blocks: readonly CheckoutBlock[],
  ctx: OrderContext,
  at: number
): RemovedBlock {
  const list = flatten(entriesOf(blocks, ctx), ctx);
  const place = list.findIndex((entry) => entry.at === at);
  return { block: blocks[at], next: list.slice(place + 1).map((entry) => entry.block) };
}

/** What the "Add" line offers: single blocks that are not in the window, text and dividers. */
export function addableBlocks(
  blocks: readonly CheckoutBlock[],
  screen: CheckoutScenario
): CheckoutBlockType[] {
  const types = CHECKOUT_SCENARIO_BLOCKS[screen].filter(
    (type) =>
      !isRepeatableBlock(type) &&
      !requiredBlocksFor(screen).includes(type) &&
      !blocks.some((block) => block.type === type && !isHiddenBlock(block))
  );
  return [...types, ...CHECKOUT_SCENARIO_BLOCKS[screen].filter(isRepeatableBlock)];
}

/**
 * Puts a block into the window: one that was there before to its place, as it looked;
 * another single one where the screen has it by default, text and dividers right above
 * the button. Returns the list and the key of the new block.
 */
export function addRow(
  blocks: CheckoutBlock[],
  ctx: OrderContext,
  type: CheckoutBlockType,
  removed?: RemovedBlock
): { blocks: CheckoutBlock[]; key: string } {
  const block = removed ? { ...removed.block } : newBlock(type);
  const rest = blocks.filter((item) => isRepeatableBlock(type) || item.type !== type);
  const order = CHECKOUT_SCENARIO_BLOCKS[ctx.screen];
  const button = rest.findIndex((item) => item.type === "summary");
  const end = button < 0 ? rest.length : button;
  const next = isRepeatableBlock(type)
    ? -1
    : rest.findIndex(
        (item, index) =>
          index < end &&
          item.type !== "header" &&
          !isRepeatableBlock(item.type) &&
          order.indexOf(item.type) > order.indexOf(type)
      );
  const followed = (removed?.next || [])
    .map((after) =>
      rest.findIndex((item) =>
        isRepeatableBlock(after.type) ? sameValue(item, after) : item.type === after.type
      )
    )
    .find((place) => place >= 0);
  const index = followed ?? (next < 0 ? end : next);
  const full = [...rest.slice(0, index), block, ...rest.slice(index)];
  const list = stored(flatten(entriesOf(full, ctx), ctx), full, ctx);
  return { blocks: list, key: blockKeys(list)[list.indexOf(block)] };
}

/**
 * Order and composition as a comparable line, whatever is seen now and whatever the
 * blocks look like: two lists with the same line are drawn in the same order.
 */
export function orderKey(blocks: readonly CheckoutBlock[], ctx: OrderContext): string {
  const { zones, after } = arrange(entriesOf(blocks, ctx), ctx);
  const line = (entries: readonly Entry[]) => entries.map((entry) => entry.block.type).join(",");
  return [...zones.map((zone) => line(zone.entries)), `/${line(after)}`].join("|");
}
