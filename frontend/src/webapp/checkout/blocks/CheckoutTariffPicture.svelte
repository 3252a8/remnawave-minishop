<script lang="ts">
  import { builtinPictureName, isBuiltinPicture } from "$lib/appearance/art/pictures.js";
  import { createCheckoutTone } from "../../parts/checkoutTone.svelte.js";
  import CheckoutArt from "../../parts/CheckoutArt.svelte";
  import CheckoutEmblem from "./CheckoutEmblem.svelte";

  // A tariff's picture in the box of its parent: the box keeps its size while
  // the picture loads, and the emblem takes it when there is none or it fails.
  let {
    image = "",
    name,
    accent = "",
  }: { image?: string; name: string; accent?: string } = $props();

  // By address, so another picture (a live edit of the template) starts over.
  let loaded = $state("");
  let broken = $state("");
  const ofSet = $derived(isBuiltinPicture(image));
  const flat = $derived(Boolean(builtinPictureName(image)));
  const tone = createCheckoutTone();
</script>

{#if ofSet}
  <span class={["co-picture is-loaded", { "is-of-set": flat }]} {@attach tone.follow}>
    <CheckoutArt picture={image} tone={tone.value} />
  </span>
{:else if image && image !== broken}
  <img
    class={["co-picture", { "is-loaded": loaded === image }]}
    src={image}
    alt=""
    decoding="async"
    draggable="false"
    onload={() => (loaded = image)}
    onerror={() => (broken = image)}
  />
{:else}
  <CheckoutEmblem {name} {accent} />
{/if}
