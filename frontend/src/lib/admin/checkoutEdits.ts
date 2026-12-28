/**
 * A template while it is edited: the template itself and what the owner changed in the
 * blocks of every screen but purchase.
 *
 * A stored list cannot tell an owner's choice from purchase's, so the choices are kept
 * beside it as long as the editor is open. Every list is written anew from them and
 * from purchase as it is now: whatever way purchase took, the same choices over the
 * same purchase give the same screen.
 */
import { withSpecialStyle, type CheckoutSpecialStyle } from "$lib/checkout/specialStyle";
import {
  CHECKOUT_SCENARIOS,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutLayout,
  type CheckoutScenario,
} from "$lib/checkout/layout";
import { cloneValue, sameValue } from "$lib/builder/draft";
import { blockKeys, cardFacts, isRepeatableBlock } from "./checkoutLayoutEditorBlocks";
import {
  BASE_SCREEN,
  asPurchase,
  counterpart,
  openedLayout,
  patchScreen,
  purchaseBlocks,
  sameOrder,
  screenBlocks,
  screenOverride,
  screenSettings,
  shownBlocks,
  withoutLegacyScreenStyle,
  withoutTabSettings,
  writeOverride,
  type CheckoutEditorTab,
  type CheckoutScreenPatch,
} from "./checkoutScreens";

/** Changed options of a block; a cleared one is there as `undefined`. */
type Look = Record<string, unknown>;

/** A block in an order of the screen's own. */
type OrderItem = {
  /** The block itself, or how it looks when purchase does not have it. */
  block: CheckoutBlock;
  /** It repeats nothing of purchase: own words, or a block purchase did not have. */
  own: boolean;
};

type ScreenEdits = {
  /** The screen's own order and set of blocks; null repeats purchase's. */
  order: OrderItem[] | null;
  looks: Record<string, Look>;
  /** Blocks an older template hides while it repeats the rest of purchase. */
  hide: CheckoutBlockType[];
};

export type EditedTemplate = {
  layout: CheckoutLayout;
  edits: Partial<Record<CheckoutScenario, ScreenEdits>>;
};

// ---------------------------------------------------------------------------
// Looks

/** An option with its default in place of nothing, so that both count as one value. */
function option(block: CheckoutBlock, name: string): unknown {
  if (name === "show" && block.type === "tariffs") return cardFacts(block);
  if (name === "per_month") return block.per_month ?? true;
  const value = (block as Look)[name];
  if (value === undefined || value === false || value === "none") return null;
  if (typeof value === "object" && value && !Object.keys(value).length) return null;
  return value;
}

/** The options in which `block` is not like `other`, with the block's values. */
function lookOver(block: CheckoutBlock, other: CheckoutBlock): Look {
  const names = new Set([...Object.keys(block), ...Object.keys(other)]);
  names.delete("type");
  const changed = [...names].filter((name) => !sameValue(option(block, name), option(other, name)));
  return Object.fromEntries(changed.map((name) => [name, (block as Look)[name]]));
}

function dressed(block: CheckoutBlock, look: Look | undefined): CheckoutBlock {
  if (!look || !Object.keys(look).length) return block;
  const entries = Object.entries({ ...block, ...look }).filter(([, value]) => value !== undefined);
  return Object.fromEntries(entries) as CheckoutBlock;
}

// ---------------------------------------------------------------------------
// Lists

function shownPurchase(layout: CheckoutLayout, screen: CheckoutScenario): CheckoutBlock[] {
  return shownBlocks(purchaseBlocks(layout, screen), screen);
}

const ofType = (blocks: readonly CheckoutBlock[], type: CheckoutBlockType) =>
  blocks.find((block) => block.type === type);

function sameList(left: readonly CheckoutBlock[], right: readonly CheckoutBlock[]): boolean {
  return (
    left.length === right.length &&
    left.every(
      (block, index) =>
        block.type === right[index].type && !Object.keys(lookOver(block, right[index])).length
    )
  );
}

/** A screen's blocks: the owner's choices over purchase as it is now. */
function drawnList(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  { order, looks, hide }: ScreenEdits
): CheckoutBlock[] {
  const purchase = shownPurchase(layout, screen);
  if (order) {
    return order.map(({ block, own }) =>
      own ? block : dressed(ofType(purchase, block.type) ?? block, looks[block.type])
    );
  }
  const keys = blockKeys(purchase);
  return purchase
    .map((block, index) => dressed(block, looks[keys[index]]))
    .filter((block) => !hide.includes(block.type));
}

function isEmpty({ order, looks, hide }: ScreenEdits): boolean {
  return !order && !hide.length && !Object.keys(looks).length;
}

/** Writes the list of one screen; one that reads like purchase's is not kept. */
function written(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  edits: ScreenEdits | undefined
): CheckoutLayout {
  const { blocks: before, hide: _hide, ...rest } = screenOverride(layout, screen);
  if (!edits) return writeOverride(layout, screen, rest);
  const { order, looks, hide } = edits;
  if (!order && !Object.keys(looks).length) return writeOverride(layout, screen, { ...rest, hide });
  const list = drawnList(layout, screen, edits);
  if (sameList(list, shownPurchase(layout, screen))) return writeOverride(layout, screen, rest);
  const blocks = before && sameValue(before, list) ? before : list;
  return writeOverride(layout, screen, { ...rest, blocks });
}

function withEdits(
  { layout, edits }: EditedTemplate,
  screen: CheckoutScenario,
  next: ScreenEdits
): EditedTemplate {
  const { [screen]: _before, ...others } = edits;
  const mine = isEmpty(next) ? undefined : next;
  return {
    layout: written(layout, screen, mine),
    edits: mine ? { ...others, [screen]: mine } : others,
  };
}

/** Purchase has new blocks: every list of another screen is written over them. */
function overPurchase(template: EditedTemplate, blocks: CheckoutBlock[]): EditedTemplate {
  const screens = Object.keys(template.edits) as CheckoutScenario[];
  return {
    ...template,
    layout: screens.reduce((layout, screen) => written(layout, screen, template.edits[screen]), {
      ...template.layout,
      blocks,
    }),
  };
}

// ---------------------------------------------------------------------------
// What was changed

const NOTHING: ScreenEdits = { order: null, looks: {}, hide: [] };

/** How the blocks of a list look other than purchase's, each against its counterpart. */
function readLooks(
  list: readonly CheckoutBlock[],
  purchase: readonly CheckoutBlock[]
): Record<string, Look> {
  const theirs = new Map(blockKeys(purchase).map((key, index) => [key, purchase[index]]));
  const keys = blockKeys(list);
  return withoutNothing(
    Object.fromEntries(
      list.map((block, at) => [keys[at], lookOver(block, theirs.get(keys[at]) ?? block)])
    )
  );
}

/** Reads a whole list as choices over purchase: all that is not like purchase's. */
function readList(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  list: readonly CheckoutBlock[]
): ScreenEdits {
  const purchase = shownPurchase(layout, screen);
  // By the lists themselves, not by what the window makes of them: steps may draw two
  // orders alike, and they differ again on one screen.
  const alike =
    list.length === purchase.length && list.every(({ type }, at) => type === purchase[at].type);
  if (alike) return { ...NOTHING, looks: readLooks(list, purchase) };
  const order = list.map((block) => ({
    block,
    own: isRepeatableBlock(block.type) || !ofType(purchase, block.type),
  }));
  const looks = order
    .filter((item) => !item.own)
    .map(({ block }) => [block.type, lookOver(block, ofType(purchase, block.type)!)] as const);
  return { order, looks: withoutNothing(Object.fromEntries(looks)), hide: [] };
}

function withoutNothing(looks: Record<string, Look>): Record<string, Look> {
  return Object.fromEntries(Object.entries(looks).filter(([, look]) => Object.keys(look).length));
}

/**
 * A stored template as the editor opens it (`openedLayout`) and what its screens
 * changed. The lists are written the way every later change writes them: a change put
 * back leaves the template as it was opened, and a list that reads like purchase's is
 * gone (the server used to write one for every tariff change). Own words are read too:
 * a screen that repeats purchase has none, so a list with them stays.
 */
export function openTemplate(stored: CheckoutLayout): EditedTemplate {
  let layout = openedLayout(stored);
  const edits: EditedTemplate["edits"] = {};
  for (const screen of CHECKOUT_SCENARIOS) {
    const { blocks, hide } = screenOverride(layout, screen);
    if (screen === BASE_SCREEN) continue;
    const mine = blocks?.length
      ? readList(layout, screen, shownBlocks(screenBlocks(layout, screen), screen))
      : { ...NOTHING, hide: hide || [] };
    if (!isEmpty(mine)) edits[screen] = mine;
    layout = written(layout, screen, edits[screen]);
  }
  return { layout, edits };
}

/** Which block of the list before each one was: own words are found by what they are. */
function matched(before: readonly CheckoutBlock[], after: readonly CheckoutBlock[]): number[] {
  const free = new Set(before.keys());
  const found = after.map(() => -1);
  const rules: ((left: CheckoutBlock, right: CheckoutBlock) => boolean)[] = [
    (left, right) => left === right,
    (left, right) => sameValue(left, right),
    // What is left was changed in its place: the order of the rest still holds.
    (left, right) => left.type === right.type,
  ];
  for (const rule of rules) {
    after.forEach((block, index) => {
      if (found[index] >= 0) return;
      const at = [...free].find((item) => rule(before[item], block));
      if (at === undefined) return;
      found[index] = at;
      free.delete(at);
    });
  }
  return found;
}

/**
 * Takes an edited list of a screen. On purchase it is the template's; elsewhere it is
 * read against the list before it: an option that changed is the owner's choice, and no
 * choice any more when it is set to what purchase has. The same holds for the order.
 */
export function editBlocks(
  template: EditedTemplate,
  screen: CheckoutScenario,
  blocks: CheckoutBlock[]
): EditedTemplate {
  if (screen === BASE_SCREEN) return overPurchase(template, blocks);
  const { layout } = template;
  const edits = template.edits[screen] ?? NOTHING;
  const purchase = shownPurchase(layout, screen);
  const before = shownBlocks(screenBlocks(layout, screen), screen);
  const list = shownBlocks(blocks, screen);
  const from = matched(before, list);
  const moved = list.length !== before.length || from.some((at, index) => at !== index);

  const looks = { ...edits.looks };
  const keys = blockKeys(before);
  // The rows of an own order stand as the list before does.
  const items = list.map((block, index): OrderItem => {
    const known = edits.order?.[from[index]];
    const theirs = isRepeatableBlock(block.type) ? undefined : ofType(purchase, block.type);
    if (!known) return { block, own: !theirs };
    const changed = lookOver(block, before[from[index]]);
    // What it repeats of purchase stays unsaid: only a changed option is written down.
    const next = known.own ? block : dressed(known.block, changed);
    return { block: next, own: known.own && !(theirs && sameList([block], [theirs])) };
  });
  list.forEach((block, index) => {
    const was = before[from[index]];
    if (items[index].own && (edits.order || !isRepeatableBlock(block.type))) return;
    const key = was ? keys[from[index]] : block.type;
    const theirs = purchase[blockKeys(purchase).indexOf(key)];
    // A block that comes back is purchase's again, with what was chosen for it here.
    if (!was) return;
    const look = { ...looks[key] };
    for (const [name, value] of Object.entries(lookOver(block, was))) {
      if (theirs && sameValue(option(block, name), option(theirs, name))) delete look[name];
      else look[name] = value;
    }
    looks[key] = look;
  });

  let { order, hide } = edits;
  if (moved && sameOrder(layout, screen, list, purchase)) {
    // Purchase's order again: what was the screen's own may still look its own way.
    const read = readLooks(list, purchase);
    items.forEach(({ own }, index) => {
      const key = blockKeys(list)[index];
      if (own && read[key]) looks[key] = read[key];
    });
    order = null;
    hide = [];
  } else if (moved || order) {
    for (const key of Object.keys(looks)) if (key.includes("#")) delete looks[key];
    order = items;
    if (moved) hide = [];
  }
  return withEdits(template, screen, { order, looks: withoutNothing(looks), hide });
}

/** Changes what is not a block: the name, the looks of tariffs. */
export function editShared(
  template: EditedTemplate,
  patch: Pick<Partial<CheckoutLayout>, "name" | "tariffs">
): EditedTemplate {
  return { ...template, layout: { ...template.layout, ...patch } };
}

/** Changes the settings of a screen (`patchScreen`). */
export function editSettings(
  template: EditedTemplate,
  screen: CheckoutScenario,
  patch: CheckoutScreenPatch
): EditedTemplate {
  return { ...template, layout: patchScreen(template.layout, screen, patch) };
}

/** Takes one tab of a screen back to purchase and leaves the other tabs as they are. */
export function resetTab(
  template: EditedTemplate,
  screen: CheckoutScenario,
  tab: CheckoutEditorTab
): EditedTemplate {
  if (screen === BASE_SCREEN) return template;
  const next = { ...template, layout: withoutTabSettings(template.layout, screen, tab) };
  const edits = template.edits[screen];
  if (!edits || tab === "window" || tab === "behave") return next;
  const purchase = shownPurchase(next.layout, screen);
  const theirs = (item: OrderItem) =>
    isRepeatableBlock(item.block.type) ? undefined : ofType(purchase, item.block.type);
  if (tab === "look") {
    const list = edits.order?.map((item) => item.block) ?? [];
    const alike = sameOrder(next.layout, screen, list, purchase);
    const order = edits.order?.map((item) => {
      if (theirs(item)) return { ...item, own: false };
      // A divider where purchase has one looks like it; elsewhere it is the screen's own.
      const divider = alike ? counterpart(purchase, list, item.block) : undefined;
      return divider ? { ...item, block: divider } : item;
    });
    return withEdits(next, screen, { ...edits, order: order ?? null, looks: {} });
  }
  // Purchase's blocks, each of them looking as it does on this screen.
  const looks = Object.fromEntries(
    Object.entries(edits.looks).filter(([key]) => blockKeys(purchase).includes(key))
  );
  for (const item of edits.order || []) {
    const block = item.own && theirs(item);
    if (block) looks[item.block.type] = lookOver(item.block, block);
  }
  return withEdits(next, screen, { order: null, looks: withoutNothing(looks), hide: [] });
}

/**
 * Gives one screen the design of the same screen in another template. Everything stays
 * editable afterwards, and what purchase has too is not written down again. Tariff
 * pictures and colours stay.
 */
export function takeScreenFrom(
  template: EditedTemplate,
  screen: CheckoutScenario,
  source: CheckoutLayout
): EditedTemplate {
  const base = screen === BASE_SCREEN;
  const { [screen]: _edits, ...others } = template.edits;
  const cleared = base ? template : { layout: asPurchase(template.layout, screen), edits: others };
  const blocks = shownBlocks(cloneValue(screenBlocks(source, screen)), screen);
  const settled = editSettings(cleared, screen, screenSettings(source, screen));
  // The list is taken as a list: steps may draw it like purchase's, one screen does not.
  return base
    ? editBlocks(settled, screen, blocks)
    : withEdits(settled, screen, readList(settled.layout, screen, blocks));
}

/** The window's own look over the theme's: the fields of schema 1 follow it. */
export function editSpecialStyle(
  template: EditedTemplate,
  special: CheckoutSpecialStyle
): EditedTemplate {
  return { ...template, layout: withSpecialStyle(template.layout, special) };
}

/** Drops the look a screen kept of its own from schema 1: the template's shows. */
export function dropScreenStyle(
  template: EditedTemplate,
  screen: CheckoutScenario
): EditedTemplate {
  return { ...template, layout: withoutLegacyScreenStyle(template.layout, screen) };
}
