/**
 * The screens of a template in the editor. Purchase is the template itself; every
 * other screen repeats it and holds only what its owner changed there: one field of
 * `scenarios[<screen>]` for one setting, and none once the value is set to purchase's.
 *
 * Order and look live in one list (`blocks`), yet they differ and go back to purchase
 * separately: `checkoutEdits.ts` keeps what was changed and writes the lists.
 */
import {
  CHECKOUT_DESKTOP_WINDOWS,
  CHECKOUT_SCENARIO_BLOCKS,
  CHECKOUT_SCENARIO_FLOWS,
  CHECKOUT_SCENARIOS,
  type CheckoutBackdrop,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutDesktopWindow,
  type CheckoutFlow,
  type CheckoutLayout,
  type CheckoutScenario,
  type CheckoutScenarioOverride,
  type CheckoutSurface,
  type CheckoutTypography,
} from "$lib/checkout/layout";
import {
  inheritedScreenBlocks,
  requiredBlocksFor,
  resolveCheckoutScenario,
  withRequiredBlocks,
  withScreenBlocks,
  type ResolvedCheckout,
} from "$lib/checkout/resolve";
import { builtinGlassName } from "$lib/appearance/art/pictures";
import { cloneValue, sameValue } from "$lib/builder/draft";
import {
  blockLook,
  cardFacts,
  hasLead,
  isHiddenBlock,
  isRepeatableBlock,
  offersCardAlign,
  showsCurrentTariff,
  skipsSingleChoice,
  withoutEmpty,
} from "./checkoutLayoutEditorBlocks";
import { orderContext, orderKey } from "./checkoutOrder";

/** The first purchase screen: its settings are the template's own fields. */
export const BASE_SCREEN: CheckoutScenario = "first_purchase";

/**
 * "template" holds what every screen shares (name, tariff pictures and colours);
 * "style" the window's own look over the theme's (`special_style`).
 */
export type CheckoutEditorStep = "template" | "style" | CheckoutScenario;

/** The screen a step shows: the shared steps show purchase. */
export function stepScreen(step: CheckoutEditorStep): CheckoutScenario {
  return isCheckoutScreen(step) ? step : BASE_SCREEN;
}

export function isCheckoutScreen(value: unknown): value is CheckoutScenario {
  return typeof value === "string" && (CHECKOUT_SCENARIOS as readonly string[]).includes(value);
}

/**
 * A screen's tabs: the window, the order of its parts, the light and the staging behind
 * it with the look of the parts («look»), and what they do.
 */
export const CHECKOUT_EDITOR_TABS = ["window", "order", "look", "behave"] as const;
export type CheckoutEditorTab = (typeof CHECKOUT_EDITOR_TABS)[number];

/** The flows a screen can draw (`CHECKOUT_SCENARIO_FLOWS`). */
export function screenFlows(screen: CheckoutScenario): readonly CheckoutFlow[] {
  return CHECKOUT_SCENARIO_FLOWS[screen];
}

/** Whether a picture or an object stands behind the window. */
export function isPictured(backdrop: CheckoutBackdrop): boolean {
  return backdrop === "picture" || backdrop === "object";
}

/** The tariffs have their pictures on the cards: behind those only their light is left. */
export function pictureOnCards({ scenario, blocks }: ShownBlocks): boolean {
  const choice = blocks.find((block) => block.type === "tariffs");
  if (!choice || !cardFacts(choice).includes("image")) return false;
  if (showsCurrentTariff(choice, scenario)) return choice.current !== "poster";
  return ["carousel", "grid", "list", "pair"].includes(choice.view);
}

/**
 * Whether the tariffs' own pictures can stand behind a screen. Cards that all have one set
 * by the owner show it already; the rest get theirs from the template with such a background.
 */
export function offersTariffPicture(
  shown: ShownBlocks,
  looks: readonly { chosen: boolean; missing: boolean }[]
): boolean {
  if (!screenHasTariff(shown.scenario)) return false;
  return (
    !pictureOnCards(shown) ||
    !looks.length ||
    looks.some(({ chosen, missing }) => !chosen || missing)
  );
}

/**
 * Whether a picture of the shop's own stands on the stage of a screen: glass moves by
 * itself, and where the tariffs have their pictures on the cards the stage is empty.
 */
export function offersObjectMotion(shown: ResolvedCheckout): boolean {
  if (shown.backdrop !== "object") return false;
  if (shown.picture !== "tariff") return !builtinGlassName(shown.picture);
  if (pictureOnCards(shown)) return false;
  return Object.values(shown.layout.tariffs).some(
    ({ image }) => Boolean(image) && !builtinGlassName(image)
  );
}

type ShownBlocks = Pick<ResolvedCheckout, "scenario" | "blocks">;

type ShownWindow = Pick<ResolvedCheckout, "window" | "backdrop">;

/**
 * The window a computer opens: over a picture two columns and a whole screen are drawn
 * with the picture on the left and the order on the right.
 */
export function desktopWindow({ window, backdrop }: ShownWindow): CheckoutDesktopWindow {
  const kind = window.desktop;
  return isPictured(backdrop) && (kind === "wide" || kind === "page") ? "split" : kind;
}

/** Windows of a computer with the order in a column of its own. */
export function hasOrderColumn(shown: ShownWindow): boolean {
  return ["wide", "split"].includes(desktopWindow(shown));
}

/** The desktop windows a screen can open in: a top-up has too little for two columns. */
export function screenDesktopWindows(screen: CheckoutScenario): readonly CheckoutDesktopWindow[] {
  return CHECKOUT_DESKTOP_WINDOWS.filter((kind) => kind !== "wide" || screen !== "balance_topup");
}

/** Whether the customer sees a tariff there: elsewhere the light takes the theme's colour. */
export function screenHasTariff(screen: CheckoutScenario): boolean {
  return screen !== "balance_topup";
}

function screenShows(screen: CheckoutScenario, type: CheckoutBlockType): boolean {
  return CHECKOUT_SCENARIO_BLOCKS[screen].includes(type);
}

/** Whether "selected from the start" acts: a tariff change has no period to pick. */
export function offersPreselect(screen: CheckoutScenario): boolean {
  return screenShows(screen, "periods");
}

type ShownScreen = Pick<
  ResolvedCheckout,
  "scenario" | "blocks" | "window" | "backdrop" | "surface"
>;

/**
 * Whether prices or limits roll on a screen. A tariff change and an add-on purchase
 * only swap them, except the new limit where it is shown and the total of two columns.
 */
export function offersValueAnimation(shown: ShownScreen): boolean {
  const { scenario, blocks } = shown;
  if (hasOrderColumn(shown)) return true;
  if (scenario === "tariff_change") {
    return blocks.some((block) => block.type === "compare" && block.view === "changes");
  }
  return scenario !== "addon" || blocks.some((block) => block.type === "addons" && block.result);
}

/**
 * Whether a screen prints a price of its own besides the pay button: the periods, the
 * total of two columns and some views of the other screens.
 */
export function offersPriceSize(shown: ShownScreen): boolean {
  const { scenario, blocks } = shown;
  const view = (type: CheckoutBlockType) => blocks.find((block) => block.type === type)?.view;
  // Among thin lines the price stands apart in the button, on every screen.
  if (hasOrderColumn(shown) || shown.surface.edges === "lines") return true;
  if (scenario === "tariff_change") return ["tiles", "strip"].includes(view("strategy") || "");
  if (scenario === "addon") return view("addons") !== "stepper";
  return scenario !== "balance_topup" || view("amount") !== "field";
}

/** Whether a step with nothing to choose can be skipped: two tariff cards always stay. */
export function offersSkip({ scenario, blocks }: ShownScreen): boolean {
  const choosing = screenShows(scenario, "tariffs") || screenShows(scenario, "periods");
  return choosing && skipsSingleChoice(scenario, blocks);
}

// ---------------------------------------------------------------------------
// Blocks of a screen

export function screenOverride(
  layout: CheckoutLayout,
  screen: CheckoutScenario
): CheckoutScenarioOverride {
  return layout.scenarios[screen] || {};
}

/** Drops empty parts of an override; an override with nothing left is removed. */
export function writeOverride(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  override: CheckoutScenarioOverride
): CheckoutLayout {
  const next = withoutEmpty({ ...override });
  if (!next.blocks?.length) delete next.blocks;
  if (!next.hide?.length) delete next.hide;
  if (next.window) {
    const window = withoutEmpty({ ...next.window });
    if (Object.keys(window).length) next.window = window;
    else delete next.window;
  }
  if (next.surface) {
    const surface = withoutEmpty({ ...next.surface });
    if (Object.keys(surface).length) next.surface = surface;
    else delete next.surface;
  }
  if (next.typography) {
    const typography = withoutEmpty({ ...next.typography });
    if (Object.keys(typography).length) next.typography = typography;
    else delete next.typography;
  }
  const scenarios = { ...layout.scenarios };
  if (Object.keys(next).length) scenarios[screen] = next;
  else delete scenarios[screen];
  return { ...layout, scenarios };
}

/** The screen as it would be without anything of its own. */
export function asPurchase(layout: CheckoutLayout, screen: CheckoutScenario): CheckoutLayout {
  return writeOverride(layout, screen, {});
}

/** What purchase gives a screen that has nothing of its own, required blocks included. */
export function purchaseBlocks(layout: CheckoutLayout, screen: CheckoutScenario): CheckoutBlock[] {
  return withRequiredBlocks(inheritedScreenBlocks(layout, screen), screen);
}

/**
 * The block list of a screen: its own or purchase's, as the Mini App draws from it. A
 * list saved before a screen got its own block has that block too, and one without a
 * required block has it as well: what is in the window is in the editor.
 */
export function screenBlocks(layout: CheckoutLayout, screen: CheckoutScenario): CheckoutBlock[] {
  if (screen === BASE_SCREEN) return layout.blocks;
  const override = screenOverride(layout, screen);
  if (override.blocks?.length) {
    return withRequiredBlocks(withScreenBlocks(override.blocks, screen), screen);
  }
  const required = requiredBlocksFor(screen);
  const hidden = new Set((override.hide || []).filter((type) => !required.includes(type)));
  return purchaseBlocks(layout, screen).filter((block) => !hidden.has(block.type));
}

/** The blocks of a list that are in the screen's window: not hidden, not of other screens. */
export function shownBlocks(
  blocks: readonly CheckoutBlock[],
  screen: CheckoutScenario
): CheckoutBlock[] {
  return blocks.filter((block) => screenShows(screen, block.type) && !isHiddenBlock(block));
}

/** The same block in another list: by its type, texts and dividers by their number. */
export function counterpart(
  blocks: readonly CheckoutBlock[],
  list: readonly CheckoutBlock[],
  block: CheckoutBlock
): CheckoutBlock | undefined {
  const nth = list.filter((item) => item.type === block.type).indexOf(block);
  return blocks.filter((item) => item.type === block.type)[nth];
}

/**
 * Whether a list stands in the window as purchase's does. Both are compared wearing the
 * screen's looks: the way a block looks may decide where it is drawn, and a look is not
 * an order. The lists hold shown blocks only.
 */
export function sameOrder(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  list: readonly CheckoutBlock[],
  purchase: readonly CheckoutBlock[]
): boolean {
  const resolved = resolveCheckoutScenario(layout, screen);
  const ctx = orderContext({ ...resolved, blocks: list as ResolvedCheckout["blocks"] });
  const dressed = purchase.map((block) => counterpart(list, purchase, block) ?? block);
  return orderKey(list, ctx) === orderKey(dressed, ctx);
}

function blocksDiffer(
  layout: CheckoutLayout,
  screen: CheckoutScenario
): { order: boolean; look: boolean } {
  const own = shownBlocks(screenBlocks(layout, screen), screen);
  const purchase = shownBlocks(purchaseBlocks(layout, screen), screen);
  const order = !sameOrder(layout, screen, own, purchase);
  const pictured = isPictured(resolveCheckoutScenario(layout, screen).backdrop);
  const drawnLook = (block: CheckoutBlock) => blockLook(block, screen, pictured);
  const look = own.some((block) => {
    // In an order of its own a divider has no counterpart to differ from.
    if (order && isRepeatableBlock(block.type)) return false;
    const other = counterpart(purchase, own, block);
    return Boolean(other) && !sameValue(drawnLook(block), drawnLook(other!));
  });
  return { order, look };
}

// ---------------------------------------------------------------------------
// Settings of a screen

/** The settings of a screen apart from its blocks. */
export type CheckoutScreenPatch = Omit<CheckoutScenarioOverride, "blocks" | "hide">;
type Leaf = { field: keyof CheckoutScreenPatch; part?: string };

function leaves(patch: CheckoutScreenPatch): Leaf[] {
  return (Object.keys(patch) as Leaf["field"][]).flatMap((field) => {
    const value = patch[field];
    if (value === undefined) return [];
    return typeof value === "object"
      ? Object.keys(value).map((part) => ({ field, part }))
      : [{ field }];
  });
}

function withoutLeaf(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  { field, part }: Leaf
): CheckoutLayout {
  const override = { ...screenOverride(layout, screen) };
  if (part) {
    const { [part]: _dropped, ...rest } = (override[field] || {}) as Record<string, unknown>;
    return writeOverride(layout, screen, { ...override, [field]: rest });
  }
  delete override[field];
  return writeOverride(layout, screen, override);
}

function leafValue(layout: CheckoutLayout, screen: CheckoutScenario, { field, part }: Leaf) {
  const value = resolveCheckoutScenario(layout, screen)[field];
  return part ? (value as Record<string, unknown>)[part] : value;
}

/**
 * Changes a screen's settings: the template's own fields on purchase, its override
 * elsewhere. A value purchase has too is not written down.
 */
export function patchScreen(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  patch: CheckoutScreenPatch
): CheckoutLayout {
  const { window, surface, typography, ...rest } = withoutEmpty(patch);
  if (screen === BASE_SCREEN) {
    return {
      ...layout,
      ...rest,
      window: { ...layout.window, ...withoutEmpty(window || {}) },
      surface: { ...layout.surface, ...withoutEmpty(surface || {}) },
      typography: { ...layout.typography, ...withoutEmpty(typography || {}) },
    };
  }
  const override = screenOverride(layout, screen);
  let next = writeOverride(layout, screen, {
    ...override,
    ...rest,
    window: { ...override.window, ...window },
    surface: { ...override.surface, ...surface },
    typography: { ...override.typography, ...typography },
  });
  for (const leaf of leaves(patch)) {
    const without = withoutLeaf(next, screen, leaf);
    if (leafValue(without, screen, leaf) === leafValue(next, screen, leaf)) next = without;
  }
  return next;
}

const surfaceLeaves = (parts: readonly (keyof CheckoutSurface)[]): Leaf[] =>
  parts.map((part) => ({ field: "surface", part }));

/** The settings each tab shows on a screen: what is not shown there is not a difference. */
function tabLeaves(resolved: ResolvedCheckout, tab: CheckoutEditorTab): Leaf[] {
  const { scenario } = resolved;
  if (tab === "window") {
    const sizes: (keyof CheckoutTypography)[] = ["title"];
    if (offersPriceSize(resolved)) sizes.push("price");
    return [
      { field: "window", part: "phone" },
      { field: "window", part: "desktop" },
      ...(screenFlows(scenario).length > 1 ? [{ field: "flow" } as const] : []),
      ...sizes.map((part) => ({ field: "typography", part }) as const),
    ];
  }
  if (tab === "behave") {
    return [
      ...(offersPreselect(scenario) ? [{ field: "preselect" } as const] : []),
      ...(offersSkip(resolved) ? [{ field: "skip_single_choice" } as const] : []),
    ];
  }
  if (tab === "order") return [];
  // The light and the staging behind the window, and the look of its parts.
  return [
    { field: "backdrop" },
    // Which picture stands behind the window matters while one does.
    ...(isPictured(resolved.backdrop) ? [{ field: "picture" } as const] : []),
    ...(offersObjectMotion(resolved) ? surfaceLeaves(["object_motion"]) : []),
    ...(hasLead(resolved.blocks, scenario) ? surfaceLeaves(["lead"]) : []),
    ...(offersCardAlign(resolved.blocks, scenario)
      ? [{ field: "typography", part: "card_align" } as const]
      : []),
  ];
}

/** The tabs of a screen where it differs from purchase. */
export function changedTabs(
  layout: CheckoutLayout,
  screen: CheckoutScenario
): Record<CheckoutEditorTab, boolean> {
  const none = { window: false, order: false, look: false, behave: false };
  if (screen === BASE_SCREEN || !layout.scenarios[screen]) return none;
  const resolved = resolveCheckoutScenario(layout, screen);
  const purchase = asPurchase(layout, screen);
  const differs = (tab: CheckoutEditorTab) =>
    tabLeaves(resolved, tab).some(
      (leaf) => leafValue(layout, screen, leaf) !== leafValue(purchase, screen, leaf)
    );
  const blocks = blocksDiffer(layout, screen);
  return {
    window: differs("window"),
    order: blocks.order,
    look: differs("look") || blocks.look,
    behave: differs("behave"),
  };
}

/** Everything a tab holds besides the blocks: also what the screen does not show now. */
const TAB_LEAVES: Record<Exclude<CheckoutEditorTab, "order">, Leaf[]> = {
  window: [
    { field: "window", part: "phone" },
    { field: "window", part: "desktop" },
    { field: "flow" },
    { field: "typography", part: "title" },
    { field: "typography", part: "price" },
  ],
  look: [
    { field: "backdrop" },
    { field: "picture" },
    ...surfaceLeaves(["object_motion", "lead"]),
    { field: "typography", part: "card_align" },
  ],
  behave: [{ field: "preselect" }, { field: "skip_single_choice" }],
};

/**
 * The look a screen kept of its own from schema 1, before the special style: still
 * drawn, no longer edited; the editor offers to drop it.
 */
const LEGACY_STYLE_LEAVES: Leaf[] = [
  ...surfaceLeaves(["corners", "edges", "palette", "tiles"]),
  { field: "typography", part: "title_font" },
  { field: "density" },
];

export function hasLegacyScreenStyle(layout: CheckoutLayout, screen: CheckoutScenario): boolean {
  if (screen === BASE_SCREEN) return false;
  const override = screenOverride(layout, screen) as Record<string, unknown>;
  return LEGACY_STYLE_LEAVES.some(({ field, part }) => {
    const value = override[field];
    return part
      ? (value as Record<string, unknown> | undefined)?.[part] !== undefined
      : value !== undefined;
  });
}

/** A screen without its own look of schema 1: the template's style (or the theme) shows. */
export function withoutLegacyScreenStyle(
  layout: CheckoutLayout,
  screen: CheckoutScenario
): CheckoutLayout {
  return LEGACY_STYLE_LEAVES.reduce((next, leaf) => withoutLeaf(next, screen, leaf), layout);
}

/** A screen without the settings of one tab: purchase's show through. */
export function withoutTabSettings(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  tab: CheckoutEditorTab
): CheckoutLayout {
  if (tab === "order") return layout;
  return TAB_LEAVES[tab].reduce((next, leaf) => withoutLeaf(next, screen, leaf), layout);
}

/** The settings of a screen of another template, all of them, as a patch. */
export function screenSettings(
  source: CheckoutLayout,
  screen: CheckoutScenario
): CheckoutScreenPatch {
  const from = resolveCheckoutScenario(source, screen);
  const patch: CheckoutScreenPatch = {
    window: { ...from.window },
    backdrop: from.backdrop,
    picture: from.picture,
    surface: { lead: from.surface.lead, object_motion: from.surface.object_motion },
    typography: {
      title: from.typography.title,
      price: from.typography.price,
      card_align: from.typography.card_align,
    },
  };
  if (screenFlows(screen).length > 1) patch.flow = from.flow;
  if (screenShows(screen, "tariffs") || screenShows(screen, "periods")) {
    patch.skip_single_choice = from.skip_single_choice;
    patch.preselect = from.preselect;
  }
  return patch;
}

/**
 * Whether a screen looks exactly as the same screen of another template. Options
 * that act on other screens only, or that the block's view does not draw, do not count.
 */
export function sameScreen(
  layout: CheckoutLayout,
  screen: CheckoutScenario,
  source: CheckoutLayout
): boolean {
  const design = (value: CheckoutLayout) => {
    // The window's style is the template's for every screen, and smoothness, haptics and
    // rolling numbers are the theme's: a screen is not told apart by them.
    const {
      layout: _layout,
      blocks: resolved,
      skip_single_choice,
      preselect,
      density: _density,
      motion: _motion,
      haptics: _haptics,
      animate_values: _animate,
      ...all
    } = resolveCheckoutScenario(value, screen);
    const rest = {
      ...all,
      surface: { lead: all.surface.lead, object_motion: all.surface.object_motion },
      typography: {
        title: all.typography.title,
        price: all.typography.price,
        card_align: all.typography.card_align,
      },
    };
    const blocks = resolved
      .filter((block) => !isHiddenBlock(block))
      .map((block) => blockLook(block, screen, isPictured(rest.backdrop)));
    const choosing = screenShows(screen, "tariffs") || screenShows(screen, "periods");
    return { ...rest, blocks, ...(choosing ? { skip_single_choice, preselect } : {}) };
  };
  return sameValue(design(layout), design(source));
}

// ---------------------------------------------------------------------------
// Stored templates

/**
 * A stored template as the editor opens it. Templates saved by earlier versions get
 * what those did not know yet, in the look they had, before changes are counted: no
 * light behind the window, and the blocks their screens' own lists lack, so that the
 * rows shown are the rows saved.
 */
export function openedLayout(stored: CheckoutLayout): CheckoutLayout {
  const layout = cloneValue(stored);
  const scenarios = { ...layout.scenarios };
  for (const screen of CHECKOUT_SCENARIOS) {
    const override = scenarios[screen];
    if (!override?.blocks?.length) continue;
    scenarios[screen] = { ...override, blocks: withScreenBlocks(override.blocks, screen) };
  }
  return { ...layout, backdrop: layout.backdrop || "none", scenarios };
}

// ---------------------------------------------------------------------------
// Server errors

/** Where a refused field is in the editor. */
export type CheckoutErrorPlace = {
  step: CheckoutEditorStep;
  /** Of a screen; null when the path does not say. */
  tab: CheckoutEditorTab | null;
  /** Of the shared step. */
  section: "name" | "looks" | null;
  /** The block in the screen's list, when the error is about one. */
  block: number | null;
};

/** The refused part as it was sent: the error is about it as long as it stays so. */
export type CheckoutErrorMark = { path: string; block: CheckoutBlock | null; value: string };

function valueAt(layout: CheckoutLayout, path: string): string {
  const place = errorPlace(path);
  const parts = path.split(".");
  if (place && isCheckoutScreen(place.step) && parts.includes("blocks")) {
    return JSON.stringify(screenBlocks(layout, place.step).map((block) => block.type));
  }
  let value: unknown = layout;
  for (const part of parts) value = (value as Record<string, unknown> | undefined)?.[part];
  return JSON.stringify(value) ?? "";
}

export function errorMark(layout: CheckoutLayout, path: string): CheckoutErrorMark {
  const place = errorPlace(path);
  const list = place && isCheckoutScreen(place.step) ? screenBlocks(layout, place.step) : [];
  const block = place?.block == null ? null : (list[place.block] ?? null);
  return { path, block, value: errorPlace(path) ? valueAt(layout, path) : JSON.stringify(layout) };
}

/**
 * Where the error is now, or null once the refused part was changed: a block takes the
 * error along when it moves, any other field has it until it gets another value.
 */
export function markedPlace(
  layout: CheckoutLayout,
  mark: CheckoutErrorMark
): CheckoutErrorPlace | null {
  const place = errorPlace(mark.path);
  if (!place) return null;
  if (mark.block && isCheckoutScreen(place.step)) {
    const at = screenBlocks(layout, place.step).findIndex((block) => sameValue(block, mark.block));
    return at < 0 ? null : { ...place, block: at };
  }
  return valueAt(layout, mark.path) === mark.value ? place : null;
}

const FIELD_TABS: Record<string, CheckoutEditorTab> = {
  window: "window",
  backdrop: "look",
  picture: "look",
  surface: "look",
  flow: "window",
  density: "window",
  blocks: "order",
  hide: "order",
  typography: "window",
  skip_single_choice: "behave",
  preselect: "behave",
  motion: "behave",
  animate_values: "behave",
  haptics: "behave",
};

/**
 * The place of a validation error path: `tariffs.pro.accent` is shared by every screen,
 * `blocks.2.view` is the look of purchase's third block, `scenarios.renewal.blocks` the
 * order of a renewal. Null when the path is unknown.
 */
export function errorPlace(path: string): CheckoutErrorPlace | null {
  const parts = path.split(".");
  const shared = { tab: null, block: null };
  if (parts[0] === "name") return { step: "template", section: "name", ...shared };
  if (parts[0] === "tariffs") return { step: "template", section: "looks", ...shared };
  if (parts[0] === "special_style") return { step: "style", section: null, ...shared };
  let step: CheckoutScenario = BASE_SCREEN;
  if (parts[0] === "scenarios") {
    if (!isCheckoutScreen(parts[1])) return null;
    step = parts[1];
    parts.splice(0, 2);
    if (!parts.length) return { step, section: null, ...shared };
  }
  const [field, index, option] = parts;
  const tab = FIELD_TABS[field];
  if (!tab) return step === BASE_SCREEN ? null : { step, section: null, ...shared };
  const block = field === "blocks" && /^\d+$/.test(index || "") ? Number(index) : null;
  // Which blocks there are is the order; everything about one of them is its look.
  const look = block !== null && option !== "type";
  return { step, tab: look ? "look" : tab, section: null, block };
}
