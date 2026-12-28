<script lang="ts" module>
  /** `accent`: the tariff's own colour, which a glass object takes on. */
  export type CheckoutScenePicture = { key: string; picture: string; accent?: string };
</script>

<script lang="ts">
  import {
    CHECKOUT_GRAIN_URL,
    pictureView,
    type CheckoutTone,
  } from "$lib/appearance/art/pictures.js";
  import { posterStyle } from "./posterMotion.js";
  import type { PosterPager } from "./posterPager.svelte.js";
  import CheckoutArt from "./CheckoutArt.svelte";

  // The picture behind a window. With posters there is one for every tariff and
  // they follow the finger together with the names; only the neighbours of the
  // one in front are in the page. The grain is one texture over all of them.
  let {
    pictures,
    pager,
    before = "",
    light = "",
    tone,
  }: {
    pictures: CheckoutScenePicture[];
    pager: PosterPager;
    /**
     * The picture of the tariff that is being left, in shades of grey. Its light
     * file has no glow of its own, so the styles turn it over for a dark window.
     */
    before?: string;
    /** The picture whose light is left when the pictures themselves stand on the cards. */
    light?: string;
    tone: CheckoutTone;
  } = $props();

  const front = $derived(pictures[pictures.length > 1 ? pager.index : 0]);
  /** How far one page goes, in percent of the width. */
  const TRAVEL = 55;
  const edge = $derived(pictureView(front?.picture || light, tone)?.edge || "");
</script>

<span
  class={["co-scene", { "is-dragging": pager.dragging, "is-bare": !pictures.length }]}
  data-motion={pager.motion}
  data-travel={TRAVEL}
  style:--co-grain={`url("${CHECKOUT_GRAIN_URL}")`}
  style:--co-edge-light={edge || null}
  aria-hidden="true"
>
  {#if pictures.length && tone === "dark"}<span class="co-scene-glow"></span>{/if}
  <span class="co-scene-art">
    {#if before}
      <span class="co-scene-before"><CheckoutArt picture={before} tone="light" /></span>
    {/if}
    {#each pictures as item, index (item.key)}
      {const offset = $derived(pictures.length > 1 ? pager.offset(index) : 0)}
      {#if Math.abs(offset) < 2}
        <span
          class={["co-scene-page", { "is-front": pictures.length < 2 || index === pager.index }]}
          style={posterStyle(offset, pager.motion, TRAVEL)}
        >
          <CheckoutArt picture={item.picture} {tone} />
        </span>
      {/if}
    {/each}
  </span>
  <span class="co-scene-veil"></span>
</span>
