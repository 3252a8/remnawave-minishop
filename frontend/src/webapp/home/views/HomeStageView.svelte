<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import { glassAccent } from "$lib/appearance/art/glass.js";
  import { builtinGlassName } from "$lib/appearance/art/pictures.js";
  import { createCheckoutTone } from "../../parts/checkoutTone.svelte.js";
  import type { HomeViewProps } from "../homeViews.js";
  import HomeFigure from "./HomeFigure.svelte";
  import { endFacts, givenFacts } from "./homeFacts.js";
  import { homeSays } from "./homeSays.js";
  import { homeMotion, homeTariffLook } from "./homeTariffLook.js";

  // The tariff's figure stands on the card itself: over its top edge, with its shadow and
  // the light of its glass on the card's surface, and the words on the same surface. The
  // card keeps the room the figure rises into (`.home-sub-card` in home-views.css).
  let props: HomeViewProps = $props();
  const { home, language, action, renew, tariffOrder, joined } = $derived(props);
  const says = $derived(homeSays(props));
  const { t } = $derived(home);
  const look = $derived(
    homeTariffLook(String(home.subscription?.tariff_key || ""), tariffOrder, {
      stage: true,
      lang: language,
    })
  );
  const motion = homeMotion();
  const tone = createCheckoutTone();
  const glass = $derived(builtinGlassName(look.picture));
  const light = $derived(look.accent || (glass && glassAccent(glass, tone.value)) || "");
  const active = $derived(Boolean(home.subscription.active));
  /** A subscription over or not begun says it large, its number has nothing to say. */
  const headline = $derived(
    says.care.state === "ended" ? t("wa_home_ended") : !active || !says.term ? says.name : ""
  );
  /** «Expired» is said large: the day is left to say. */
  const end = $derived(says.care.state === "ended" ? says.day : says.end);
</script>

<div
  class={["home-figure-stage", { "is-off": !active, "is-inside": joined }]}
  style:--home-light={light || null}
  {@attach tone.follow}
>
  <span class="home-figure-light" aria-hidden="true"></span>
  <HomeFigure
    picture={look.picture}
    accent={look.accent}
    tone={tone.value}
    motion={active ? motion : "none"}
    {language}
  />
  <div class="home-figure-words">
    {#if headline}
      <strong class="home-figure-headline">{headline}</strong>
    {:else if says.term}
      <div class={["home-figure-term", { "is-warn": says.care.soon }]}>
        <b>{says.term.value}</b>
        {#if says.term.word}<span>{says.term.word}</span>{/if}
      </div>
    {/if}
    <div class="home-figure-tariff">
      {#if headline !== says.name}<strong class="home-name">{says.name}</strong>{/if}
      <FactList class="home-end" items={endFacts(says, end)} />
      {#if says.care.state === "none"}<span class="home-note">{says.end}</span>{/if}
    </div>
    <FactList class="home-given" items={givenFacts(says, props)} />
    {@render action()}
  </div>
  {@render renew()}
</div>
