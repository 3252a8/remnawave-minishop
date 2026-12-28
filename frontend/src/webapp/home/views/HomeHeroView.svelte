<script lang="ts">
  import CheckoutScene from "../../parts/CheckoutScene.svelte";
  import CheckoutStage from "../../parts/CheckoutStage.svelte";
  import { createCheckoutTone } from "../../parts/checkoutTone.svelte.js";
  import { createPosterPager } from "../../parts/posterPager.svelte.js";
  import { heroHeight, type HomeHeroProps } from "../homeHero";
  import { heroPictureStyle } from "../heroPicture";
  import { homeMotion, homeTariffLook } from "./homeTariffLook.js";

  // The hero itself: the glass figure on the stage's light, the picture of the
  // tariff, or the theme's own picture with one for each state of the customer.
  let { hero, home, tariffOrder, language }: HomeHeroProps = $props();
  const key = $derived(String(home.subscription?.tariff_key || ""));
  const look = $derived(
    homeTariffLook(key, tariffOrder, { stage: hero.view === "glass", lang: language })
  );
  const motion = homeMotion();
  const tone = createCheckoutTone();
  const pager = createPosterPager({
    count: () => 1,
    index: () => 0,
    select: () => {},
    motion: () => motion,
  });
</script>

<!-- Its rules are in the sheet of the view it draws with (home-views.css, «The hero»). -->
{#if hero.view === "own"}
  <div
    class="home-sub-view home-hero-own"
    style={heroPictureStyle(hero, tone.value)}
    {@attach tone.follow}
  ></div>
{:else}
  <div class="home-sub-view home-hero-frame" style:--co-accent={look.accent || null}>
    {#if hero.view === "glass"}
      <div
        class="home-stage"
        style:height="100%"
        style:--co-stage-end="{heroHeight(hero.size) - 8}px"
        {@attach tone.follow}
      >
        <CheckoutStage
          pictures={[{ key: key || "tariff", picture: look.picture, accent: look.accent }]}
          {pager}
          tone={tone.value}
          {motion}
          lang={language}
        />
      </div>
    {:else}
      <div class="home-poster" style:min-height="100%" {@attach tone.follow}>
        <CheckoutScene
          pictures={[{ key: key || "tariff", picture: look.picture }]}
          {pager}
          tone={tone.value}
        />
      </div>
    {/if}
  </div>
{/if}
