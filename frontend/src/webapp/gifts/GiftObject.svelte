<script lang="ts">
  import GlassFigure from "../parts/GlassFigure.svelte";

  // The gift as a thing: a glass box, closed until the recipient opens it. An opened one is
  // the same picture in two parts, the lid lifted off (theme-bonuses.css, «The box»).
  // `large`: the one the card is about, standing over its edge.
  let {
    open = false,
    off = false,
    large = false,
  }: { open?: boolean; off?: boolean; large?: boolean } = $props();
</script>

<GlassFigure
  name="builtin:gift"
  standing={large}
  class="gift-object{large ? ' gift-box-figure' : ''}{open ? ' is-open' : ''}{off ? ' is-off' : ''}"
  layers={open ? ["gift-object-box", "gift-object-lid"] : [""]}
/>
