/**
 * Pure helpers of the checkout template editor that are about the template as a whole:
 * unsaved changes, words, tariff looks, classic's store settings and files. They return
 * new values and never mutate their input. The screens are in `checkoutScreens.ts`, the
 * order of their blocks in `checkoutOrder.ts`, one block's options in
 * `checkoutLayoutEditorBlocks.ts`.
 */
import type {
  CheckoutBlock,
  CheckoutBlockType,
  CheckoutLayout,
  CheckoutTariffAppearance,
  LocalizedText,
} from "$lib/checkout/layout";
import { withoutEmpty } from "./checkoutLayoutEditorBlocks";

export const CHECKOUT_TEXT_LIMIT = 500;
export const CHECKOUT_LABEL_LIMIT = 40;
export const CHECKOUT_NAME_LIMIT = 60;

/** A plain deep copy. */
export function cloneLayout<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function sortedValue(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(sortedValue);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.keys(value)
        .sort()
        .filter((key) => (value as Record<string, unknown>)[key] !== undefined)
        .map((key) => [key, sortedValue((value as Record<string, unknown>)[key])])
    );
  }
  return value;
}

export function sameValue(left: unknown, right: unknown): boolean {
  return JSON.stringify(sortedValue(left)) === JSON.stringify(sortedValue(right));
}

/** A key-order independent fingerprint, for unsaved-changes tracking. */
export function layoutSignature(layout: CheckoutLayout | null | undefined): string {
  return layout ? JSON.stringify(sortedValue(layout)) : "";
}

export function isLayoutDirty(draft: CheckoutLayout | null, savedSignature: string): boolean {
  return Boolean(draft) && layoutSignature(draft) !== savedSignature;
}

/**
 * The name of a copy: the words around the name stay, the name is cut so that the whole
 * fits the limit. The server counts whole characters, as this does.
 */
export function copiedName(name: string, wrap: (name: string) => string): string {
  const whole = wrap(name);
  const extra = [...whole].length - CHECKOUT_NAME_LIMIT;
  if (extra <= 0) return whole;
  const letters = [...name];
  return wrap(
    `${letters
      .slice(0, Math.max(0, letters.length - extra - 1))
      .join("")
      .trim()}…`
  );
}

export function findBlock(
  layout: CheckoutLayout,
  type: CheckoutBlockType
): CheckoutBlock | undefined {
  return layout.blocks.find((block) => block.type === type);
}

/** What a store can change in classic; the values live in the store settings. */
export type ClassicSettings = {
  methodsMode: "dropdown" | "buttons";
  addonsExpanded: boolean;
  valueAnimation: boolean;
};

/** The views classic's own window can draw its payment methods with. */
export const CLASSIC_METHOD_VIEWS = { select: "dropdown", grid: "buttons" } as const;

/** Classic as the store's settings draw it; mirrors `classic_layout_for` on the server. */
export function withClassicSettings(
  layout: CheckoutLayout,
  settings: ClassicSettings
): CheckoutLayout {
  return {
    ...layout,
    animate_values: settings.valueAnimation,
    blocks: layout.blocks.map((block) => {
      if (block.type === "methods") {
        return { ...block, view: settings.methodsMode === "buttons" ? "grid" : "select" };
      }
      if (block.type !== "addons") return block;
      const { expanded: _expanded, ...closed } = block;
      return settings.addonsExpanded ? { ...closed, expanded: true } : closed;
    }),
  };
}

export function localizedValue(text: LocalizedText | undefined, language: string): string {
  return text?.[language] || "";
}

/** Sets one language; an empty value removes it, an empty map becomes undefined. */
export function setLocalizedValue(
  text: LocalizedText | undefined,
  language: string,
  value: string,
  limit: number
): LocalizedText | undefined {
  const next: LocalizedText = { ...(text || {}) };
  const clean = value.slice(0, limit);
  if (clean.trim()) next[language] = clean;
  else delete next[language];
  return Object.keys(next).length ? next : undefined;
}

/**
 * A template's name is read in the admin only, so it is one name, kept under the
 * admin's language; the other languages fall back to it.
 */
export function oneName(value: string, language: string): LocalizedText {
  // Signs outside the basic plane count as one, as the server counts them.
  const clean = [...value].slice(0, CHECKOUT_NAME_LIMIT).join("");
  return clean.trim() ? { [language]: clean } : {};
}

/** The name in the admin's language, or the one a template has in another. */
export function nameIn(name: LocalizedText | undefined, language: string): string {
  return name?.[language] || name?.ru || name?.en || Object.values(name || {}).find(Boolean) || "";
}

/** One or two visible characters (emoji count as one). */
export function cornerMark(value: string): string {
  return Array.from(value.trim()).slice(0, 2).join("");
}

/**
 * The key a tariff's look is stored under: its own, or the latest of its former
 * keys when the tariff was renamed after the look was set.
 */
export function tariffLookKey(
  looks: CheckoutLayout["tariffs"],
  key: string,
  legacyKeys: readonly string[] = []
): string {
  if (looks[key]) return key;
  return [...legacyKeys].reverse().find((legacy) => looks[legacy]) ?? key;
}

/** Changes a tariff's look; a look kept under a former key moves to the current one. */
export function setTariffAppearance(
  layout: CheckoutLayout,
  tariffKey: string,
  patch: Partial<CheckoutTariffAppearance>,
  legacyKeys: readonly string[] = []
): CheckoutLayout {
  const current = layout.tariffs[tariffLookKey(layout.tariffs, tariffKey, legacyKeys)];
  const merged = withoutEmpty({ ...(current || {}), ...patch });
  if (merged.corner !== undefined) {
    const corner = cornerMark(merged.corner);
    if (corner) merged.corner = corner;
    else delete merged.corner;
  }
  if (merged.image === "") delete merged.image;
  if (merged.accent === "") delete merged.accent;
  if (merged.label && !Object.keys(merged.label).length) delete merged.label;
  const tariffs = { ...layout.tariffs };
  // A former key left behind would bring the old look back once this one is emptied.
  for (const legacy of legacyKeys) delete tariffs[legacy];
  if (Object.keys(merged).length) tariffs[tariffKey] = merged;
  else delete tariffs[tariffKey];
  return { ...layout, tariffs };
}

type KeyedTariff = { key: string; legacy_keys?: string[] };

/** The template with every look under its tariff's current key, for the preview. */
export function withCurrentTariffKeys(
  layout: CheckoutLayout,
  catalog: readonly KeyedTariff[] | undefined
): CheckoutLayout {
  let next = layout;
  for (const { key, legacy_keys: legacyKeys } of catalog || []) {
    if (tariffLookKey(layout.tariffs, key, legacyKeys) !== key) {
      next = setTariffAppearance(next, key, {}, legacyKeys);
    }
  }
  return next;
}

/** Whether a validation error path is about this tariff's look, under any of its keys. */
export function isTariffLookError(path: string, keys: readonly string[]): boolean {
  return keys.some((key) => path === `tariffs.${key}` || path.startsWith(`tariffs.${key}.`));
}

// ---------------------------------------------------------------------------
// Files

export type ImportedLayout = { layout: Record<string, unknown> } | { error: string };

/** Reads an exported JSON file; the server validates the shape on import. */
export function parseLayoutFile(text: string): ImportedLayout {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return { error: "checkout_layout_import_not_json" };
  }
  const candidate =
    value && typeof value === "object" && "layout" in value
      ? (value as { layout: unknown }).layout
      : value;
  if (!candidate || typeof candidate !== "object" || Array.isArray(candidate))
    return { error: "checkout_layout_import_not_layout" };
  const record = candidate as Record<string, unknown>;
  if (!Array.isArray(record.blocks) && !record.based_on)
    return { error: "checkout_layout_import_not_layout" };
  return { layout: record };
}

export function layoutExportText(layout: CheckoutLayout): string {
  return JSON.stringify(layout, null, 2) + "\n";
}

export function layoutFileName(layout: Pick<CheckoutLayout, "key">): string {
  return `checkout-layout-${layout.key || "custom"}.json`;
}
