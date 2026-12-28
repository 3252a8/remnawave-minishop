<script lang="ts">
  import { resolveDeviceShape } from "$lib/webapp/deviceGlyph.js";
  import type { DeviceFreshness } from "$lib/webapp/devicesViews";
  import { DEVICE_DRAWINGS } from "./deviceDrawings";

  // A device drawn as what it is: a phone, a laptop, a TV, a router… Its screen is lit while
  // it was there within a day, dim within a week, dark longer ago, an even grey when nothing
  // is known; the words beside say the same. `ghost`: a dashed outline of a free place.
  let { device, state }: { device: unknown; state: DeviceFreshness | "ghost" } = $props();

  const id = $props.id();
  const shape = $derived(
    typeof device === "string"
      ? (device as keyof typeof DEVICE_DRAWINGS)
      : resolveDeviceShape(device as Record<string, unknown> | null)
  );
  const drawing = $derived(DEVICE_DRAWINGS[shape]);
  const lit = $derived(state === "day" || state === "week");
</script>

<svg
  class="device-drawing"
  viewBox={drawing.box}
  preserveAspectRatio="xMidYMax meet"
  data-device-shape={shape}
  data-fresh={state}
  aria-hidden="true"
>
  {#each drawing.legs ?? [] as d (d)}<path class="device-drawing-line" {d} />{/each}
  {#each drawing.body as [x, y, width, height, rx] (`${x}-${y}`)}
    <rect class="device-drawing-body" {x} {y} {width} {height} {rx} />
  {/each}
  {#if drawing.stand}<path class="device-drawing-body" d={drawing.stand} />{/if}
  {#if drawing.screen}
    {const [x, y, width, height, rx] = $derived(drawing.screen)}
    <rect class="device-drawing-screen" {x} {y} {width} {height} {rx} />
    {#if lit}
      <clipPath id="{id}-screen"><rect {x} {y} {width} {height} {rx} /></clipPath>
      <g clip-path="url(#{id}-screen)">
        {#each drawing.light as [cx, cy, r], index (index)}
          <circle class={index ? "device-drawing-glow" : "device-drawing-light"} {cx} {cy} {r} />
        {/each}
      </g>
    {/if}
  {/if}
  {#each drawing.dark ?? [] as [x, y, width, height, rx] (`${x}-${y}`)}
    <rect class="device-drawing-dark" {x} {y} {width} {height} {rx} />
  {/each}
  {#each drawing.lamps ?? [] as [x, y, width, height, rx] (`${x}-${y}`)}
    <rect class="device-drawing-lamp" {x} {y} {width} {height} {rx} />
  {/each}
</svg>
