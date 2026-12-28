/**
 * Turning an untrusted checkout template into something the Mini App can draw.
 *
 * Everything here fails open: an unknown field, block or view falls back to
 * its default, required blocks always come back, and a broken template still
 * yields a payable window. Nothing here touches prices: it only orders and
 * selects what the server already sent.
 */
import {
  CHECKOUT_ALIGNS,
  CHECKOUT_BACKDROPS,
  CHECKOUT_BLOCK_VIEWS,
  CHECKOUT_CORNERS,
  CHECKOUT_CURRENT_TARIFFS,
  CHECKOUT_DENSITIES,
  CHECKOUT_DESKTOP_WINDOWS,
  CHECKOUT_EDGES,
  CHECKOUT_FLOWS,
  CHECKOUT_HAPTICS,
  CHECKOUT_LEADS,
  CHECKOUT_MOTIONS,
  CHECKOUT_PALETTES,
  CHECKOUT_PRESELECTS,
  CHECKOUT_SCENARIO_BLOCKS,
  CHECKOUT_SCENARIO_FLOWS,
  CHECKOUT_SCENARIOS,
  CHECKOUT_SCREEN_ONLY_VIEWS,
  CHECKOUT_SCREEN_OWN_BLOCKS,
  CHECKOUT_TEXT_SIZES,
  CHECKOUT_OBJECT_MOTIONS,
  CHECKOUT_SWITCHERS,
  CHECKOUT_TILES,
  CHECKOUT_TITLE_FONTS,
  CHECKOUT_WINDOWS,
  TARIFF_CARD_FACTS,
  defaultCheckoutLayout,
  type CheckoutBackdrop,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutDensity,
  type CheckoutDesktopWindow,
  type CheckoutFlow,
  type CheckoutHaptics,
  type CheckoutLayout,
  type CheckoutMotion,
  type CheckoutPreselect,
  type CheckoutScenario,
  type CheckoutScenarioOverride,
  type CheckoutSurface,
  type CheckoutTariffAppearance,
  type CheckoutTypography,
  type CheckoutWindow,
  type LocalizedText,
  type TariffCardFact,
} from "./layout.js";
import { isBuiltinPicture } from "$lib/appearance/art/pictures.js";
import {
  normalizeSpecialStyle,
  resolveWindowHaptics,
  resolveWindowMotion,
  resolveWindowValueAnimation,
  resolveWindowStyle,
  specialStyleOf,
  type CheckoutThemeStyle,
} from "./specialStyle.js";
import { checkoutWindowTheme } from "./windowTheme.svelte.js";
import { normalizeLanguageCode } from "$lib/webapp/constants.js";
import { billingDurationDays } from "$lib/webapp/subscriptionPeriods.js";

export type CheckoutDevice = "phone" | "desktop";

export type ResolvedCheckoutBlock = CheckoutBlock & { view: string; id: string };

/**
 * One screen of a template with its own settings applied. Windows read every
 * setting from here, never from `layout` directly: `layout` holds the first
 * purchase screen, and another screen may differ in any of them.
 */
export type ResolvedCheckout = {
  layout: CheckoutLayout;
  scenario: CheckoutScenario;
  window: { phone: CheckoutWindow; desktop: CheckoutDesktopWindow };
  backdrop: CheckoutBackdrop;
  picture: string;
  surface: CheckoutSurface;
  flow: CheckoutFlow;
  skip_single_choice: boolean;
  preselect: CheckoutPreselect;
  motion: CheckoutMotion;
  animate_values: boolean;
  density: CheckoutDensity;
  haptics: CheckoutHaptics;
  typography: CheckoutTypography;
  blocks: ResolvedCheckoutBlock[];
};

type UnknownRecord = Record<string, unknown>;

const MAX_TEXT = 500;
const MAX_LABEL = 60;
const HEX_COLOR = /^#[0-9a-f]{6}$/i;
const SAFE_IMAGE =
  /^(\/[^\s"'<>]*|https:\/\/[^\s"'<>]+|data:image\/(png|jpeg|webp|svg\+xml)[;,][^"'<>]*)$/i;

function isRecord(value: unknown): value is UnknownRecord {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function pick<T extends string>(value: unknown, allowed: readonly T[], fallback: T): T {
  return typeof value === "string" && (allowed as readonly string[]).includes(value)
    ? (value as T)
    : fallback;
}

/** A picture of the set or an address; anything else, a name of a later version included, is none. */
function safePicture(value: unknown): string {
  const text = typeof value === "string" ? value.trim() : "";
  return isBuiltinPicture(text) || SAFE_IMAGE.test(text) ? text : "";
}

/** The codes the store's locales take; the server keeps the same ones (`LanguageCode`). */
const LANGUAGE_CODE = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/;

function isLanguageCode(code: string): boolean {
  return code.length >= 2 && code.length <= 16 && LANGUAGE_CODE.test(code);
}

function localized(value: unknown, max: number): LocalizedText | undefined {
  if (!isRecord(value)) return undefined;
  const out: LocalizedText = {};
  for (const [code, text] of Object.entries(value)) {
    const lang = normalizeLanguageCode(code);
    if (!isLanguageCode(lang) || typeof text !== "string") continue;
    const trimmed = text.trim().slice(0, max);
    if (trimmed) out[lang] = trimmed;
  }
  return Object.keys(out).length ? out : undefined;
}

/** The text for a language: exact, then base language, English, Russian, any. */
export function localizedText(text: LocalizedText | undefined, lang: string): string {
  if (!text) return "";
  const code = normalizeLanguageCode(lang);
  const base = code.split("-")[0];
  return (
    text[code] ||
    text[base] ||
    text.en ||
    text.ru ||
    Object.values(text).find((value) => Boolean(value)) ||
    ""
  );
}

export function isCheckoutBlockType(value: unknown): value is CheckoutBlockType {
  return typeof value === "string" && Object.hasOwn(CHECKOUT_BLOCK_VIEWS, value);
}

export function defaultBlockView(type: CheckoutBlockType): string {
  return CHECKOUT_BLOCK_VIEWS[type][0];
}

/** The views a block can take on a screen: all but those of other screens only. */
export function checkoutBlockViews(
  type: CheckoutBlockType,
  scenario: CheckoutScenario
): readonly string[] {
  return CHECKOUT_BLOCK_VIEWS[type].filter((view) => {
    const only = CHECKOUT_SCREEN_ONLY_VIEWS[type]?.[view];
    return !only || only.includes(scenario);
  });
}

/**
 * A block from an untrusted template, or null when its type is unknown. The
 * template's own list is purchase's, so its views are checked as purchase's.
 */
export function normalizeCheckoutBlock(
  raw: unknown,
  scenario: CheckoutScenario = "first_purchase"
): CheckoutBlock | null {
  if (!isRecord(raw) || !isCheckoutBlockType(raw.type)) return null;
  const type = raw.type;
  const views = checkoutBlockViews(type, scenario);
  const block: CheckoutBlock = { type, view: pick(raw.view, views, views[0]) };
  const text = localized(raw.text, MAX_TEXT);
  if (text) block.text = text;
  const label = localized(raw.label, MAX_LABEL);
  if (label) block.label = label;
  if (raw.badge === "auto" || raw.badge === "none") block.badge = raw.badge;
  else if (typeof raw.badge === "number" && Number.isInteger(raw.badge) && raw.badge > 0) {
    block.badge = raw.badge;
  }
  if (typeof raw.per_month === "boolean") block.per_month = raw.per_month;
  if (Array.isArray(raw.show)) {
    block.show = raw.show.filter((fact): fact is TariffCardFact =>
      (TARIFF_CARD_FACTS as readonly unknown[]).includes(fact)
    );
  }
  if (typeof raw.image_overflow === "boolean") block.image_overflow = raw.image_overflow;
  if (type === "tariffs") {
    if (typeof raw.figures === "boolean") block.figures = raw.figures;
    if (typeof raw.current === "string") {
      block.current = pick(raw.current, CHECKOUT_CURRENT_TARIFFS, "none");
    }
    if (typeof raw.ribbon === "boolean") block.ribbon = raw.ribbon;
    const switcher = CHECKOUT_SWITCHERS.find((name) => name === raw.switcher);
    if (switcher) block.switcher = switcher;
    if (typeof raw.scale === "boolean") block.scale = raw.scale;
  }
  if (type === "addons") {
    if (typeof raw.expanded === "boolean") block.expanded = raw.expanded;
    if (typeof raw.result === "boolean") block.result = raw.result;
    if (typeof raw.scale === "boolean") block.scale = raw.scale;
  }
  return block;
}

function normalizeBlockList(raw: unknown, scenario?: CheckoutScenario): CheckoutBlock[] | null {
  if (!Array.isArray(raw)) return null;
  return raw
    .map((block) => normalizeCheckoutBlock(block, scenario))
    .filter((block): block is CheckoutBlock => !!block);
}

function normalizeTariffAppearance(raw: unknown): CheckoutTariffAppearance | null {
  if (!isRecord(raw)) return null;
  const out: CheckoutTariffAppearance = {};
  const image = safePicture(raw.image);
  if (image) out.image = image;
  if (typeof raw.accent === "string" && HEX_COLOR.test(raw.accent.trim())) {
    out.accent = raw.accent.trim().toLowerCase();
  }
  const label = localized(raw.label, MAX_LABEL);
  if (label) out.label = label;
  if (typeof raw.corner === "string" && raw.corner.trim()) {
    out.corner = Array.from(raw.corner.trim()).slice(0, 2).join("");
  }
  return out;
}

function normalizeOverride(
  raw: unknown,
  scenario: CheckoutScenario
): CheckoutScenarioOverride | null {
  if (!isRecord(raw)) return null;
  const out: CheckoutScenarioOverride = {};
  const blocks = normalizeBlockList(raw.blocks, scenario);
  if (blocks && blocks.length) out.blocks = blocks;
  if (Array.isArray(raw.hide)) out.hide = raw.hide.filter(isCheckoutBlockType);
  if (isRecord(raw.window)) {
    const window: CheckoutScenarioOverride["window"] = {};
    if (typeof raw.window.phone === "string") {
      window.phone = pick(raw.window.phone, CHECKOUT_WINDOWS, "center");
    }
    if (typeof raw.window.desktop === "string") {
      window.desktop = pick(raw.window.desktop, CHECKOUT_DESKTOP_WINDOWS, "center");
    }
    out.window = window;
  }
  if (typeof raw.backdrop === "string") {
    out.backdrop = pick(raw.backdrop, CHECKOUT_BACKDROPS, "none");
  }
  if (typeof raw.picture === "string") out.picture = safePicture(raw.picture) || "tariff";
  if (isRecord(raw.surface)) {
    const surface: Partial<CheckoutSurface> = {};
    const { corners, edges, palette, lead, tiles, object_motion: moves } = raw.surface;
    if (typeof corners === "string") surface.corners = pick(corners, CHECKOUT_CORNERS, "theme");
    if (typeof edges === "string") surface.edges = pick(edges, CHECKOUT_EDGES, "cards");
    if (typeof palette === "string") surface.palette = pick(palette, CHECKOUT_PALETTES, "theme");
    if (typeof lead === "string") surface.lead = pick(lead, CHECKOUT_LEADS, "print");
    if (typeof tiles === "string") surface.tiles = pick(tiles, CHECKOUT_TILES, "plain");
    if (typeof moves === "string") {
      surface.object_motion = pick(moves, CHECKOUT_OBJECT_MOTIONS, "still");
    }
    if (Object.keys(surface).length) out.surface = surface;
  }
  if (typeof raw.flow === "string") out.flow = pick(raw.flow, CHECKOUT_FLOWS, "single");
  if (typeof raw.skip_single_choice === "boolean") out.skip_single_choice = raw.skip_single_choice;
  if (typeof raw.preselect === "string") {
    out.preselect = pick(raw.preselect, CHECKOUT_PRESELECTS, "last_paid");
  }
  if (typeof raw.motion === "string") out.motion = pick(raw.motion, CHECKOUT_MOTIONS, "smooth");
  if (typeof raw.animate_values === "boolean") out.animate_values = raw.animate_values;
  if (typeof raw.density === "string") {
    out.density = pick(raw.density, CHECKOUT_DENSITIES, "regular");
  }
  if (typeof raw.haptics === "string") out.haptics = pick(raw.haptics, CHECKOUT_HAPTICS, "off");
  if (isRecord(raw.typography)) {
    const typography: Partial<CheckoutTypography> = {};
    const { title, price, card_align: align, title_font: font } = raw.typography;
    if (typeof title === "string") typography.title = pick(title, CHECKOUT_TEXT_SIZES, "m");
    if (typeof price === "string") typography.price = pick(price, CHECKOUT_TEXT_SIZES, "m");
    if (typeof align === "string") typography.card_align = pick(align, CHECKOUT_ALIGNS, "start");
    if (typeof font === "string") {
      typography.title_font = pick(font, CHECKOUT_TITLE_FONTS, "theme");
    }
    if (Object.keys(typography).length) out.typography = typography;
  }
  return out;
}

/**
 * Normalizes a template that came from the server (or a theme package).
 * Returns null for anything that is not an object: the caller keeps the
 * classic window.
 */
export function normalizeCheckoutLayout(raw: unknown): CheckoutLayout | null {
  if (!isRecord(raw)) return null;
  const base = defaultCheckoutLayout();
  const window = isRecord(raw.window) ? raw.window : {};
  const typography = isRecord(raw.typography) ? raw.typography : {};
  const surface = isRecord(raw.surface) ? raw.surface : {};
  const tariffs: Record<string, CheckoutTariffAppearance> = {};
  if (isRecord(raw.tariffs)) {
    for (const [key, value] of Object.entries(raw.tariffs)) {
      const appearance = normalizeTariffAppearance(value);
      if (appearance && key) tariffs[key] = appearance;
    }
  }
  const scenarios: CheckoutLayout["scenarios"] = {};
  if (isRecord(raw.scenarios)) {
    for (const scenario of CHECKOUT_SCENARIOS) {
      const override = normalizeOverride(raw.scenarios[scenario], scenario);
      if (override) scenarios[scenario] = override;
    }
  }
  const blocks = normalizeBlockList(raw.blocks);
  const layout: Omit<CheckoutLayout, "special_style"> = {
    schema_version: base.schema_version,
    key: typeof raw.key === "string" && raw.key.trim() ? raw.key.trim() : base.key,
    name: localized(raw.name, MAX_LABEL) || {},
    based_on: typeof raw.based_on === "string" ? raw.based_on : null,
    window: {
      phone: pick(window.phone, CHECKOUT_WINDOWS, base.window.phone),
      desktop: pick(window.desktop, CHECKOUT_DESKTOP_WINDOWS, base.window.desktop),
    },
    backdrop: pick(raw.backdrop, CHECKOUT_BACKDROPS, base.backdrop),
    picture: safePicture(raw.picture) || base.picture,
    surface: {
      corners: pick(surface.corners, CHECKOUT_CORNERS, base.surface.corners),
      edges: pick(surface.edges, CHECKOUT_EDGES, base.surface.edges),
      palette: pick(surface.palette, CHECKOUT_PALETTES, base.surface.palette),
      lead: pick(surface.lead, CHECKOUT_LEADS, base.surface.lead),
      tiles: pick(surface.tiles, CHECKOUT_TILES, base.surface.tiles),
      object_motion: pick(
        surface.object_motion,
        CHECKOUT_OBJECT_MOTIONS,
        base.surface.object_motion
      ),
    },
    flow: pick(raw.flow, CHECKOUT_FLOWS, base.flow),
    skip_single_choice:
      typeof raw.skip_single_choice === "boolean"
        ? raw.skip_single_choice
        : base.skip_single_choice,
    preselect: pick(raw.preselect, CHECKOUT_PRESELECTS, base.preselect),
    motion: pick(raw.motion, CHECKOUT_MOTIONS, base.motion),
    animate_values:
      typeof raw.animate_values === "boolean" ? raw.animate_values : base.animate_values,
    density: pick(raw.density, CHECKOUT_DENSITIES, base.density),
    haptics: pick(raw.haptics, CHECKOUT_HAPTICS, "off"),
    typography: {
      title: pick(typography.title, CHECKOUT_TEXT_SIZES, base.typography.title),
      price: pick(typography.price, CHECKOUT_TEXT_SIZES, base.typography.price),
      card_align: pick(typography.card_align, CHECKOUT_ALIGNS, base.typography.card_align),
      title_font: pick(typography.title_font, CHECKOUT_TITLE_FONTS, base.typography.title_font),
    },
    tariffs,
    blocks: blocks && blocks.length ? blocks : base.blocks,
    scenarios,
  };
  // A template of schema 1 gets the block its fields say (on, with what differs).
  return {
    ...layout,
    special_style: normalizeSpecialStyle(raw.special_style) ?? specialStyleOf(layout),
  };
}

/** `null` and the built-in "classic" keep today's markup. */
export function isClassicCheckoutLayout(layout: CheckoutLayout | null | undefined): boolean {
  return !layout || layout.key === "classic";
}

/** Blocks a scenario cannot work without, in the order they are added back. */
export function requiredBlocksFor(scenario: CheckoutScenario): CheckoutBlockType[] {
  if (scenario === "first_purchase" || scenario === "renewal") {
    return ["header", "tariffs", "periods", "methods", "summary"];
  }
  if (scenario === "tariff_change") return ["header", "tariffs", "strategy", "methods", "summary"];
  if (scenario === "gift") {
    return ["header", "tariffs", "periods", "delivery", "methods", "summary"];
  }
  // Without the add-on block an add-on purchase has nothing to buy.
  if (scenario === "addon") return ["header", "addons", "methods", "summary"];
  return ["header", "amount", "methods", "summary"];
}

/** Where a missing required block goes: before the first block that should follow it. */
const REQUIRED_ORDER: CheckoutBlockType[] = [
  "header",
  "amount",
  "tariffs",
  "compare",
  "strategy",
  "periods",
  "delivery",
  "addons",
  "promo",
  "methods",
  "summary",
];

function insertRequired(
  blocks: CheckoutBlock[],
  type: CheckoutBlockType,
  block: CheckoutBlock = { type, view: defaultBlockView(type) }
): CheckoutBlock[] {
  const rank = REQUIRED_ORDER.indexOf(type);
  const index = blocks.findIndex((block) => {
    const other = REQUIRED_ORDER.indexOf(block.type);
    return other > rank;
  });
  if (type === "header") return [block, ...blocks];
  if (index < 0) return [...blocks, block];
  return [...blocks.slice(0, index), block, ...blocks.slice(index)];
}

/**
 * A list with the blocks that belong to this screen alone
 * (`CHECKOUT_SCREEN_OWN_BLOCKS`): the transition choice of a tariff change, the
 * amount of a top-up, the delivery of a gift. A list that already places its
 * required one stays as its owner left it.
 */
export function withScreenBlocks(
  blocks: readonly CheckoutBlock[],
  scenario: CheckoutScenario
): CheckoutBlock[] {
  const own = CHECKOUT_SCREEN_OWN_BLOCKS[scenario];
  const types = new Set(blocks.map((block) => block.type));
  if (!own || types.has(own.blocks[own.blocks.length - 1])) return [...blocks];
  const missing = own.blocks
    .filter((type) => !types.has(type))
    .map((type): CheckoutBlock => ({ type, view: defaultBlockView(type) }));
  const anchor = blocks.findIndex((block) => own.before.includes(block.type));
  const at = anchor === -1 ? blocks.length : anchor;
  return [...blocks.slice(0, at), ...missing, ...blocks.slice(at)];
}

/**
 * A tariff change always offers the transition choice: following purchase, it
 * gets the comparison and the strategy right before payment.
 */
export function withTariffChangeBlocks(blocks: readonly CheckoutBlock[]): CheckoutBlock[] {
  return withScreenBlocks(blocks, "tariff_change");
}

/**
 * The blocks a screen takes from purchase while it has no list of its own:
 * purchase's order and views, but not its words. Free text blocks and captions
 * belong to the screen they were written for, so they stay on purchase.
 */
export function inheritedScreenBlocks(
  layout: Pick<CheckoutLayout, "blocks">,
  scenario: CheckoutScenario
): CheckoutBlock[] {
  if (scenario === "first_purchase") return layout.blocks;
  const blocks = layout.blocks
    .filter((block) => block.type !== "text")
    .map((block) => {
      if (!block.label) return block;
      const { label: _label, ...rest } = block;
      return rest;
    });
  return withScreenBlocks(blocks, scenario);
}

/** A list with every block the screen cannot be paid without, also one purchase left out. */
export function withRequiredBlocks(
  blocks: CheckoutBlock[],
  scenario: CheckoutScenario
): CheckoutBlock[] {
  return requiredBlocksFor(scenario).reduce(
    (list, type) => (list.some((block) => block.type === type) ? list : insertRequired(list, type)),
    blocks
  );
}

/** Blocks a screen draws once: a second copy would be a second pay button or amount. */
const SINGLE_BLOCKS: ReadonlySet<CheckoutBlockType> = new Set([
  "header",
  "amount",
  "delivery",
  "methods",
  "summary",
]);

/** The window, flow and ordered blocks one scenario renders. */
export function resolveCheckoutScenario(
  layout: CheckoutLayout,
  scenario: CheckoutScenario,
  /** What the shop's theme says about the window; the app's own by default. */
  theme: CheckoutThemeStyle | null = checkoutWindowTheme()
): ResolvedCheckout {
  const override = layout.scenarios?.[scenario] || {};
  // The window's look: a screen's own look of schema 1, the special style, the theme.
  const style = resolveWindowStyle({
    special: layout.special_style ?? specialStyleOf(layout),
    screen: {
      surface: override.surface,
      title_font: override.typography?.title_font,
      density: override.density,
    },
    theme,
  });
  const required = requiredBlocksFor(scenario);
  // A screen draws only the blocks it can show (see CHECKOUT_SCENARIO_BLOCKS).
  const allowed = CHECKOUT_SCENARIO_BLOCKS[scenario];
  let blocks = (
    override.blocks?.length
      ? withScreenBlocks(override.blocks, scenario)
      : inheritedScreenBlocks(layout, scenario)
  ).filter((block) => allowed.includes(block.type) || required.includes(block.type));
  const hidden = new Set(override.hide || []);
  blocks = blocks.filter((block) => !hidden.has(block.type) || required.includes(block.type));
  const seen = new Set<CheckoutBlockType>();
  blocks = blocks.filter((block) => {
    if (!SINGLE_BLOCKS.has(block.type)) return true;
    if (seen.has(block.type)) return false;
    seen.add(block.type);
    return true;
  });
  blocks = withRequiredBlocks(blocks, scenario);
  // A flow the screen cannot use (steps in a balance top-up) falls back to its default.
  const flows = CHECKOUT_SCENARIO_FLOWS[scenario];
  const flow = override.flow || layout.flow;
  // A top-up is an amount and a payment: too little for two columns.
  const desktop = override.window?.desktop || layout.window.desktop;
  return {
    layout,
    scenario,
    window: {
      phone: override.window?.phone || layout.window.phone,
      desktop: desktop === "wide" && scenario === "balance_topup" ? "center" : desktop,
    },
    backdrop: override.backdrop || layout.backdrop || "none",
    picture: override.picture || layout.picture || "tariff",
    surface: {
      ...layout.surface,
      ...override.surface,
      corners: style.corners,
      edges: style.edges,
      palette: style.palette,
      tiles: style.tiles,
    },
    flow: flows.includes(flow) ? flow : flows[0],
    skip_single_choice: override.skip_single_choice ?? layout.skip_single_choice,
    preselect: override.preselect || layout.preselect,
    motion: resolveWindowMotion(override.motion || layout.motion, theme),
    animate_values: resolveWindowValueAnimation(
      override.animate_values ?? layout.animate_values,
      theme
    ),
    density: style.density,
    haptics: resolveWindowHaptics(override.haptics || layout.haptics, theme),
    typography: { ...layout.typography, ...override.typography, title_font: style.title_font },
    blocks: blocks.map((block, index) => {
      const views = checkoutBlockViews(block.type, scenario);
      return {
        ...block,
        view: pick(block.view, views, views[0]),
        id: `${block.type}-${index}`,
      };
    }),
  };
}

/** Whether prices and limits roll to a new value: a template without motion never moves them. */
export function rollsValues(
  screen: Pick<ResolvedCheckout, "motion" | "animate_values"> | null | undefined
): boolean {
  return Boolean(screen) && screen?.motion !== "none" && screen?.animate_values !== false;
}

/** Phone = narrow viewport, the same breakpoint the dialogs already use. */
export function currentCheckoutDevice(): CheckoutDevice {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return "phone";
  return window.matchMedia("(max-width: 720px)").matches ? "phone" : "desktop";
}

// ---------------------------------------------------------------------------
// Periods: badge and preselection

export type PeriodLike = {
  price?: number | string | null;
  months?: number | string | null;
  duration_days?: number | string | null;
  traffic_gb?: number | string | null;
  stars_price?: number | string | null;
  sale_mode?: string | null;
  billing_model?: string | null;
};

const TRAFFIC_SALE_MODES = new Set(["traffic", "traffic_package", "topup", "premium_topup"]);

/** A plan sold by volume. The server repeats its gigabytes in `months`: it has no length. */
export function isTrafficPlan(plan: PeriodLike | null | undefined): boolean {
  const mode = String(plan?.sale_mode || "").toLowerCase();
  if (mode) return TRAFFIC_SALE_MODES.has(mode);
  return String(plan?.billing_model || "").toLowerCase() === "traffic";
}

/** Nothing to pay in any currency; a plan sold only for Stars has a zero money price. */
export function isFreePlan(plan: PeriodLike | null | undefined): boolean {
  return Boolean(plan) && !(Number(plan?.price) > 0) && !(Number(plan?.stars_price) > 0);
}

/** Length of a plan in months (days / 30 when the plan is counted in days). */
export function periodMonths(plan: PeriodLike | null | undefined): number {
  if (isTrafficPlan(plan)) return 0;
  const months = Number(plan?.months || 0);
  if (months > 0) return months;
  const days = Number(plan?.duration_days || 0);
  return days > 0 ? days / 30 : 0;
}

/** Comparable size of an option: months for periods, gigabytes for packages. */
function periodSize(plan: PeriodLike): number {
  return periodMonths(plan) || Number(plan.traffic_gb || plan.months || 0);
}

/**
 * Price of one unit of a plan: 30 days, as in the price under each period
 * (`checkoutUnitPrice`), or a gigabyte of a traffic package.
 */
function unitValue(plan: PeriodLike | null | undefined, stars = false): number | null {
  const size = isTrafficPlan(plan)
    ? Number(plan?.traffic_gb || plan?.months || 0)
    : Number(billingDurationDays(plan) || 0) / 30;
  const price = Number(stars ? plan?.stars_price : plan?.price);
  return size > 0 && price > 0 ? price / size : null;
}

/** Unit prices of a tariff's plans in one currency: money, or Stars when nothing costs money. */
function unitValues(plans: readonly PeriodLike[]): (number | null)[] {
  const stars = !plans.some((plan) => Number(plan.price) > 0);
  return plans.map((plan) => unitValue(plan, stars));
}

/** Index of the plan with the lowest unit price; ties go to the longer plan. */
export function bestPerMonthIndex(plans: readonly PeriodLike[]): number {
  let best = -1;
  let bestValue = Infinity;
  unitValues(plans).forEach((value, index) => {
    const plan = plans[index];
    if (value === null) return;
    const better = value < bestValue - 1e-9;
    const longerTie =
      best >= 0 && Math.abs(value - bestValue) < 1e-9 && periodSize(plan) > periodSize(plans[best]);
    if (better || longerTie) {
      best = index;
      bestValue = value;
    }
  });
  return best;
}

/**
 * Index of the period that carries the "best value" badge, or -1.
 * `auto` marks the lowest price per month (or per gigabyte), but only when it
 * is not the only option and it actually beats the most expensive one.
 */
export function periodBadgeIndex(
  plans: readonly PeriodLike[],
  badge: CheckoutBlock["badge"]
): number {
  if (plans.length < 2 || badge === undefined || badge === "none") return -1;
  if (typeof badge === "number") {
    return plans.findIndex((plan) => Math.abs(periodMonths(plan) - badge) < 1e-9);
  }
  const best = bestPerMonthIndex(plans);
  if (best < 0) return -1;
  const values = unitValues(plans);
  const worst = Math.max(...values.filter((value): value is number => value !== null));
  return worst - (values[best] ?? worst) > 0.005 ? best : -1;
}

/** Percentage saved by a plan against the most expensive unit price. */
export function periodSavingPercent(plans: readonly PeriodLike[], index: number): number {
  const values = unitValues(plans);
  const value = values[index] ?? null;
  if (value === null) return 0;
  const worst = Math.max(...values.filter((item): item is number => item !== null));
  if (!(worst > 0)) return 0;
  return Math.round(((worst - value) / worst) * 100);
}

/**
 * Index of the plan to select first. Without a previous payment `last_paid`
 * takes the first plan: the owner orders the periods, and the classic window
 * starts from the same one.
 */
export function preselectIndex<T extends PeriodLike>(
  plans: readonly T[],
  preselect: CheckoutPreselect,
  isLastPaid: (plan: T) => boolean = () => false
): number {
  if (!plans.length) return -1;
  if (preselect === "last_paid") {
    const index = plans.findIndex(isLastPaid);
    return Math.max(0, index);
  }
  if (preselect === "best_per_month") {
    const index = bestPerMonthIndex(plans);
    return index >= 0 ? index : 0;
  }
  let chosen = 0;
  plans.forEach((plan, index) => {
    const size = periodSize(plan);
    const current = periodSize(plans[chosen]);
    if (preselect === "shortest" ? size < current : size > current) chosen = index;
  });
  return chosen;
}

// ---------------------------------------------------------------------------
// Steps

export type CheckoutStepId = "tariff" | "period" | "payment";

export type CheckoutStep = { id: CheckoutStepId; blocks: ResolvedCheckoutBlock[] };

const STEP_OF: Partial<Record<CheckoutBlockType, CheckoutStepId>> = {
  tariffs: "tariff",
  compare: "tariff",
  periods: "period",
  addons: "period",
  limits: "period",
  strategy: "payment",
  amount: "payment",
  delivery: "payment",
  promo: "payment",
  balance: "payment",
  methods: "payment",
  summary: "payment",
};

/** The step a block belongs to; text, dividers and the description go with the block after them. */
export function checkoutStepOf(type: CheckoutBlockType): CheckoutStepId | null {
  return STEP_OF[type] || null;
}

/** Summaries that stay at the window's bottom edge instead of scrolling with the blocks. */
const PINNED_SUMMARIES: ReadonlySet<string> = new Set(["sticky", "bar"]);

export function isPinnedSummary(block: Pick<CheckoutBlock, "type" | "view">): boolean {
  return block.type === "summary" && PINNED_SUMMARIES.has(block.view || "");
}

export type CheckoutStepChoices = {
  tariffs: number;
  periods: number;
  addons: boolean;
};

/**
 * Adds blocks a purchase needs right now although the template left them out
 * or hid them: an applied promo code and add-ons that are already being paid
 * for must stay visible, whatever the owner chose to show.
 */
export function withNeededBlocks(
  resolved: ResolvedCheckout,
  needed: readonly CheckoutBlock[]
): ResolvedCheckout {
  let blocks: CheckoutBlock[] = resolved.blocks;
  for (const block of needed) {
    const index = blocks.findIndex((item) => item.type === block.type);
    if (index < 0) blocks = insertRequired(blocks, block.type, block);
    else if (blocks[index].view === "hidden") {
      blocks = blocks.map((item, at) => (at === index ? { ...item, view: block.view } : item));
    }
  }
  if (blocks === resolved.blocks) return resolved;
  return {
    ...resolved,
    blocks: blocks.map((block) => ({
      ...block,
      view: block.view || defaultBlockView(block.type),
      id: (block as Partial<ResolvedCheckoutBlock>).id || `${block.type}-needed`,
    })),
  };
}

/**
 * Splits the body blocks (everything but the header) into steps.
 * Text and dividers travel with the next block that has a step. A step with
 * a single choice is skipped when the template says so; payment always stays.
 * A skipped period moves to the payment step, where it is only named.
 */
export function checkoutSteps(
  blocks: readonly ResolvedCheckoutBlock[],
  choices: CheckoutStepChoices,
  skipSingleChoice: boolean
): CheckoutStep[] {
  const steps: Record<CheckoutStepId, ResolvedCheckoutBlock[]> = {
    tariff: [],
    period: [],
    payment: [],
  };
  let pending: ResolvedCheckoutBlock[] = [];
  let last: CheckoutStepId = "tariff";
  for (const block of blocks) {
    if (block.type === "header") continue;
    const step = STEP_OF[block.type];
    if (!step) {
      pending.push(block);
      continue;
    }
    steps[step].push(...pending, block);
    pending = [];
    last = step;
  }
  if (pending.length) steps[last].push(...pending);
  const result: CheckoutStep[] = [];
  const tariffUseful = choices.tariffs > 1 || (!skipSingleChoice && choices.tariffs === 1);
  if (steps.tariff.some((block) => block.type === "tariffs") && tariffUseful) {
    result.push({ id: "tariff", blocks: steps.tariff });
  } else if (steps.tariff.length) {
    // Comparison or text without a choice: show it with the periods.
    steps.period.unshift(...steps.tariff.filter((block) => block.type !== "tariffs"));
  }
  const periodUseful =
    choices.periods > 1 || choices.addons || (!skipSingleChoice && choices.periods === 1);
  if (steps.period.length && periodUseful) {
    result.push({ id: "period", blocks: steps.period });
  } else if (steps.period.length) {
    steps.payment.unshift(...steps.period);
  }
  result.push({ id: "payment", blocks: steps.payment });
  return result;
}

/**
 * The steps of a window: `own` is the tariff a customer renews. It is not a choice,
 * so it opens the first step whatever its place in the list is.
 */
export function checkoutWindowSteps(
  blocks: readonly ResolvedCheckoutBlock[],
  own: ResolvedCheckoutBlock | null | undefined,
  choices: CheckoutStepChoices,
  skipSingleChoice: boolean
): CheckoutStep[] {
  if (!own) return checkoutSteps(blocks, choices, skipSingleChoice);
  const rest = blocks.filter((block) => block !== own);
  const [first, ...others] = checkoutSteps(rest, { ...choices, tariffs: 0 }, skipSingleChoice);
  return [{ ...first, blocks: [own, ...first.blocks] }, ...others];
}
