/**
 * The hero in the theme editor's «Home» (lib/theme/hero.ts) and the state of the
 * customer the preview shows it in: the attributes `data-sub` and `data-traffic`
 * the preview draws instead of the demo's own (lib/webapp/builderPreview.svelte.ts).
 */
import { setKey } from "$lib/builder/edits";
import type { ThemeBuilder } from "$lib/theme/builder";
import { homeHero, type HomeHeroParams } from "$lib/theme/homeComposition";
import { changedBlock, homeBlocksOf, toggledBlock } from "./themeHomeEditor";
import type { BuilderHero, HeroView } from "$lib/theme/hero";
import { PREVIEW_CUSTOMER_STATES, type PreviewCustomerState } from "$lib/webapp/previewCustomer";

/**
 * The customer the preview shows (the switch over it, one place for every section): the
 * data's own (""), the subscription ending or over, a trial or the traffic spent. The
 * preview rewrites its copy of the data so (`lib/webapp/previewCustomer.ts`).
 */
export const heroPreview = $state<{ state: PreviewCustomerState }>({ state: "" });

export { PREVIEW_CUSTOMER_STATES as PREVIEW_SWITCH_STATES };

/** The hero the draft shows, of its block; null when off. */
export function draftHero(builder: ThemeBuilder): BuilderHero | null {
  const block = homeBlocksOf(builder).find((item) => item.type === "hero");
  if (!block || block.hidden || !block.variant) return null;
  return homeHero({ blocks: [block] }) || null;
}

/** On: the glass figure; off: the block hidden, its settings kept for its return. */
export function withHeroOn(builder: ThemeBuilder, on: boolean): ThemeBuilder {
  const shown = Boolean(draftHero(builder));
  return on === shown ? builder : toggledBlock(builder, "hero");
}

/**
 * A view: the own picture and its frames stay only with the view «own»; `kept` is what
 * that view had before the owner looked at another one.
 */
export function withHeroView(
  builder: ThemeBuilder,
  view: HeroView,
  kept: BuilderHero | null = null
): ThemeBuilder {
  const hero = { ...(view === "own" && kept), ...draftHero(builder) };
  const params: HomeHeroParams = {};
  if (hero.size) params.size = hero.size;
  if (view === "own") {
    if (hero.picture) params.picture = hero.picture;
    if (hero.frames && Object.keys(hero.frames).length) params.frames = hero.frames;
    if (hero.pixelated) params.pixelated = true;
  }
  return changedBlock(builder, "hero", {
    variant: view,
    params: Object.keys(params).length ? params : undefined,
  });
}

/** A parameter of the hero: its height, its own picture or a frame (`frames.<state>`). */
export function withHeroValue(builder: ThemeBuilder, path: string, value: unknown): ThemeBuilder {
  const hero = draftHero(builder);
  if (!hero) return builder;
  const { view: _view, ...current } = hero;
  const params = setKey(current as HomeHeroParams, path, value === "" ? undefined : value);
  return changedBlock(builder, "hero", {
    params: Object.keys(params).length ? params : undefined,
  });
}
