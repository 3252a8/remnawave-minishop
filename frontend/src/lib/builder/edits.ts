/**
 * Whole parts of a draft at once: "Take from…" copies the values of a part from another
 * draft, "Reset as in…" takes them back to the base. A draft keeps only what differs
 * from its base, so going back to the base removes the values. Parts are named by
 * dotted paths (`style.looks.surface`, `screens.cabinet.home`).
 */
import { cloneValue } from "./draft";

type Record_ = Record<string, unknown>;

function isRecord(value: unknown): value is Record_ {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function valueAt(value: unknown, path: readonly string[]): unknown {
  let node = value;
  for (const part of path) {
    if (!isRecord(node)) return undefined;
    node = node[part];
  }
  return node;
}

/** Sets or removes one value; objects left empty on the way are removed too. */
function withValue(root: Record_, path: readonly string[], value: unknown): void {
  const [part, ...rest] = path;
  if (!part) return;
  if (!rest.length) {
    if (value === undefined) delete root[part];
    else root[part] = cloneValue(value);
    return;
  }
  const child = isRecord(root[part]) ? root[part] : {};
  withValue(child, rest, value);
  if (Object.keys(child).length) root[part] = child;
  else delete root[part];
}

/** The draft with these parts as `source` has them; what `source` leaves out goes too. */
export function takeKeys<T extends object>(draft: T, source: object, keys: readonly string[]): T {
  const next = cloneValue(draft) as Record_;
  for (const key of keys) {
    const path = key.split(".");
    withValue(next, path, valueAt(source, path));
  }
  return next as T;
}

/** The draft without these parts: they are as in its base again. */
export function resetKeys<T extends object>(draft: T, keys: readonly string[]): T {
  const next = cloneValue(draft) as Record_;
  for (const key of keys) withValue(next, key.split("."), undefined);
  return next as T;
}

/** Whether the draft sets any of these parts. */
export function hasKeys(draft: object, keys: readonly string[]): boolean {
  return keys.some((key) => valueAt(draft, key.split(".")) !== undefined);
}

/** The draft with one part set; `undefined` takes it back to the base. */
export function setKey<T extends object>(draft: T, key: string, value: unknown): T {
  const next = cloneValue(draft) as Record_;
  withValue(next, key.split("."), value === "" ? undefined : value);
  return next as T;
}

/** The value of one part of a draft, or `undefined` when the base decides. */
export function keyValue(draft: object, key: string): unknown {
  return valueAt(draft, key.split("."));
}
