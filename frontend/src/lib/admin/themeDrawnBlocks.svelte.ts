/**
 * The blocks the preview draws now and their heights (`webapp/preview/blocksReport.ts`): what may stand beside
 * the block being set up (`themeRowPartner.ts`) — a block with nothing to show may not.
 */
import { BUILDER_PREVIEW_BLOCKS } from "$lib/webapp/builderPreview.svelte";

let blocks = $state.raw<Readonly<Record<string, number>>>({});
let full = $state(false);

export function drawnBlocks(): Readonly<Record<string, number>> {
  return blocks;
}

/** The blocks fill the preview's screen whole: their position on it changes nothing. */
export function screenFull(): boolean {
  return full;
}

/** Listens to the frame of the preview while the editor is open. */
export function watchDrawnBlocks(): () => void {
  const listen = (event: MessageEvent) => {
    if (event.origin !== window.location.origin || event.data?.type !== BUILDER_PREVIEW_BLOCKS)
      return;
    const said = (event.data as { blocks: unknown }).blocks;
    full = (event.data as { full: unknown }).full === true;
    if (said && typeof said === "object") blocks = { ...(said as Record<string, number>) };
  };
  window.addEventListener("message", listen);
  return () => window.removeEventListener("message", listen);
}
