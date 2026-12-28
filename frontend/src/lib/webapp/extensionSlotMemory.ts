// Heights of plugin blocks on screen-level extension points, remembered per
// account on this device.
//
// After a start the plugin list, the plugins' modules and their own requests
// arrive after the screen has rendered, so their blocks appeared a few hundred
// milliseconds later and moved what was already shown (on a live store the home
// summary moved down by 75 px). An extension point keeps the place of the blocks
// it had last time until they are drawn again. Only sizes are stored: plugin and
// view ids, the block height and its vertical margins, for the window width they
// were measured at. Nothing of a plugin runs before the current plugin list
// allows it.

export type SlotBox = { h: number; mt: string; mb: string };
export type RememberedSlot = SlotBox & { id: string; after: boolean; view?: string };

type Stored = { w: number; targets: Record<string, RememberedSlot[]> };

export const MAX_EXTENSION_RESERVE_MS = 6000;

const PREFIX = "minishop:extension-slots:";
const MAX_HEIGHT = 2000;
const MAX_SLOTS = 12;
const MAX_TARGETS = 32;
const ID = /^[a-z][a-z0-9_-]{0,63}:[a-z][a-z0-9-]{0,63}$/;
const TARGET = /^[a-z][a-z0-9_.-]{0,95}$/;
const MARGIN = /^-?\d{1,4}(\.\d{1,3})?px$/;

/** A measured box as it may be stored and applied, or null. */
export function cleanBox(box: Partial<SlotBox> | null | undefined): SlotBox | null {
  const h = Number(box?.h);
  if (!Number.isFinite(h) || h < 1 || h > MAX_HEIGHT) return null;
  const margin = (value: unknown) =>
    typeof value === "string" && MARGIN.test(value) ? value : "0px";
  return { h: Math.round(h * 100) / 100, mt: margin(box?.mt), mb: margin(box?.mb) };
}

function storage(): Storage | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

function read(account: string): Stored | null {
  try {
    const saved = JSON.parse(storage()?.getItem(PREFIX + account) || "null") as Stored | null;
    if (
      !saved ||
      !Number.isInteger(saved.w) ||
      saved.w <= 0 ||
      !saved.targets ||
      typeof saved.targets !== "object" ||
      Array.isArray(saved.targets)
    )
      return null;
    return saved;
  } catch {
    return null;
  }
}

/** The blocks `target` had for `account` at this window width, in order. */
export function rememberedSlots(account: string, target: string, width: number): RememberedSlot[] {
  if (!account || !TARGET.test(target)) return [];
  const saved = read(account);
  const list = saved?.w === width ? saved.targets[target] : null;
  if (!Array.isArray(list)) return [];
  return cleanSlots(list);
}

function cleanSlots(list: readonly RememberedSlot[]): RememberedSlot[] {
  const slots = new Map<string, RememberedSlot>();
  for (const slot of list.slice(0, MAX_SLOTS)) {
    const box = cleanBox(slot);
    if (box && typeof slot.id === "string" && ID.test(slot.id) && !slots.has(slot.id))
      slots.set(slot.id, { id: slot.id, view: slot.view, after: slot.after === true, ...box });
  }
  return [...slots.values()];
}

/** Replaces what `target` had; other targets are kept only for the same width. */
export function rememberSlots(
  account: string,
  target: string,
  width: number,
  slots: readonly RememberedSlot[]
): void {
  const store = storage();
  if (!store || !account || !TARGET.test(target) || !Number.isInteger(width) || width <= 0) return;
  const saved = read(account);
  const targets = saved?.w === width ? { ...saved.targets } : {};
  const kept = cleanSlots(slots);
  if (kept.length) targets[target] = kept;
  else delete targets[target];
  const names = Object.keys(targets);
  for (const name of names.slice(0, Math.max(0, names.length - MAX_TARGETS))) delete targets[name];
  try {
    if (Object.keys(targets).length)
      store.setItem(PREFIX + account, JSON.stringify({ w: width, targets }));
    else store.removeItem(PREFIX + account);
  } catch {
    /* Private mode or a full storage: the places are kept only for this page. */
  }
}
