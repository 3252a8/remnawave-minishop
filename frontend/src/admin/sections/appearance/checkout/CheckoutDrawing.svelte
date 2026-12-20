<script lang="ts">
  import { DRAWING_HEIGHT, DRAWING_WIDTH, type Glyph, type Shape } from "./checkoutDrawings";

  // One schematic drawing; it only decorates a choice that has a name.
  let { shapes, active = false }: { shapes: readonly Shape[]; active?: boolean } = $props();

  // Each glyph is drawn around its own point: the left end of an arrow, the centre of the others.
  const GLYPHS: Record<Glyph, string> = {
    arrow: "M0 0h9m-3.5-3.5 3.5 3.5-3.5 3.5",
    right: "m-2-4 4 4-4 4",
    tick: "m-4 0 3 3 5-6",
    updown: "m-3.5-2.5 3.5-3.5 3.5 3.5m-7 5 3.5 3.5 3.5-3.5",
    gap: "M0-6.5v13m-3-10.5 3-3 3 3m-6 8 3 3 3-3",
  };
</script>

<svg
  class={["cb-sketch", { "is-active": active }]}
  viewBox={`0 0 ${DRAWING_WIDTH} ${DRAWING_HEIGHT}`}
  aria-hidden="true"
  focusable="false"
>
  {#each shapes as shape, index (index)}
    {const [tone, x, y, width, height, radius] = $derived(shape)}
    {#if width === undefined || height === undefined}
      <path class={tone} d={GLYPHS[tone as Glyph]} transform={`translate(${x} ${y})`} />
    {:else}
      <rect class={tone} {x} {y} {width} {height} rx={radius ?? Math.min(5, height / 2)} />
    {/if}
  {/each}
</svg>

<style>
  .cb-sketch {
    --line: color-mix(in srgb, var(--admin-text) 30%, transparent);
    display: block;
    flex: 0 1 120px;
    width: 100%;
    max-width: 120px;
    min-width: 0;
    height: auto;
    overflow: hidden;
  }
  .box,
  .on {
    fill: color-mix(in srgb, var(--admin-text) 9%, var(--admin-surface));
    stroke: color-mix(in srgb, var(--admin-text) 16%, transparent);
  }
  .on {
    fill: color-mix(in srgb, var(--admin-text) 17%, var(--admin-surface));
    stroke: color-mix(in srgb, var(--admin-text) 34%, transparent);
  }
  .ghost {
    fill: color-mix(in srgb, var(--admin-text) 7%, transparent);
  }
  .hole {
    fill: color-mix(in srgb, var(--admin-text) 5%, var(--admin-bg));
    stroke: color-mix(in srgb, var(--admin-text) 16%, transparent);
  }
  .line {
    fill: var(--line);
  }
  .text,
  .key {
    fill: color-mix(in srgb, var(--admin-text) 62%, var(--admin-surface));
  }
  .arrow,
  .right,
  .tick,
  .updown,
  .gap {
    fill: none;
    stroke: color-mix(in srgb, var(--admin-text) 55%, transparent);
    stroke-width: 1.5;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .is-active .on {
    fill: color-mix(in srgb, var(--accent) 22%, var(--admin-surface));
    stroke: var(--accent);
  }
  .is-active .key {
    fill: var(--accent);
  }
  .is-active .tick,
  .is-active .gap {
    stroke: var(--accent);
  }
</style>
