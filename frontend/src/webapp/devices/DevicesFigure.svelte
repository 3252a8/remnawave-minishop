<script lang="ts">
  import { STAGE_PHONES } from "$lib/webapp/devicesViews";
  import GlassFigure from "../parts/GlassFigure.svelte";

  // The glass figure of «Stage» with its light on the card. The phones, tall as they are, go
  // down behind the bottom edge of a card that has the room; in a narrow one they
  // stand whole with their shadow, like every other figure.
  let { name = STAGE_PHONES, language }: { name?: string; language: string } = $props();
  let light = $state("");
</script>

<div
  class="devices-stage-room"
  data-figure={name === STAGE_PHONES ? "phones" : "glass"}
  style:--light={light || null}
  aria-hidden="true"
>
  <span class="devices-stage-light"></span>
  <GlassFigure class="devices-stage-figure" standing shadow {name} {language} bind:accent={light} />
</div>
