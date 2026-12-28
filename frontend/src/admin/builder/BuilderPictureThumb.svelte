<script lang="ts">
  import { ImageOff } from "$components/ui/icons.js";
  import { glassView } from "$lib/appearance/art/glass";
  import { builtinGlassName, pictureView } from "$lib/appearance/art/pictures";
  import { createCheckoutTone } from "../../webapp/parts/checkoutTone.svelte";

  // A small picture: one of the set on its own paper, in the tone of the panel, a
  // glass one in the dark it is drawn for, or an uploaded one as a whole. The tiny copy of the set is enough for this size
  // until the file comes.
  let { picture }: { picture: string } = $props();

  const tone = createCheckoutTone();
  const view = $derived(pictureView(picture, tone.value));
  const glass = $derived(builtinGlassName(picture));
  let loaded = $state("");
  let absent = $state("");
</script>

<span
  class="cb-picture"
  data-tone={glass ? "dark" : view ? tone.value : undefined}
  {@attach tone.follow}
>
  {#if view}
    {#if loaded !== view.url}<img src={view.tiny} alt="" />{/if}
    <img
      src={view.url}
      alt=""
      loading="lazy"
      class={{ "is-waiting": loaded !== view.url }}
      onload={() => (loaded = view.url)}
    />
  {:else if glass}
    <img
      class="is-own is-glass"
      src={glassView(glass, { tone: "dark" }).small}
      alt=""
      loading="lazy"
    />
  {:else if picture && absent === picture}
    <span class="cb-picture-absent"><ImageOff size={18} aria-hidden="true" /></span>
  {:else if picture}
    <img class="is-own" src={picture} alt="" onerror={() => (absent = picture)} />
  {/if}
</span>

<style>
  .cb-picture {
    --cb-paper-light: #ece8de;
    --cb-paper-dark: #040606;
    position: relative;
    display: block;
    width: 100%;
    height: 100%;
    overflow: hidden;
  }
  .cb-picture[data-tone="light"] {
    background: var(--cb-paper-light);
  }
  .cb-picture[data-tone="dark"] {
    background: var(--cb-paper-dark);
  }
  .cb-picture img {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: 50% 30%;
  }
  .cb-picture-absent {
    display: grid;
    place-items: center;
    height: 100%;
    color: var(--admin-muted);
  }
  .cb-picture img.is-own {
    object-fit: contain;
  }
  .cb-picture img.is-glass {
    padding: 12%;
    box-sizing: border-box;
  }
  .cb-picture img.is-waiting {
    opacity: 0;
  }
</style>
