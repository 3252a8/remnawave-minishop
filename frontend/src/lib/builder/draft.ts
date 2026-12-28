/**
 * The draft of an appearance editor (a checkout template, a theme): copies, comparison
 * that ignores the order of keys, unsaved changes, the name of a copy and texts kept
 * per language. Pure helpers: they return new values and never change their input.
 */

/** A text in several languages; a missing language falls back elsewhere. */
export type LocalizedText = Partial<Record<string, string>>;

/** A plain deep copy. */
export function cloneValue<T>(value: T): T {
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
export function valueSignature(value: unknown): string {
  return value ? JSON.stringify(sortedValue(value)) : "";
}

export function isDraftDirty(draft: unknown, savedSignature: string): boolean {
  return Boolean(draft) && valueSignature(draft) !== savedSignature;
}

/**
 * The name of a copy: the words around the name stay, the name is cut so that the whole
 * fits the limit. The server counts whole characters, as this does.
 */
export function copiedName(name: string, wrap: (name: string) => string, limit: number): string {
  const whole = wrap(name);
  const extra = [...whole].length - limit;
  if (extra <= 0) return whole;
  const letters = [...name];
  return wrap(
    `${letters
      .slice(0, Math.max(0, letters.length - extra - 1))
      .join("")
      .trim()}…`
  );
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
