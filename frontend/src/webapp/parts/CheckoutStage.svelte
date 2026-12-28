<script lang="ts">
  import { untrack } from "svelte";
  import { fade } from "svelte/transition";
  import AnimatedNumber from "$components/patterns/webapp/AnimatedNumber.svelte";
  import { glassAbout, glassTint, glassView } from "$lib/appearance/art/glass.js";
  import {
    builtinGlassName,
    CHECKOUT_GRAIN_URL,
    type CheckoutTone,
  } from "$lib/appearance/art/pictures.js";
  import { stageLines } from "./glass/stageLines.js";
  import { BESIDE, besideStyle, posterStyle } from "./posterMotion.js";
  import type { PosterPager } from "./posterPager.svelte.js";
  import CheckoutGlass from "./CheckoutGlass.svelte";
  import CheckoutOwnObject from "./CheckoutOwnObject.svelte";
  import type { CheckoutScenePicture } from "./CheckoutScene.svelte";

  // A lit stage behind a window with one object on it: a figure of the set, or an
  // uploaded picture with a clear background. With posters every tariff has its own
  // and they follow the finger, as the pictures of `CheckoutScene` do. Its neighbours
  // may look out from both edges meanwhile. Without pictures the light alone is left.
  let {
    pictures,
    pager,
    before = "",
    beside = false,
    floats = false,
    tone,
    motion = "smooth",
    level = 1,
    about = "",
    gain = null,
    lang = "",
    currency = "",
  }: {
    pictures: CheckoutScenePicture[];
    pager: PosterPager;
    /** The object of the tariff that is being left: pale, behind the new one. */
    before?: string;
    /** The tariffs on both sides are seen at the edges, smaller and out of focus. */
    beside?: boolean;
    /** A picture that is no glass object sways and rises a little. */
    floats?: boolean;
    tone: CheckoutTone;
    motion?: string;
    /** How much of a ring is filled, 0 to 1. */
    level?: number;
    about?: "devices" | "traffic" | "";
    /** What a ring is filled with, written inside it: "+30 days". */
    gain?: { days: number; unit: string } | null;
    lang?: string;
    currency?: string;
  } = $props();

  const frontAt = $derived(pictures.length > 1 ? pager.index : 0);
  const nameOf = (picture: string) => {
    const name = builtinGlassName(picture);
    return name && glassAbout(name, about);
  };
  /** One object of the whole screen does not move with the finger, so it plays on. */
  const held = $derived(pager.dragging && pictures.length > 1);
  const front = $derived(nameOf(pictures[frontAt]?.picture || ""));
  const drawing = $derived(stageLines(front));
  /** How far one page goes, in percent of the width. */
  const TRAVEL = 78;
  const sides = $derived(beside && pictures.length > 1);
  /** Without a slide a figure does not travel: the new order of them comes in as a whole. */
  const still = $derived(sides && pager.motion !== "slide");
  /** The old order goes while the new one comes, or the stage would be empty between them. */
  const turn = (page: Element) =>
    fade(page, { duration: still && pager.motion === "fade" ? 200 : 0 });
  /** The share of its place that a picture takes; a glass object knows its own. */
  const OWN_SIDE = 0.76;
  function side(picture: string): number {
    const name = nameOf(picture);
    return name ? glassView(name, { tone }).square[2] : OWN_SIDE;
  }

  // The days are counted up together with the ring that fills.
  const counts = $derived(motion !== "none");
  let counted = $state(0);
  $effect(() => {
    const days = gain?.days ?? 0;
    // Zero is drawn first, or there would be nothing to count from.
    const timer = setTimeout(() => (counted = days), untrack(() => counted) ? 0 : 120);
    return () => clearTimeout(timer);
  });
</script>

{#snippet object(picture: string, active: boolean, next = false, accent = "", soft = false)}
  {const name = $derived(nameOf(picture))}
  {#if name}
    <CheckoutGlass
      view={glassView(name, { tone, lang, currency })}
      {active}
      {held}
      {next}
      {motion}
      {level}
      tint={accent && glassTint(name, accent)}
      {soft}
    />
  {:else}
    <CheckoutOwnObject
      {picture}
      {tone}
      floats={floats && motion !== "none"}
      moving={active && !held}
      {soft}
    />
  {/if}
{/snippet}

<span
  class={[
    "co-scene co-stage",
    {
      "is-dragging": pager.dragging,
      "has-before": Boolean(before),
      "has-sides": sides,
      "is-bare": !pictures.length,
      "is-calm": motion === "subtle",
      "is-afloat": floats && !front,
    },
  ]}
  data-motion={pager.motion}
  data-travel={sides ? BESIDE.travel : TRAVEL}
  data-object={front}
  style:--co-grain={`url("${CHECKOUT_GRAIN_URL}")`}
  aria-hidden="true"
>
  <span class="co-stage-set">
    <span class="co-stage-light"></span>
    {#if pictures.length}
      <span class="co-stage-lines">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none">
          {#each drawing.lines as [x1, y1, x2, y2], index (index)}
            <line {x1} {y1} {x2} {y2} vector-effect="non-scaling-stroke" />
          {/each}
        </svg>
        {#if drawing.dot}
          {const [x, y, color] = $derived(drawing.dot)}
          <i style:left={`${x}%`} style:top={`${y}%`} style:background={color}></i>
        {/if}
      </span>
    {/if}
    {#if before}
      <span class="co-object is-before" style:--co-figure={side(before)}
        >{@render object(before, false)}</span
      >
    {/if}
    {#each pictures as item, index (still ? `${item.key}:${index - frontAt}` : item.key)}
      {const offset = $derived(pictures.length > 1 ? pager.offset(index) : 0)}
      {#if Math.abs(offset) < (sides ? 3 : 2)}
        <span
          class={["co-scene-page", { "is-front": index === frontAt }]}
          transition:turn|global
          style={sides ? besideStyle(offset) : posterStyle(offset, pager.motion, TRAVEL)}
        >
          <span class="co-object" style:--co-figure={side(item.picture)}>
            {@render object(
              item.picture,
              index === frontAt,
              Math.abs(index - frontAt) === 1,
              item.accent,
              sides
            )}
          </span>
        </span>
      {/if}
    {/each}
    {#if gain && front === "ring"}
      <span class="co-object-gain"
        ><b
          >+{#if counts}<AnimatedNumber
              value={counted}
              ariaLabel={String(gain.days)}
            />{:else}{gain.days}{/if}</b
        ><small>{gain.unit}</small></span
      >
    {/if}
  </span>
  <span class="co-scene-veil"></span>
</span>
