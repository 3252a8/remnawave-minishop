<script lang="ts">
  import { Slider } from "$components/ui/primitives.js";
  import type { Option } from "./options";

  // A scale of a few named stops, from least to most. The setting's own row
  // shows its name: `label` is only read out.
  let {
    label,
    value,
    items,
    disabled = false,
    onchange,
  }: {
    label: string;
    value: string;
    items: Option[];
    disabled?: boolean;
    onchange: (value: string) => void;
  } = $props();

  const index = $derived(
    Math.max(
      0,
      items.findIndex((item) => item.value === value)
    )
  );
  const last = $derived(Math.max(1, items.length - 1));
  const position = (stop: number) => `${(stop / last) * 100}%`;
  let root = $state<HTMLElement | null>(null);
  let labels = $state<HTMLElement | null>(null);
  // The names that do not fit beside their neighbours: the chosen one, the last and
  // the first stay, the other named ones give way from left to right.
  let crowded = $state<number[]>([]);
  const GAP = 6;
  // Each name stands centred under its stop. One that would reach past an end of the
  // track further than the track's own room for a finger moves in, by as much as it
  // has to: «0» stays under its stop, a long «Round» or «12 px · as in the core» at
  // an end comes as close to it as the card allows.
  const OVERHANG = 12;
  let shifts = $state<number[]>([]);
  function arrange() {
    const buttons = [...(labels?.querySelectorAll<HTMLElement>("button") ?? [])];
    if (!buttons.length || !labels) return;
    const width = labels.clientWidth;
    const moved = buttons.map((button, stop) => {
      const half = button.offsetWidth / 2;
      const centre = (stop / last) * width;
      return Math.max(0, half - centre - OVERHANG) - Math.max(0, centre + half - width - OVERHANG);
    });
    if (moved.join() !== shifts.join()) shifts = moved;
    const boxes = buttons.map((button, stop) => {
      const left = (stop / last) * width - button.offsetWidth / 2 + moved[stop];
      return { left, right: left + button.offsetWidth };
    });
    const first = 0;
    const lastStop = buttons.length - 1;
    const order = [
      index,
      lastStop,
      first,
      ...buttons.map((_, stop) => stop).filter((stop) => ![index, lastStop, first].includes(stop)),
    ];
    const kept: number[] = [];
    const hidden: number[] = [];
    for (const stop of order) {
      if (kept.includes(stop) || hidden.includes(stop)) continue;
      // A stop without a name shows nothing and takes no room from the named ones.
      if (!buttons[stop].textContent?.trim()) continue;
      const box = boxes[stop];
      const clash = kept.some(
        (other) => box.left < boxes[other].right + GAP && boxes[other].left < box.right + GAP
      );
      (clash ? hidden : kept).push(stop);
    }
    hidden.sort((a, b) => a - b);
    if (hidden.join() !== crowded.join()) crowded = hidden;
  }
  $effect(() => {
    if (!labels) return;
    void index;
    void items.length;
    arrange();
    const observer = new ResizeObserver(() => arrange());
    observer.observe(labels);
    return () => observer.disconnect();
  });
  // The value a touch started from, while the finger is down.
  let before: string | null = null;

  // The slider reports every move of the pointer, also within one stop.
  function choose(next: number) {
    const item = items[next];
    if (item && item.value !== value) onchange(item.value);
  }

  function pickLabel(stop: number) {
    choose(stop);
    root?.querySelector<HTMLElement>('[role="slider"]')?.focus();
  }

  // A finger that lands here to scroll the page has already moved the slider:
  // the browser cancels the touch and the value goes back. The primitive does not
  // listen to that event and would go on dragging, so it gets the end of the touch.
  function cancelled() {
    if (before === null) return;
    const start = before;
    before = null;
    document.dispatchEvent(new PointerEvent("pointerup"));
    choose(items.findIndex((item) => item.value === start));
  }
</script>

<svelte:window onpointerup={() => (before = null)} onpointercancel={cancelled} />

<div class={["cb-steps", { "is-disabled": disabled }]}>
  <Slider.Root
    class="cb-steps-track"
    type="single"
    thumbPositioning="exact"
    bind:ref={root}
    bind:value={() => index, choose}
    min={0}
    max={last}
    step={1}
    {disabled}
    onpointerdown={() => (before = disabled ? null : value)}
  >
    <span class="cb-steps-rail"></span>
    <span class="cb-steps-fill" style:width={position(index)}></span>
    {#each items as item, stop (item.value)}
      <span class={["cb-steps-dot", { "is-on": stop <= index }]} style:left={position(stop)}></span>
    {/each}
    <Slider.Thumb
      class="cb-steps-thumb"
      index={0}
      aria-label={label}
      aria-valuetext={items[index]?.label}
    />
  </Slider.Root>
  <!-- For the pointer only: the slider itself names the chosen stop. -->
  <div class="cb-steps-labels" aria-hidden="true" bind:this={labels}>
    {#each items as item, stop (item.value)}
      <button
        type="button"
        tabindex="-1"
        class={{ "is-on": stop === index, "is-crowded": crowded.includes(stop) }}
        style:left={position(stop)}
        style:--shift={`${shifts[stop] ?? 0}px`}
        {disabled}
        onmousedown={(event) => event.preventDefault()}
        onclick={() => pickLabel(stop)}>{item.label}</button
      >
    {/each}
  </div>
</div>

<style>
  .cb-steps {
    --cb-thumb-color: #fff;
    position: relative;
    min-width: 0;
    container-type: inline-size;
  }
  .cb-steps.is-disabled {
    opacity: 0.6;
  }
  .cb-steps :global(.cb-steps-track) {
    position: relative;
    display: block;
    height: 24px;
    cursor: pointer;
    user-select: none;
  }
  /* A finger needs 44 px: the area reaches past the track on every side, and the
     names lie over its lower edge. */
  .cb-steps :global(.cb-steps-track)::before {
    content: "";
    position: absolute;
    inset: -10px -12px;
  }
  .is-disabled :global(.cb-steps-track) {
    cursor: default;
  }
  .cb-steps-rail,
  .cb-steps-fill {
    position: absolute;
    top: 10px;
    left: 0;
    width: 100%;
    height: 4px;
    border-radius: 2px;
    background: var(--admin-border-strong);
    pointer-events: none;
  }
  .cb-steps-fill {
    background: var(--accent);
    transition: width 140ms ease;
  }
  .cb-steps-dot {
    position: absolute;
    top: 9px;
    width: 6px;
    height: 6px;
    margin-left: -3px;
    border-radius: 50%;
    background: color-mix(in srgb, var(--admin-text) 40%, var(--admin-surface));
    pointer-events: none;
  }
  .cb-steps-dot.is-on {
    background: var(--accent);
  }
  .cb-steps :global(.cb-steps-thumb) {
    top: 2px;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: var(--cb-thumb-color);
    box-shadow:
      0 0 0 1px rgb(0 0 0 / 12%),
      0 2px 8px rgb(0 0 0 / 35%);
    outline: none;
    transition: left 140ms ease;
  }
  .cb-steps :global(.cb-steps-thumb:focus-visible) {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 3px;
  }
  .cb-steps-labels {
    position: relative;
    height: 23px;
    margin-top: -3px;
    pointer-events: none;
  }
  .cb-steps-labels button {
    position: absolute;
    top: 0;
    height: 24px;
    padding: 0;
    border: 0;
    background: none;
    color: var(--admin-muted);
    font: inherit;
    font-size: 12px;
    line-height: 20px;
    white-space: nowrap;
    cursor: pointer;
    pointer-events: auto;
    transform: translateX(calc(-50% + var(--shift, 0px)));
  }
  .cb-steps-labels button.is-on {
    color: var(--admin-text);
    font-weight: 600;
  }
  /* Still measured, no longer seen or clicked: the stop itself stays on the track. */
  .cb-steps-labels button.is-crowded {
    visibility: hidden;
  }
  .cb-steps-labels button:disabled {
    cursor: default;
  }
  @container (max-width: 279px) {
    .cb-steps-labels button {
      font-size: 11px;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .cb-steps-fill,
    .cb-steps :global(.cb-steps-thumb) {
      transition: none;
    }
  }
</style>
