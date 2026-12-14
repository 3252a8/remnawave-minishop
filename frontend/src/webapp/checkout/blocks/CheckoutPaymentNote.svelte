<script lang="ts">
  import type { Snippet } from "svelte";
  import { Gift } from "$components/ui/icons.js";

  // A note before the payment blocks (a gift: what the buyer gets after
  // paying), with the window's own controls for it below the text.
  let { text, children }: { text: string; children?: Snippet } = $props();
</script>

<div class="co-gift-note">
  <p><Gift size={18} /><span>{text}</span></p>
  {@render children?.()}
</div>

<style>
  /* The gift's email delivery sits inside the note, without a second frame. */
  .co-gift-note :global(.gift-email) {
    padding: 0;
    border: 0;
  }
</style>
