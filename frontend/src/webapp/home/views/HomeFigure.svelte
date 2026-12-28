<script lang="ts">
  import { glassTint, glassView } from "$lib/appearance/art/glass.js";
  import { builtinGlassName, type CheckoutTone } from "$lib/appearance/art/pictures.js";
  import CheckoutGlass from "../../parts/CheckoutGlass.svelte";
  import CheckoutOwnObject from "../../parts/CheckoutOwnObject.svelte";
  import GlassFigure from "../../parts/GlassFigure.svelte";

  // The tariff's object standing on the card: a glass figure of the set, or the owner's
  // picture; its shadow and its light lie on the card (home-views.css, «The stage»).
  let {
    picture,
    accent,
    tone,
    motion,
    language,
  }: {
    picture: string;
    accent: string;
    tone: CheckoutTone;
    motion: "smooth" | "none";
    language: string;
  } = $props();
  const name = $derived(builtinGlassName(picture));
  const view = $derived(name && glassView(name, { tone, lang: language }));
  /** The share of its file that is the object; an uploaded picture's is the stage's own. */
  const side = $derived(view ? view.square[2] : 0.76);
</script>

<GlassFigure class="home-figure-object" standing shadow {side}>
  {#if name && view}
    <CheckoutGlass {view} {motion} tint={accent && glassTint(name, accent)} />
  {:else}
    <CheckoutOwnObject {picture} {tone} />
  {/if}
</GlassFigure>
