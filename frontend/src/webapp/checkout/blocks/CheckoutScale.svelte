<script lang="ts">
  import type { PlateScale } from "../plateScale.js";

  // Bars of exactly one width: they are drawn, not laid out, so no rounding of
  // boxes to pixels makes one wider than another.
  let { scale }: { scale: PlateScale } = $props();

  const WIDTH = 58;
  const HEIGHT = 34;
  const count = $derived(scale.bars.length);
  const gap = $derived(count > 12 ? 2 : count > 7 ? 2.5 : count > 5 ? 3 : 5);
  const width = $derived(Math.min(count > 5 ? 5.5 : 6.5, (WIDTH - gap * (count - 1)) / count));
  const start = $derived((WIDTH - count * width - gap * (count - 1)) / 2);
</script>

<svg
  class="co-scale"
  viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
  width={WIDTH}
  height={HEIGHT}
  style:--co-level={scale.color || null}
  aria-hidden="true"
>
  {#each scale.bars as bar, index (index)}
    <rect
      class={`is-${bar.state}`}
      x={start + index * (width + gap)}
      y={HEIGHT * (1 - bar.height)}
      {width}
      height={HEIGHT * bar.height}
      rx={Math.min(2, width / 2)}
    />
  {/each}
</svg>
