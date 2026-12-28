<script lang="ts">
  import type { ActiveFall } from "$lib/theme/effects";

  // The effects of the theme due now (lib/theme/effects.ts), each a layer of the shell
  // that moves by a transform only and takes no clicks (styles/effects/fall.css).
  let { falls }: { falls: ActiveFall[] } = $props();
</script>

{#each falls as fall, index (index)}
  <div
    class="effect-fall-layer"
    aria-hidden="true"
    data-fall={fall.shape}
    data-fall-amount={fall.amount}
    data-fall-layer={fall.layer}
    data-fall-index={index}
  ></div>
{/each}
