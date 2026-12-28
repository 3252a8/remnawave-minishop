/**
 * The blocks of plugins in the theme contract (docs/features/theme-contract.md). The Core
 * names the wrapper of a block `plugin.<plugin>.<view>`: by the view, not by its place,
 * since one view may stand on several places of a screen. What the theme frames is the card
 * inside: an element the plugin marks with `data-part-base="card"`, or the root of a block
 * drawn with the Core's class `card` (or the only element of a root that merely wraps it),
 * which the Core marks itself. A block with a look of its own is left as it is.
 */

/** `plugin.<plugin>.<view>`, the value of `data-part` on the wrapper of a block. */
export function pluginPart(plugin: string, view: string): string {
  return `plugin.${plugin}.${view}`;
}

/** Marks the roots of a block that are the Core's cards; the plugin's own mark stays. */
export function markPluginCards(host: Pick<Element, "children">): void {
  for (const root of Array.from(host.children)) {
    const inner = root.children.length === 1 ? root.children[0] : undefined;
    const card = root.classList.contains("card") ? root : inner;
    if (card?.classList.contains("card") && !card.hasAttribute("data-part-base"))
      card.setAttribute("data-part-base", "card");
  }
}
