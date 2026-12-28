/**
 * The hero of the home screen (`layout.home.hero`, lib/theme/hero.ts): its height by
 * size and its code, a chunk of its own loaded only by a shop whose theme has one.
 */
import type { Component } from "svelte";
import type { HeroSize, ThemeHero } from "$lib/theme/hero";
import type { HomeView } from "$lib/webapp/homeView.svelte";

export type HomeHeroProps = {
  hero: ThemeHero;
  home: HomeView;
  tariffOrder: readonly string[];
  language: string;
};

/** The height of the hero in px: small, middle (also without a size) and large. */
export const HERO_HEIGHTS: Record<HeroSize, number> = { s: 120, m: 180, l: 240 };

export function heroHeight(size: HeroSize | ""): number {
  return HERO_HEIGHTS[size || "m"];
}

let loading: Promise<Component<HomeHeroProps>> | null = null;

/** The hero's component; a failed load is asked for again next time. */
export function loadHomeHero(): Promise<Component<HomeHeroProps>> {
  if (!loading) {
    loading = import("./views/HomeHeroView.svelte").then((module) => module.default);
    loading.catch(() => (loading = null));
  }
  return loading;
}
