<script lang="ts">
  import {
    builtinGlassName,
    CHECKOUT_PICTURE_SIZE,
    pictureUrl,
    pictureView,
    type CheckoutTone,
  } from "$lib/checkout/pictures.js";

  // A picture that fills its parent: one of the set, in the file of the theme's
  // tone, a glass object, or an uploaded one. The set's tiny copy is in the bundle, so its
  // colours are there in the first frame and the file only sharpens them.
  let { picture, tone }: { picture: string; tone: CheckoutTone } = $props();

  const view = $derived(pictureView(picture, tone));
  const glass = $derived(Boolean(builtinGlassName(picture)));
  const url = $derived(pictureUrl(picture, tone));
  let loaded = $state("");
  let broken = $state("");
  const { width, height } = CHECKOUT_PICTURE_SIZE;
</script>

<span
  class="co-art"
  class:is-own={!view && !glass}
  class:is-glass={glass}
  class:is-loaded={loaded === url}
  aria-hidden="true"
>
  {#if view}<img class="co-art-tiny" src={view.tiny} alt="" draggable="false" />{/if}
  {#if url && broken !== url}
    <img
      class="co-art-file"
      src={url}
      alt=""
      decoding="async"
      draggable="false"
      onload={() => (loaded = url)}
      onerror={() => (broken = url)}
    />
  {/if}
  {#if view?.lines.length}
    <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="xMidYMid slice" fill="none">
      {#each view.lines as line, index (index)}
        <path d={line.d} opacity={line.alpha ?? null} vector-effect="non-scaling-stroke" />
      {/each}
    </svg>
  {/if}
</span>
