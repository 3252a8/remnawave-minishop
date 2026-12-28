/**
 * «Compact» of the subscription says all in one card, so choosing it hides the blocks that
 * would say the same beside it. Leaving it while the editor is open brings back those this
 * choice hid; a block the owner hides or shows by its eye is the owner's from then on.
 */
import type { ThemeBuilder } from "$lib/theme/builder";
import { changed } from "$lib/theme/composition";
import type { HomeBlock } from "$lib/webapp/homeLayout";
import { hasDesktop, homeBlocksOf, withHomeBlocks, type HomeList } from "./themeHomeEditor";

/** What the compact card says itself. */
export const SAID_BY_COMPACT: readonly HomeBlock[] = [
  "traffic",
  "premium_traffic",
  "devices",
  "balance",
];

/** The blocks the choice of «Compact» hid, for each list, while the editor is open. */
export type HiddenByCompact = Record<HomeList, Set<string>>;
export const hiddenByCompact = (): HiddenByCompact => ({ phone: new Set(), desktop: new Set() });
/** Kept while the owner walks between the sections; another theme starts anew. */
export const compactHome = hiddenByCompact();

export function forgetCompactHome(hidden: HiddenByCompact = compactHome): void {
  hidden.phone.clear();
  hidden.desktop.clear();
}

/** The last choice of «Compact» hid something. */
export const compactHid = (hidden: HiddenByCompact = compactHome): boolean =>
  hidden.phone.size + hidden.desktop.size > 0;

const listsOf = (builder: ThemeBuilder): HomeList[] =>
  hasDesktop(builder) ? ["phone", "desktop"] : ["phone"];

/** The view of the subscription `view` instead of `before`, with what it hides or brings back. */
export function withSubscriptionView(
  builder: ThemeBuilder,
  view: string,
  before: string,
  hidden: HiddenByCompact = compactHome
): ThemeBuilder {
  let next = withHomeBlocks(builder, "phone", (blocks) =>
    changed(blocks, "subscription", { variant: view })
  );
  if (view === before || (view !== "compact" && before !== "compact")) return next;
  if (view === "compact") forgetCompactHome(hidden);
  for (const list of listsOf(next))
    next = withHomeBlocks(next, list, (blocks) => {
      if (view === "compact")
        for (const { type, hidden: off } of blocks)
          if (!off && SAID_BY_COMPACT.includes(type as HomeBlock)) hidden[list].add(type);
      return [...hidden[list]].reduce(
        (all, type) => changed(all, type, { hidden: view === "compact" }),
        blocks
      );
    });
  return next;
}

/** A computer's own list begins with the phone's blocks, hidden by the same choice. */
export function copyCompactHome(hidden: HiddenByCompact = compactHome): void {
  hidden.desktop = new Set(hidden.phone);
}

/** The compact card stands alone: nothing beside it says the same. */
export function compactStandsAlone(builder: ThemeBuilder, view: string): boolean {
  return (
    view === "compact" &&
    listsOf(builder).every((list) =>
      homeBlocksOf(builder, list).every(
        (block) => block.hidden || !SAID_BY_COMPACT.includes(block.type as HomeBlock)
      )
    )
  );
}
