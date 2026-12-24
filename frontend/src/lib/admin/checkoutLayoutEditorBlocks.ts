/**
 * The blocks of one checkout screen in the template editor: their order, their
 * views and the options each of them offers. An option is offered only where the
 * block's view draws it on that screen; what is not offered stays stored and comes
 * back with a view or a screen that does.
 */
import type { CheckoutPreviewTariffs } from "$lib/checkout/previewTariffs";
import { daysToLegacyMonths } from "$lib/webapp/subscriptionPeriods.js";
import {
  TARIFF_CARD_FACTS,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutLead,
  type CheckoutScenario,
  type TariffCardFact,
} from "$lib/checkout/layout";
import { checkoutBlockViews, defaultBlockView } from "$lib/checkout/resolve";

export const REPEATABLE_CHECKOUT_BLOCKS: readonly CheckoutBlockType[] = ["text", "divider"];

export function isRepeatableBlock(type: CheckoutBlockType): boolean {
  return REPEATABLE_CHECKOUT_BLOCKS.includes(type);
}

/** A block is known by its type; own texts and dividers also by their number. */
export function blockKeys(blocks: readonly CheckoutBlock[]): string[] {
  const counted = new Map<CheckoutBlockType, number>();
  return blocks.map(({ type }) => {
    if (!isRepeatableBlock(type)) return type;
    const nth = counted.get(type) ?? 0;
    counted.set(type, nth + 1);
    return `${type}#${nth}`;
  });
}

/** To the owner a hidden view is no view at all: the block is simply not in the window. */
export function isHiddenBlock(block: CheckoutBlock): boolean {
  return block.view === "hidden";
}

/** The views an owner picks from on a screen. */
export function offeredViews(type: CheckoutBlockType, screen: CheckoutScenario): string[] {
  return checkoutBlockViews(type, screen).filter((view) => view !== "hidden");
}

/** The view a block renders with: one the screen cannot draw is the default one. */
export function blockView(block: CheckoutBlock, screen: CheckoutScenario): string {
  const views = checkoutBlockViews(block.type, screen);
  return block.view && views.includes(block.view) ? block.view : views[0];
}

export function newBlock(type: CheckoutBlockType): CheckoutBlock {
  const view = defaultBlockView(type);
  if (type === "tariffs") return { type, view, show: [...DEFAULT_CARD_FACTS] };
  if (type === "periods") return { type, view, badge: "auto", per_month: true };
  if (type === "text") return { type, view, text: {} };
  return { type, view };
}

export function updateBlock(
  blocks: CheckoutBlock[],
  index: number,
  patch: Partial<CheckoutBlock>
): CheckoutBlock[] {
  if (!blocks[index]) return blocks;
  return blocks.map((block, position) =>
    position === index ? withoutEmpty({ ...block, ...patch, type: block.type }) : block
  );
}

export function setBlockView(
  blocks: CheckoutBlock[],
  index: number,
  view: string,
  screen: CheckoutScenario
): CheckoutBlock[] {
  const block = blocks[index];
  if (!block || !checkoutBlockViews(block.type, screen).includes(view)) return blocks;
  // The large card is the one with the badge: without any the view would show no change.
  const unmarked = !block.badge || block.badge === "none";
  return updateBlock(
    blocks,
    index,
    view === "featured" && unmarked ? { view, badge: "auto" } : { view }
  );
}

/** The mark of a period as it was before the view that needs one put its own. */
export type KeptMark = { badge: CheckoutBlock["badge"] };

/**
 * Changes a view the way the owner does it while looking around: the mark "featured" had
 * to bring along goes away with it, unless the owner has chosen a mark since.
 */
export function tryBlockView(
  blocks: CheckoutBlock[],
  index: number,
  view: string,
  screen: CheckoutScenario,
  kept: KeptMark | null
): { blocks: CheckoutBlock[]; kept: KeptMark | null } {
  const before = blocks[index];
  const next = setBlockView(blocks, index, view, screen);
  if (next === blocks || before.type !== "periods" || before.view === view) {
    return { blocks: next, kept };
  }
  if (view === "featured") {
    const brought = next[index].badge !== before.badge;
    return { blocks: next, kept: brought ? { badge: before.badge } : null };
  }
  const leaves = kept && before.view === "featured" && before.badge === "auto";
  return { blocks: leaves ? updateBlock(next, index, { badge: kept.badge }) : next, kept: null };
}

export function withoutEmpty<T extends object>(value: T): T {
  return Object.fromEntries(
    Object.entries(value).filter(([, item]) => item !== undefined && item !== null)
  ) as T;
}

/** What a tariff card shows when its block does not say. */
const DEFAULT_CARD_FACTS: readonly TariffCardFact[] = [
  "description",
  "traffic",
  "devices",
  "from_price",
];

export function cardFacts(block: CheckoutBlock): readonly TariffCardFact[] {
  return block.show || DEFAULT_CARD_FACTS;
}

export function toggleCardFact(
  show: readonly TariffCardFact[],
  fact: TariffCardFact
): TariffCardFact[] {
  const current = new Set(show);
  if (current.has(fact)) current.delete(fact);
  else current.add(fact);
  return TARIFF_CARD_FACTS.filter((item) => current.has(item));
}

/** `locations` is only read from older templates: there is no data to show for it. */
export type OfferedCardFact = Exclude<TariffCardFact, "locations">;

/** What "now" and "next" of a tariff change can say: no price. */
const PAIR_FACTS: readonly TariffCardFact[] = [
  "image",
  "description",
  "traffic",
  "devices",
  "premium",
  "label",
  "corner",
];

/** What stands around the name on a poster. */
const POSTER_FACTS: readonly TariffCardFact[] = [
  "description",
  "traffic",
  "devices",
  "premium",
  "label",
  "corner",
];
/** What is written under tabs, which hold names only. */
const TAB_FACTS: readonly TariffCardFact[] = ["description", "label", "corner"];

/**
 * The card facts a tariff block draws on a screen. The editor offers only these;
 * facts stored earlier stay in the template and come back with a view that draws them.
 * `pictured`: a picture or an object stands behind the window.
 */
export function cardFactChoices(
  block: CheckoutBlock,
  screen: CheckoutScenario,
  pictured = false
): OfferedCardFact[] {
  const view = blockView(block, screen);
  const ribbon = Boolean(block.ribbon) && offersRibbon(block, screen);
  return TARIFF_CARD_FACTS.filter((fact): fact is OfferedCardFact => {
    if (fact === "locations") return false;
    // The customer's own tariff always names its limits and dates; the choice behind it
    // is for one no longer sold.
    if (showsCurrentTariff(block, screen)) {
      return block.current !== "poster" && (fact === "image" || (fact === "label" && pictured));
    }
    // A poster's picture is the window's, and its name is all the print there is.
    if (view === "poster") {
      // A tariff change says there which tariff the new one replaces.
      const replaced = screen === "tariff_change" && fact === "description";
      return POSTER_FACTS.includes(fact) && !replaced;
    }
    if (view === "tabs") {
      return TAB_FACTS.includes(fact) && (pictured || fact === "description");
    }
    if (view === "pair") return PAIR_FACTS.includes(fact);
    // The ribbon is tied where the caption would be.
    if (fact === "label" && ribbon) return false;
    // A tariff change is priced by its transition, not by the month.
    return !(screen === "tariff_change" && fact === "from_price");
  });
}

/** Whether every tariff on sale gets a card of its own, not a row or a tab. */
function drawsCards(block: CheckoutBlock, screen: CheckoutScenario): boolean {
  if (block.type !== "tariffs" || showsCurrentTariff(block, screen)) return false;
  const view = blockView(block, screen);
  return view === "carousel" || view === "grid";
}

/** A tariff's picture: none, inside its card or row, or rising above the card. */
export type TariffPicture = "none" | "inside" | "over";

/** Where the picture can be: above the edge only on cards, not in rows or tabs. */
export function pictureChoices(block: CheckoutBlock, screen: CheckoutScenario): TariffPicture[] {
  if (!cardFactChoices(block, screen).includes("image")) return [];
  const cards = drawsCards(block, screen) || blockView(block, screen) === "pair";
  return cards ? ["none", "inside", "over"] : ["none", "inside"];
}

export function tariffPicture(block: CheckoutBlock, screen: CheckoutScenario): TariffPicture {
  if (!cardFacts(block).includes("image")) return "none";
  return block.image_overflow && pictureChoices(block, screen).includes("over") ? "over" : "inside";
}

export function withTariffPicture(
  block: CheckoutBlock,
  picture: TariffPicture
): Partial<CheckoutBlock> {
  const facts = cardFacts(block);
  const shown = facts.includes("image") === (picture !== "none");
  return {
    show: shown ? [...facts] : toggleCardFact(facts, "image"),
    // Without a picture the choice waits for one, as it was.
    ...(picture === "none" ? {} : { image_overflow: picture === "over" || undefined }),
  };
}

/** Whether the limits can be two big numbers: cards and posters that show traffic or devices. */
export function offersFigures(block: CheckoutBlock, screen: CheckoutScenario): boolean {
  const facts = cardFacts(block);
  const poster = blockView(block, screen) === "poster" && !showsCurrentTariff(block, screen);
  return (
    (poster || drawsCards(block, screen)) &&
    (facts.includes("traffic") || facts.includes("devices"))
  );
}

/** Whether the tariffs are posters to be turned over: the name stands over the picture. */
function drawsPosters(block: CheckoutBlock, screen: CheckoutScenario): boolean {
  return (
    block.type === "tariffs" &&
    blockView(block, screen) === "poster" &&
    !showsCurrentTariff(block, screen)
  );
}

/** On a plate posters are chosen by a strip of names, by the neighbours or by names that turn. */
export function offersSwitcher(
  block: CheckoutBlock,
  screen: CheckoutScenario,
  lead: CheckoutLead
): boolean {
  return lead === "plate" && drawsPosters(block, screen);
}

/**
 * Bars stand beside the numbers of a plate: the tariffs by their traffic, or the
 * places for devices in an add-on purchase.
 */
export function offersScale(
  block: CheckoutBlock,
  screen: CheckoutScenario,
  lead: CheckoutLead
): boolean {
  if (lead !== "plate") return false;
  if (block.type === "addons")
    return (
      offersAddonResult(block, screen) &&
      Boolean(block.result) &&
      blockView(block, screen) === "strip"
    );
  return (
    drawsPosters(block, screen) && Boolean(block.figures) && cardFacts(block).includes("traffic")
  );
}

/** Whether a screen has a name and numbers over its picture, to be put on a plate. */
export function hasLead(blocks: readonly CheckoutBlock[], screen: CheckoutScenario): boolean {
  return blocks.some((block) => {
    if (block.type === "tariffs" && showsCurrentTariff(block, screen)) {
      return block.current === "poster";
    }
    const view = blockView(block, screen);
    return (
      (block.type === "tariffs" && view === "poster") ||
      ((block.type === "addons" || block.type === "amount") && view === "strip")
    );
  });
}

/** Whether a screen has cells that can be glass: a strip of choices. */
export function hasTiles(blocks: readonly CheckoutBlock[], screen: CheckoutScenario): boolean {
  return blocks.some((block) => blockView(block, screen) === "strip");
}

/** Only a renewal has a tariff the customer already pays for. */
export function offersCurrentTariff(block: CheckoutBlock, screen: CheckoutScenario): boolean {
  return block.type === "tariffs" && screen === "renewal";
}

/** Whether a renewal shows that tariff: then the choice is only for one no longer sold. */
export function showsCurrentTariff(block: CheckoutBlock, screen: CheckoutScenario): boolean {
  return offersCurrentTariff(block, screen) && Boolean(block.current) && block.current !== "none";
}

/** Two tariff cards say what changes even with a single target: that step always stays. */
export function skipsSingleChoice(
  screen: CheckoutScenario,
  blocks: readonly CheckoutBlock[]
): boolean {
  return !blocks.some((block) => block.type === "tariffs" && blockView(block, screen) === "pair");
}

/** A gift's ribbon is tied around cards. */
export function offersRibbon(block: CheckoutBlock, screen: CheckoutScenario): boolean {
  return screen === "gift" && drawsCards(block, screen);
}

/** Whether the add-on amounts can start open: sliders, where they go with a period. */
export function offersAddonsExpanded(block: CheckoutBlock, screen: CheckoutScenario): boolean {
  return (
    block.type === "addons" &&
    blockView(block, screen) === "sliders" &&
    (screen === "first_purchase" || screen === "renewal" || screen === "gift")
  );
}

/** Whether the words on cards can be centred: tariff cards, and the mark on period cards. */
export function offersCardAlign(
  blocks: readonly CheckoutBlock[],
  screen: CheckoutScenario
): boolean {
  return blocks.some(
    (block) =>
      drawsCards(block, screen) ||
      (block.type === "periods" && blockView(block, screen) === "cards")
  );
}

/** Whether words above a block are drawn: the window's heading is a caption itself. */
export function offersCaption(block: CheckoutBlock): boolean {
  return block.type !== "header";
}

/** Only an add-on purchase changes a limit the customer already has. */
export function offersAddonResult(block: CheckoutBlock, screen: CheckoutScenario): boolean {
  return block.type === "addons" && screen === "addon";
}

/**
 * What a screen shows of a block: its words, its view and the options that view
 * draws there. Left out, an option counts as its default, so two designs that look
 * alike are equal however they were written down.
 */
export function blockLook(
  block: CheckoutBlock,
  screen: CheckoutScenario,
  pictured = false
): CheckoutBlock {
  const look: CheckoutBlock = { type: block.type, view: blockView(block, screen) };
  if (block.text) look.text = block.text;
  if (block.label && offersCaption(block)) look.label = block.label;
  if (block.type === "tariffs") {
    const offered: readonly TariffCardFact[] = cardFactChoices(block, screen, pictured);
    const shown = cardFacts(block);
    look.show = TARIFF_CARD_FACTS.filter((fact) => offered.includes(fact) && shown.includes(fact));
    if (tariffPicture(block, screen) === "over") look.image_overflow = true;
    if (offersFigures(block, screen)) look.figures = Boolean(block.figures);
    if (offersCurrentTariff(block, screen)) look.current = block.current || "none";
    if (offersRibbon(block, screen)) look.ribbon = Boolean(block.ribbon);
    if (drawsPosters(block, screen)) {
      look.switcher = block.switcher;
      look.scale = Boolean(block.scale);
    }
  } else if (block.type === "periods") {
    look.badge = block.badge ?? "none";
    look.per_month = block.per_month ?? true;
  } else if (block.type === "addons") {
    if (offersAddonsExpanded(block, screen)) look.expanded = Boolean(block.expanded);
    if (offersAddonResult(block, screen)) {
      look.result = Boolean(block.result);
      look.scale = Boolean(block.scale);
    }
  }
  return look;
}

// ---------------------------------------------------------------------------
// Periods the shop sells, for the "best value" badge

/** Lengths offered for the badge while the catalog is not known. */
const USUAL_PERIOD_MONTHS = [1, 3, 6, 12];
const BADGE_MONTHS_LIMIT = 120;

/**
 * Period lengths, in months, that enabled tariffs sell for money or Stars,
 * shortest first. Null while there is no catalog to judge by.
 */
export function soldPeriodMonths(
  source: Pick<CheckoutPreviewTariffs, "tariffs" | "currency"> | null | undefined
): number[] | null {
  if (!source?.tariffs.length) return null;
  const currency = (source.currency || "rub").toLowerCase();
  const sold = new Set<number>();
  for (const tariff of source.tariffs) {
    if (tariff.enabled === false || (tariff.billing_model || "period") !== "period") continue;
    const prices = {
      ...tariff.prices?.[currency],
      ...(currency === "rub" ? tariff.prices_rub : {}),
    };
    for (const period of tariff.enabled_periods || []) {
      const priced = prices[String(period)] != null;
      if (!priced && !(Number(tariff.prices_stars?.[String(period)]) > 0)) continue;
      const months =
        tariff.period_unit === "day" ? (daysToLegacyMonths(period) ?? period / 30) : period;
      if (months > 0) sold.add(months);
    }
  }
  return [...sold].sort((a, b) => a - b);
}

/** The months the badge can be tied to: what the shop sells plus the stored choice. */
export function badgeMonthChoices(
  sold: readonly number[] | null,
  badge: CheckoutBlock["badge"]
): number[] {
  const months = new Set(
    (sold || USUAL_PERIOD_MONTHS).filter(
      (value) => Number.isInteger(value) && value <= BADGE_MONTHS_LIMIT
    )
  );
  if (typeof badge === "number") months.add(badge);
  return [...months].sort((a, b) => a - b);
}

/** The badge is tied to a length no enabled tariff sells, so nobody will see it. */
export function badgeNeverShown(
  sold: readonly number[] | null,
  badge: CheckoutBlock["badge"]
): boolean {
  return typeof badge === "number" && Boolean(sold) && !sold?.includes(badge);
}
