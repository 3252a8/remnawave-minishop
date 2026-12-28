/**
 * The composition of a screen of the cabinet: one engine for every screen.
 *
 * A screen is a list of blocks on a grid of six columns. Each block has its type, a
 * variant where the screen's registry offers some, a width (6 — the whole row, 4 — two
 * thirds, 3 — half, 2 — a third; narrow blocks stand side by side) and whether it is
 * hidden. A group of buttons has a layout, an order and hidden buttons; the blocks stand
 * at the top, the middle or the bottom of the screen with the theme's spacing.
 *
 * `builder.json` keeps the list (`screens.<screen>.blocks`); the theme entry keeps its
 * arrangement (`layout.<screen>`: `order`, `hidden`, `width`, `variant`, `buttons`,
 * `align`, `spacing`), read leniently here. A screen's registry (`homeComposition.ts`
 * for the home screen) says which blocks, variants and buttons there are. The grid is
 * CSS (`styles/theme-composition.css`): no script of a theme. Mirrors
 * `backend/config/theme_packages/builder_composition.py` and
 * `backend/config/webapp_theme_composition.py`.
 */

import { isPluginBlock } from "./pluginBlocks";
import { byBlockLayout, readByBlock, readOutline, type BlockOutline } from "./blockOutline";
import { readPicture, type BlockPicture } from "./blockPicture";
import { blockRows, COLUMNS } from "./blockRows";
import { isPhoneWidth, type PhoneWidth } from "./phoneWidths";

export const BLOCK_WIDTHS = [6, 4, 3, 2] as const;
export type BlockWidth = (typeof BLOCK_WIDTHS)[number];
export const SCREEN_ALIGNS = ["start", "center", "end"] as const;
export type ScreenAlign = (typeof SCREEN_ALIGNS)[number];
export const BUTTONS_LAYOUTS = ["stack", "pair", "main_pair", "icons", "tiles"] as const;
export type ButtonsLayout = (typeof BUTTONS_LAYOUTS)[number];
export const SPACING_NAMES = ["gap", "pad", "top"] as const;
export type SpacingName = (typeof SPACING_NAMES)[number];
export type CompositionSpacing = Partial<Record<SpacingName, number>>;

/** A block of a screen's list in `builder.json`. */
export type CompositionBlock<T extends string = string, P = unknown> = {
  type: T;
  variant?: string;
  width?: BlockWidth;
  /** On a phone; unset, the core decides (`phoneWidths.ts`). */
  phone_width?: PhoneWidth;
  hidden?: boolean;
  params?: P;
  /** A plugin's block that only keeps its place here and looks as the plugin's own place. */
  kept?: boolean;
  /** A line, a halo and a tint around the block's card (`blockOutline.ts`). */
  outline?: BlockOutline;
  /** A figure or a picture on the block's card (`blockPicture.ts`). */
  picture?: BlockPicture;
};

/** A button of a screen's group in `builder.json`. */
export type CompositionButton<B extends string = string> = { type: B; hidden?: boolean };

/** What a screen offers: its blocks, their variants, its buttons. */
export type CompositionRegistry<T extends string, B extends string = string> = {
  /** Every block of the screen. */
  blocks: readonly T[];
  /** The order the core draws them in, the first on top. */
  coreOrder: readonly T[];
  /** The variants of a block, the first the core's own. */
  variants: Partial<Record<T, readonly string[]>>;
  /** Blocks the variant of which the arrangement carries (`layout.<screen>.variant`). */
  layoutVariants: readonly T[];
  /** Blocks that are never hidden. */
  pinned: readonly T[];
  /** Blocks a screen shows only when the theme lists them. */
  offByDefault: readonly T[];
  /** Blocks without a card of their own: no outline and no picture (`blockOutline.ts`). */
  unoutlined?: readonly T[];
  /** Blocks half a phone is too narrow for: no `phone_width`. */
  wideOnPhone: readonly T[];
  /** A block a list does not name stands right after another one (its former part). */
  follows?: Partial<Record<T, T>>;
  /** The buttons of the group, in the core's order, and those it shows unless hidden. */
  buttons: readonly B[];
  coreButtons: readonly B[];
  /** The bounds of the spacing in pixels and the core's own values. */
  spacing: Record<SpacingName, { min: number; max: number; step: number; core: number }>;
};

/** A block as a screen draws it. */
export type ComposedCell<T extends string = string> = {
  type: T;
  variant: string;
  width: BlockWidth;
  phone_width?: PhoneWidth;
  hidden: boolean;
  kept?: boolean;
  outline?: BlockOutline;
  picture?: BlockPicture;
};

/** The arrangement of a screen in the theme entry, read leniently. */
export type Arrangement<T extends string = string> = {
  order: T[];
  hidden: T[];
  width: Partial<Record<T, BlockWidth>>;
  phone_width?: Partial<Record<T, PhoneWidth>>;
  variant: Partial<Record<T, string>>;
  /** The blocks of plugins that only keep their place among the listed. */
  kept?: T[];
  outline?: Partial<Record<T, BlockOutline>>;
  picture?: Partial<Record<T, BlockPicture>>;
};

export type ButtonsArrangement<B extends string = string> = {
  layout: ButtonsLayout | "";
  order: B[];
  hidden: B[];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function known<T extends string>(value: unknown, all: readonly T[]): T[] {
  const out: T[] = [];
  if (!Array.isArray(value)) return out;
  for (const item of value)
    if ((all as readonly unknown[]).includes(item) && !out.includes(item as T)) out.push(item as T);
  return out;
}

/**
 * A block of a screen's list: the registry's or a plugin's (`pluginBlocks.ts`), which any
 * screen takes. Only the engine meets the plugins' (`ScreenComposition.svelte` draws them),
 * so the screens keep the types of their own blocks.
 */
function isListed<T extends string>(type: unknown, all: readonly T[]): type is T {
  return (all as readonly unknown[]).includes(type) || isPluginBlock(type);
}

function listed<T extends string>(value: unknown, all: readonly T[]): T[] {
  return Array.isArray(value) ? [...new Set(value.filter((type) => isListed(type, all)))] : [];
}

export function isBlockWidth(value: unknown): value is BlockWidth {
  return (BLOCK_WIDTHS as readonly unknown[]).includes(value);
}

/** `layout.<screen>` of a theme entry as the server reads it (`HomeLayout`). */
export function readArrangement<T extends string>(
  value: unknown,
  registry: CompositionRegistry<T>
): Arrangement<T> {
  const source = isRecord(value) ? value : {};
  const width: Partial<Record<T, BlockWidth>> = {};
  if (isRecord(source.width))
    for (const [type, w] of Object.entries(source.width))
      if (isListed(type, registry.blocks) && isBlockWidth(w) && w !== 6) width[type] = w;
  const phone: Partial<Record<T, PhoneWidth>> = {};
  if (isRecord(source.phone_width))
    for (const [type, w] of Object.entries(source.phone_width))
      if (
        isListed(type, registry.blocks) &&
        !registry.wideOnPhone.includes(type) &&
        isPhoneWidth(w)
      )
        phone[type] = w;
  const variant: Partial<Record<T, string>> = {};
  if (isRecord(source.variant))
    for (const [type, v] of Object.entries(source.variant))
      if (
        (registry.layoutVariants as readonly string[]).includes(type) &&
        typeof v === "string" &&
        (registry.variants[type as T] || []).includes(v)
      )
        variant[type as T] = v;
  return {
    order: listed(source.order, registry.blocks),
    hidden: known(source.hidden, registry.blocks).filter((type) => !registry.pinned.includes(type)),
    width,
    ...(Object.keys(phone).length ? { phone_width: phone } : {}),
    variant,
    ...(Array.isArray(source.kept) ? { kept: listed<T>(source.kept, []) } : {}),
    ...carried(source, "outline", readOutline, registry),
    ...carried(source, "picture", readPicture, registry),
  };
}

/** The outlines or the pictures of an arrangement; it carries the field only with some. */
function carried<T extends string, K extends "outline" | "picture", V>(
  source: Record<string, unknown>,
  field: K,
  read: (value: unknown) => V | null,
  registry: CompositionRegistry<T>
): { [key in K]?: Partial<Record<T, V>> } {
  const isBlock = (type: string): type is T => isListed(type, registry.blocks);
  const items = readByBlock(source[field], isBlock, registry.unoutlined ?? [], read);
  return Object.keys(items).length
    ? ({ [field]: items } as { [key in K]?: Partial<Record<T, V>> })
    : {};
}

export function readButtons<B extends string>(
  value: unknown,
  registry: CompositionRegistry<string, B>
): ButtonsArrangement<B> {
  const source = isRecord(value) ? value : {};
  return {
    layout: (BUTTONS_LAYOUTS as readonly unknown[]).includes(source.layout)
      ? (source.layout as ButtonsLayout)
      : "",
    order: known(source.order, registry.buttons),
    hidden: known(source.hidden, registry.buttons),
  };
}

export function readAlign(value: unknown): ScreenAlign | "" {
  return (SCREEN_ALIGNS as readonly unknown[]).includes(value) ? (value as ScreenAlign) : "";
}

export function readSpacing(
  value: unknown,
  registry: Pick<CompositionRegistry<string>, "spacing">
): CompositionSpacing {
  const out: CompositionSpacing = {};
  if (!isRecord(value)) return out;
  for (const name of SPACING_NAMES) {
    const raw = value[name];
    const { min, max } = registry.spacing[name];
    if (typeof raw === "number" && Number.isInteger(raw) && raw >= min && raw <= max)
      out[name] = raw;
  }
  return out;
}

/**
 * The blocks to draw, in order: the listed first, the rest in the core's order; a block
 * a screen shows only when listed stays out when it is not. Hidden blocks are left out.
 */
export function composedCells<T extends string>(
  arrangement: Arrangement<T>,
  registry: CompositionRegistry<T>,
  variants: Partial<Record<T, string>> = {}
): ComposedCell<T>[] {
  const order = withFollowers(
    arrangement.order,
    registry,
    (type) => type,
    (type) => type
  );
  const hidden = hiddenWithFollowers(arrangement.order, arrangement.hidden, registry);
  const rest = registry.coreOrder.filter(
    (type) => !order.includes(type) && !registry.offByDefault.includes(type)
  );
  return [...order, ...rest]
    .filter((type) => !hidden.includes(type))
    .map((type) => ({
      type,
      variant: variants[type] ?? arrangement.variant[type] ?? registry.variants[type]?.[0] ?? "",
      width: arrangement.width[type] ?? 6,
      ...(arrangement.phone_width?.[type] ? { phone_width: arrangement.phone_width[type] } : {}),
      hidden: false,
      ...(arrangement.kept?.includes(type) ? { kept: true } : {}),
      ...(arrangement.outline?.[type] ? { outline: arrangement.outline[type] } : {}),
      ...(arrangement.picture?.[type] ? { picture: arrangement.picture[type] } : {}),
    }));
}

/**
 * The blocks of every row the theme fills with several of them. A neighbour with
 * nothing to show today (the menu without buttons, no trial) then leaves no hole: the
 * others take its place. A sixth of a row no width can take is shared too. A block the
 * theme leaves alone in its row keeps the width it was given.
 */
export function filledRows<T extends string>(
  cells: readonly { type: T; width?: BlockWidth }[]
): Set<T> {
  const filled = new Set<T>();
  const widthOf = (cell: { width?: BlockWidth }) => cell.width ?? COLUMNS;
  for (const row of blockRows(cells, widthOf))
    if (row.length > 1 && row.reduce((sum, cell) => sum + widthOf(cell), 0) >= COLUMNS - 1)
      row.forEach((cell) => filled.add(cell.type));
  return filled;
}

/**
 * A list with every block that follows another one (`registry.follows`) put right after it
 * when the list names the other one and not the follower.
 */
export function withFollowers<T extends string, I>(
  items: readonly I[],
  registry: Pick<CompositionRegistry<T>, "follows">,
  make: (type: T, leader: I) => I,
  typeOf: (item: I) => T
): I[] {
  const out = [...items];
  for (const [follower, leader] of Object.entries(registry.follows || {}) as [T, T][]) {
    if (out.some((item) => typeOf(item) === follower)) continue;
    const at = out.findIndex((item) => typeOf(item) === leader);
    if (at >= 0) out.splice(at + 1, 0, make(follower, out[at]));
  }
  return out;
}

/** The followers a list does not name are hidden with the block they followed. */
export function hiddenWithFollowers<T extends string>(
  order: readonly T[],
  hidden: readonly T[],
  registry: Pick<CompositionRegistry<T>, "follows">
): T[] {
  const out = [...hidden];
  for (const [follower, leader] of Object.entries(registry.follows || {}) as [T, T][])
    if (!order.includes(follower) && hidden.includes(leader) && !out.includes(follower))
      out.push(follower);
  return out;
}

/** The arrangement of the theme entry a list gives, as `blocks_layout()`. */
export function blocksLayout<T extends string>(
  blocks: readonly CompositionBlock<T>[],
  layoutVariants: readonly T[]
): Record<string, unknown> {
  const out: Record<string, unknown> = {
    order: blocks.map((block) => block.type),
    hidden: blocks.filter((block) => block.hidden).map((block) => block.type),
  };
  const kept = blocks.filter((block) => block.kept).map((block) => block.type);
  if (kept.length) out.kept = kept;
  const width = Object.fromEntries(
    blocks
      .filter((block) => block.width !== undefined && block.width !== 6)
      .map((block) => [block.type, block.width])
  );
  if (Object.keys(width).length) out.width = width;
  const phone = blocks.flatMap(({ type, phone_width }) =>
    phone_width === undefined ? [] : [[type, phone_width]]
  );
  if (phone.length) out.phone_width = Object.fromEntries(phone);
  const variant = Object.fromEntries(
    blocks
      .filter((block) => block.variant && layoutVariants.includes(block.type))
      .map((block) => [block.type, block.variant])
  );
  if (Object.keys(variant).length) out.variant = variant;
  const outline = byBlockLayout(blocks, "outline");
  if (outline) out.outline = outline;
  const picture = byBlockLayout(blocks, "picture");
  if (picture) out.picture = picture;
  return out;
}

/** The group of buttons of the theme entry, as `buttons_layout()`. */
export function buttonsLayout<B extends string>(
  layout: string | undefined,
  items: readonly CompositionButton<B>[] | undefined
): Record<string, unknown> | undefined {
  const out: Record<string, unknown> = {};
  if (layout) out.layout = layout;
  if (items?.length) {
    out.order = items.map((item) => item.type);
    out.hidden = items.filter((item) => item.hidden).map((item) => item.type);
  }
  return Object.keys(out).length ? out : undefined;
}

/** The buttons to draw, in order: the listed first, then the core's; hidden ones left out. */
export function composedButtons<B extends string>(
  arrangement: ButtonsArrangement<B>,
  registry: CompositionRegistry<string, B>
): B[] {
  const rest = registry.coreButtons.filter((type) => !arrangement.order.includes(type));
  return [...arrangement.order, ...rest].filter((type) => !arrangement.hidden.includes(type));
}

// The editor's list -------------------------------------------------------------

/**
 * Every block of a screen for the editor, in order: those of the draft, then the rest
 * in the core's order (a block shown only when listed comes hidden).
 */
export function editorBlocks<T extends string, P>(
  blocks: readonly CompositionBlock<T, P>[] | undefined,
  registry: CompositionRegistry<T>
): CompositionBlock<T, P>[] {
  const own = withFollowers(
    (blocks || []).filter((block) => isListed(block.type, registry.blocks)),
    registry,
    // An unnamed follower takes the place and the visibility of the block it followed.
    (type, leader) => (leader.hidden ? { type, hidden: true } : { type }),
    (block) => block.type
  );
  const listed = own.map((block) => block.type);
  const rest = registry.coreOrder
    .filter((type) => !listed.includes(type))
    .map((type): CompositionBlock<T, P> =>
      registry.offByDefault.includes(type) ? { type, hidden: true } : { type }
    );
  return [...own, ...rest];
}

/**
 * Whether a list says no more than the core's own: its blocks in the core's order, each as
 * the core draws it. The editor writes no such list, so a change taken back leaves nothing.
 */
export function isCoreList<T extends string, P>(
  blocks: readonly CompositionBlock<T, P>[],
  registry: CompositionRegistry<T>
): boolean {
  return (
    blocks.length === registry.coreOrder.length &&
    blocks.every(({ type, variant, width, hidden, ...rest }, index) => {
      if (type !== registry.coreOrder[index]) return false;
      if (Boolean(hidden) !== registry.offByDefault.includes(type)) return false;
      if ((width ?? 6) !== 6 || (variant && variant !== registry.variants[type]?.[0])) return false;
      return Object.values(rest).every((value) => value === undefined);
    })
  );
}

/** Every button of a group for the editor: the draft's, then the rest (the new ones hidden). */
export function editorButtons<B extends string>(
  items: readonly CompositionButton<B>[] | undefined,
  registry: CompositionRegistry<string, B>
): CompositionButton<B>[] {
  const own = (items || []).filter((item) => registry.buttons.includes(item.type));
  const listed = own.map((item) => item.type);
  const rest = registry.buttons
    .filter((type) => !listed.includes(type))
    .map((type): CompositionButton<B> =>
      registry.coreButtons.includes(type) ? { type } : { type, hidden: true }
    );
  return [...own, ...rest];
}

/** An item moved from one place of a list to another. */
export function moved<I>(items: readonly I[], from: number, to: number): I[] {
  const out = items.slice();
  if (from < 0 || from >= out.length || to < 0 || to >= out.length) return out;
  const [item] = out.splice(from, 1);
  out.splice(to, 0, item);
  return out;
}

/** An item of a list changed in place; `undefined` values are dropped. */
export function changed<I extends { type: string }>(
  items: readonly I[],
  type: string,
  change: Partial<I>
): I[] {
  return items.map((item) => {
    if (item.type !== type) return item;
    const next = { ...item, ...change } as Record<string, unknown>;
    for (const [key, value] of Object.entries(next))
      if (value === undefined || value === false) delete next[key];
    return next as I;
  });
}
