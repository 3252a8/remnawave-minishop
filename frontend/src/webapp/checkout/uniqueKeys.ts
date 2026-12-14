/**
 * Keys for lists the server sends. Svelte stops drawing when two items of a keyed
 * list share a key, and a payment window must open whatever the store's catalog holds.
 */

/** A key for every item, in order; a repeated one gets a number, so each can be chosen. */
export function uniqueKeys<Item>(items: readonly Item[], keyOf: (item: Item) => unknown): string[] {
  const used = new Set<string>();
  return items.map((item) => {
    const own = String(keyOf(item) ?? "");
    let key = own;
    for (let copy = 2; used.has(key); copy += 1) key = `${own}#${copy}`;
    used.add(key);
    return key;
  });
}

/** The items without copies of an earlier one, where a copy offers nothing new. */
export function withoutRepeats<Item>(
  items: readonly Item[],
  keyOf: (item: Item) => unknown
): Item[] {
  const seen = new Set<unknown>();
  return items.filter((item) => {
    const key = keyOf(item);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
