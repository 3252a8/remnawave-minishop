<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import { screenPoints } from "$lib/appearance/art/screenPoints";
  import { themeArtFigure } from "$lib/appearance/art/themeArtLazy";
  import { createCheckoutTone } from "./checkoutTone.svelte.js";

  // A figure on a card of a theme's view: the stage of «Subscription» and of «Devices», the
  // friends and the gift of «Bonuses». Its box is the object itself, whatever clear margins
  // the file has; how it rises over the card's edge and its shadow are styles/glass-figure.css.
  // A glass figure of the media library is its still in the light of the theme, the large one
  // where the place takes more points than the usual has; `children` draw anything else.
  let {
    name = "",
    language = "",
    side = 0,
    layers = [""],
    standing = false,
    shadow = false,
    accent = $bindable(""),
    class: className = "",
    children,
  }: {
    name?: string;
    language?: string;
    /** The share of its file that is the object, for what `children` draw. */
    side?: number;
    /** The same picture several times, each with a class of its own: a figure in parts. */
    layers?: readonly string[];
    /** It stands on the card, over its top edge; else it is a picture among the words. */
    standing?: boolean;
    shadow?: boolean;
    /** The colour of its light, for the surface it stands on. */
    accent?: string;
    class?: string;
    children?: Snippet;
  } = $props();

  const tone = createCheckoutTone();
  let points = $state(0);
  /** The large file did not come: the usual one does. */
  let usual = $state(false);
  let shown = $state("");
  const figure = $derived(
    name ? themeArtFigure(name, tone.value, language, usual ? 0 : points) : null
  );
  $effect.pre(() => {
    if (name) accent = figure?.accent ?? "";
  });

  function measure(node: HTMLElement) {
    if (!name) return;
    const look = () => {
      const share = untrack(() => figure)?.side || 1;
      points = Math.max(points, screenPoints(node.offsetWidth / share));
    };
    untrack(look);
    const sizes = new ResizeObserver(look);
    sizes.observe(node);
    return () => sizes.disconnect();
  }
</script>

<span
  class={["glass-figure", { "is-standing": standing, "has-shadow": shadow }, className]}
  style:--glass-light={figure?.accent}
  style:--glass-side={figure?.side ?? (side || null)}
  aria-hidden="true"
  {@attach tone.follow}
  {@attach measure}
>
  {#if children}
    <span class="glass-figure-own">{@render children()}</span>
  {:else if figure}
    {#each layers as layer (layer)}
      <img
        class={[layer, { "is-loaded": shown === figure.url }]}
        src={figure.url}
        alt=""
        decoding="async"
        draggable="false"
        onload={() => (shown = figure.url)}
        onerror={() => (usual = true)}
      />
    {/each}
  {/if}
</span>
