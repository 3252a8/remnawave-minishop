/**
 * The outline of a block of a screen (`outline` of a block in `builder.json`, `outline`
 * of `layout.<screen>` in the theme entry): a solid line around the block's card in the
 * accent or a colour of its own, a soft halo around it and a light tint of the card from
 * the left. Off without the field; on, every value unset is the default: the accent,
 * 2 px, a halo of 3 px and the tint. The cell carries it as `data-outline`
 * and variables, `styles/theme-composition.css` draws it on the card in the cell.
 * Mirrors `backend/config/theme_packages/builder_composition.py` (`BlockOutline`).
 */

export type BlockOutline = { color?: string; width?: number; halo?: number; tint?: boolean };

export const OUTLINE_WIDTH = { min: 1, max: 4, core: 2 } as const;
export const OUTLINE_HALO = { min: 0, max: 8, core: 3 } as const;
const COLOR = /^#[0-9a-f]{6}$/;

const within = (value: unknown, bounds: { min: number; max: number }) =>
  typeof value === "number" &&
  Number.isInteger(value) &&
  value >= bounds.min &&
  value <= bounds.max;

/** An outline read leniently: what is wrong is dropped, a record that is not one is no outline. */
export function readOutline(value: unknown): BlockOutline | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const raw = value as Record<string, unknown>;
  const out: BlockOutline = {};
  if (typeof raw.color === "string" && COLOR.test(raw.color)) out.color = raw.color;
  if (within(raw.width, OUTLINE_WIDTH)) out.width = raw.width as number;
  if (within(raw.halo, OUTLINE_HALO)) out.halo = raw.halo as number;
  if (typeof raw.tint === "boolean") out.tint = raw.tint;
  return out;
}

/**
 * What the blocks with a card of their own carry by type (`layout.<screen>.outline`,
 * `.picture`), each read by `read`; an unknown block or one without a card is dropped.
 */
export function readByBlock<T extends string, V>(
  value: unknown,
  isBlock: (type: string) => type is T,
  cardless: readonly string[],
  read: (value: unknown) => V | null
): Partial<Record<T, V>> {
  const out: Partial<Record<T, V>> = {};
  if (!value || typeof value !== "object" || Array.isArray(value)) return out;
  for (const [type, raw] of Object.entries(value)) {
    if (!isBlock(type) || cardless.includes(type)) continue;
    const item = read(raw);
    if (item) out[type] = item;
  }
  return out;
}

/** A field of the blocks of a list by type, as `blocks_layout()` writes it; none, no field. */
export function byBlockLayout<K extends string, V>(
  blocks: readonly ({ type: string } & { [key in K]?: V })[],
  field: K
): Record<string, V> | null {
  const listed = blocks.filter((block) => block[field]);
  return listed.length
    ? Object.fromEntries(listed.map((block) => [block.type, block[field] as V]))
    : null;
}

/** The variables of an outlined cell; the tint is its attribute. */
export function outlineStyle(outline: BlockOutline): string {
  return [
    `--block-outline:${outline.color || "var(--accent)"}`,
    `--block-outline-width:${outline.width ?? OUTLINE_WIDTH.core}px`,
    `--block-halo:${outline.halo ?? OUTLINE_HALO.core}px`,
  ].join(";");
}
