import { untrack } from "svelte";

/** A block that has just got its wide view keeps it while a scrollbar comes and goes. */
const SLACK = 24;

/**
 * Whether a block of a theme's arrangement is wide enough for its view of a computer.
 * It goes by the width the block really has: its share of the row is not the whole
 * answer, as a neighbour with nothing to show leaves its place to the others.
 */
export function createBlockRoom(least: number) {
  /** `null` until the block has been on the screen. */
  let enough = $state<boolean | null>(null);

  function read(node: HTMLElement) {
    const width = node.offsetWidth;
    if (width) enough = width >= least - (enough ? SLACK : 0);
  }

  return {
    get enough() {
      return enough;
    },
    /** An attachment of the block's card. */
    measure(node: HTMLElement) {
      // At once: the first frame already has the right view.
      untrack(() => read(node));
      const sizes = new ResizeObserver(() => read(node));
      sizes.observe(node);
      return () => sizes.disconnect();
    },
    /** The block is not on the screen and its place may have changed: measure it anew. */
    forget() {
      enough = null;
    },
  };
}
