<script lang="ts">
  import { builtinPictureName, pictureUrl, type CheckoutTone } from "$lib/checkout/pictures.js";
  import { standingPlace, visibleBox, type VisibleBox } from "../visibleBox.js";
  import CheckoutArt from "./CheckoutArt.svelte";
  import CheckoutSoft from "./CheckoutSoft.svelte";

  // A picture on a stage that is no glass object: an uploaded one stands there by its
  // visible part, and one of the flat set is a round window into it. With `floats` it
  // sways and rises a little, by styles alone.
  let {
    picture,
    tone,
    floats = false,
    moving = false,
    soft = false,
  }: {
    picture: string;
    tone: CheckoutTone;
    floats?: boolean;
    /** In front of the customer and nobody holds it: only such a picture moves. */
    moving?: boolean;
    /** It may stand at the edge of the stage, out of focus. */
    soft?: boolean;
  } = $props();

  const ofSet = $derived(Boolean(builtinPictureName(picture)));
  const url = $derived(pictureUrl(picture, tone));
  let seen = $state.raw<{ url: string; box: VisibleBox; image: HTMLImageElement } | null>(null);
  const shown = $derived(seen?.url === url ? seen : null);
  const place = $derived(shown && standingPlace(shown.box));
</script>

<span
  class="co-stage-picture"
  class:is-of-set={ofSet}
  class:is-floating={floats}
  class:is-moving={floats && moving}
>
  <span class="co-float">
    {#if ofSet}
      <CheckoutArt {picture} {tone} />
    {:else}
      {#key url}
        <span
          class="co-own"
          class:is-loaded={Boolean(shown)}
          class:is-solid={Boolean(shown?.box.solid)}
          style:left={place && `${place.left}%`}
          style:top={place && `${place.top}%`}
          style:width={place && `${place.width}%`}
          style:height={place && `${place.height}%`}
        >
          <img
            class="co-sharp"
            src={url}
            alt=""
            decoding="async"
            draggable="false"
            onload={({ currentTarget }) => {
              const image = currentTarget as HTMLImageElement;
              seen = { url, box: visibleBox(image), image };
            }}
          />
          {#if soft && shown}<CheckoutSoft image={shown.image} />{/if}
        </span>
      {/key}
    {/if}
  </span>
</span>
