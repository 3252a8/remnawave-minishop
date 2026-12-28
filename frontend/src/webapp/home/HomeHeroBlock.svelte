<script lang="ts">
  import { HERO_VIEW_SHEETS, type ThemeHero } from "$lib/theme/hero";
  import type { HomeView } from "$lib/webapp/homeView.svelte";
  import { heroHeight, loadHomeHero } from "./homeHero";

  // The hero under the sections (`layout.home.hero`): the tariff's glass figure, its
  // picture or the theme's own. Its code and the sheet of its parts come apart from
  // the start bundle; the block keeps its height meanwhile, so nothing below moves.
  let {
    hero,
    home,
    tariffOrder,
    language,
  }: {
    hero: ThemeHero;
    home: HomeView;
    tariffOrder: readonly string[];
    language: string;
  } = $props();
  const view = loadHomeHero();
  // The parts of a view's sheet stand under its attribute (scripts/home-view-sheets.mjs).
  const sheet = $derived(HERO_VIEW_SHEETS[hero.view]);
</script>

<div
  class="home-hero"
  data-part="home.hero"
  data-hero={hero.view}
  data-home-view={sheet}
  style:height="{heroHeight(hero.size)}px"
  style:position="relative"
  aria-hidden="true"
>
  {#await view then View}<View {hero} {home} {tariffOrder} {language} />{/await}
</div>
