<script lang="ts">
  import type { TariffCardFact } from "$lib/checkout/layout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import type { CheckoutTariffOption } from "../checkoutTariffs.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import CheckoutTariffCard from "./CheckoutTariffCard.svelte";

  let {
    tariffs,
    selectedKey,
    show,
    overflow = false,
    figures = false,
    ribbon = false,
    animateValues = false,
    motion = "smooth",
    label,
    lang = "ru",
    t,
    onSelect,
  }: {
    tariffs: CheckoutTariffOption[];
    selectedKey: string;
    show: readonly TariffCardFact[];
    overflow?: boolean;
    figures?: boolean;
    ribbon?: boolean;
    animateValues?: boolean;
    motion?: string;
    label: string;
    lang?: string;
    t: Translate;
    onSelect: (key: string) => void;
  } = $props();

  let width = $state(360);
  // The width is known only after the cards are in the page. They take their
  // places for it at once; from the next frames on a change of place is animated.
  let placed = $state(false);
  $effect(() => {
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => (placed = true));
    });
    return () => cancelAnimationFrame(frame);
  });
  let dragX = $state(0);
  let dragging = $state(false);
  let startX = 0;
  let startY = 0;
  let pointerId: number | null = null;
  let moved = false;
  let axis: "x" | "y" | null = null;
  /** Where the card in front was when the finger took it: it may have been on its way still. */
  let taken = 0;
  let pulled = 0;

  const activeIndex = $derived(
    Math.max(
      0,
      tariffs.findIndex((tariff) => tariff.key === selectedKey)
    )
  );
  // A wide window shows every card at once when they fit next to each other;
  // a phone keeps one card in front with its neighbours behind it.
  const FLAT_WIDTH = 560;
  const CARD = { min: 172, gap: 10 };
  /** The widest card, and its share of a phone, by the air the window has. */
  const SIZES = {
    compact: { max: 232, share: 0.6 },
    regular: { max: 264, share: 0.68 },
    relaxed: { max: 300, share: 0.76 },
  };
  const frame = checkoutFrame();
  const size = $derived(SIZES[frame.density || "regular"]);
  const flat = $derived(
    tariffs.length > 1 && width >= FLAT_WIDTH && width / tariffs.length >= CARD.min + CARD.gap
  );
  const cardWidth = $derived(
    Math.min(size.max, flat ? width / tariffs.length - CARD.gap : width * size.share)
  );
  // Distance between card centres.
  const step = $derived(flat ? cardWidth + CARD.gap : Math.min(width * 0.477, cardWidth * 0.93));
  const position = $derived(activeIndex - dragX / step);

  function cardStyle(index: number): string {
    if (flat) {
      const x = (index - (tariffs.length - 1) / 2) * step;
      const front = index === activeIndex;
      return [
        `transform: translateX(${x.toFixed(2)}px) scale(${front ? 1 : 0.9})`,
        `opacity: ${front ? 1 : 0.82}`,
        `z-index: ${front ? 1 : 0}`,
      ].join("; ");
    }
    const d = index - position;
    const a = Math.abs(d);
    const near = Math.min(a, 1);
    const far = Math.max(0, Math.min(a - 1, 1));
    const sign = Math.sign(d);
    const x = d * step;
    const scale = 1 - 0.2 * near - 0.1 * far;
    const rotate = 7 * sign * near;
    const opacity = a >= 2 ? 0 : 1 - 0.5 * near - 0.5 * far;
    return [
      `transform: translateX(${x.toFixed(2)}px) scale(${scale.toFixed(4)}) rotate(${rotate.toFixed(3)}deg)`,
      `opacity: ${opacity.toFixed(3)}`,
      `z-index: ${10 - Math.round(a)}`,
      a > 1.6 ? "pointer-events: none" : "",
    ]
      .filter(Boolean)
      .join("; ");
  }

  function select(index: number) {
    const next = tariffs[Math.max(0, Math.min(tariffs.length - 1, index))];
    if (next && next.key !== selectedKey) onSelect(next.key);
  }

  function onPointerDown(event: PointerEvent) {
    if (event.button !== 0 || tariffs.length < 2 || flat) return;
    pointerId = event.pointerId;
    startX = event.clientX;
    startY = event.clientY;
    moved = false;
    axis = null;
  }

  function onPointerMove(event: PointerEvent) {
    if (pointerId !== event.pointerId) return;
    const dx = event.clientX - startX;
    const dy = event.clientY - startY;
    if (!axis) {
      if (Math.abs(dx) < 6 && Math.abs(dy) < 6) return;
      axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y";
      if (axis === "x") {
        const track = event.currentTarget as HTMLElement;
        track.setPointerCapture?.(event.pointerId);
        const front = track.querySelector(".co-carousel-card.is-active");
        taken = front ? new DOMMatrix(getComputedStyle(front).transform).m41 : 0;
        dragging = true;
      }
    }
    if (axis !== "x") return;
    moved = true;
    // Resist past the first and last card.
    const atEdge = (activeIndex === 0 && dx > 0) || (activeIndex === tariffs.length - 1 && dx < 0);
    pulled = atEdge ? dx * 0.3 : dx;
    dragX = taken + pulled;
  }

  function onPointerUp(event: PointerEvent) {
    if (pointerId !== event.pointerId) return;
    pointerId = null;
    if (dragging) {
      const shift =
        Math.abs(pulled) > step * 0.22 ? Math.max(1, Math.round(Math.abs(pulled) / step)) : 0;
      const target = activeIndex - Math.sign(pulled) * shift;
      dragging = false;
      dragX = 0;
      if (shift) select(target);
    }
    axis = null;
  }

  function onCardClick(index: number) {
    if (moved) {
      moved = false;
      return;
    }
    select(index);
  }

  function onKeydown(event: KeyboardEvent) {
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      event.preventDefault();
      select(activeIndex + 1);
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      event.preventDefault();
      select(activeIndex - 1);
    } else if (event.key === "Home") {
      event.preventDefault();
      select(0);
    } else if (event.key === "End") {
      event.preventDefault();
      select(tariffs.length - 1);
    }
  }

  // Keep focus on the newly active card when the keyboard moves the selection.
  let group = $state<HTMLElement | null>(null);
  $effect(() => {
    void activeIndex;
    const root = group;
    if (!root || !root.contains(document.activeElement)) return;
    root.querySelector<HTMLElement>(".co-carousel-card.is-active")?.focus({
      preventScroll: true,
    });
  });
</script>

<div
  class={[
    "co-carousel",
    {
      "is-dragging": dragging,
      "has-overflow": overflow && show.includes("image"),
      "is-flat": flat,
      "is-placed": placed,
    },
  ]}
  data-motion={motion}
  style:--co-card={`${cardWidth.toFixed(1)}px`}
  bind:clientWidth={width}
>
  <div
    bind:this={group}
    class="co-carousel-track"
    role="radiogroup"
    aria-label={label}
    tabindex="-1"
    onpointerdown={onPointerDown}
    onpointermove={onPointerMove}
    onpointerup={onPointerUp}
    onpointercancel={onPointerUp}
    onkeydown={onKeydown}
  >
    {#each tariffs as tariff, index (tariff.key)}
      <button
        type="button"
        class={["co-carousel-card", { "is-active": index === activeIndex }]}
        role="radio"
        aria-checked={index === activeIndex}
        aria-label={tariff.title}
        tabindex={index === activeIndex ? 0 : -1}
        style={cardStyle(index)}
        onclick={() => onCardClick(index)}
      >
        <CheckoutTariffCard
          {tariff}
          {show}
          {overflow}
          {figures}
          {ribbon}
          {animateValues}
          active={index === activeIndex}
          {lang}
          {t}
        />
      </button>
    {/each}
  </div>
  {#if tariffs.length > 1 && !flat}
    <div class="co-carousel-dots">
      {#each tariffs as tariff, index (tariff.key)}
        <button
          type="button"
          class={["co-carousel-dot", { "is-active": index === activeIndex }]}
          aria-label={tariff.title}
          aria-current={index === activeIndex ? "true" : undefined}
          tabindex="-1"
          onclick={() => select(index)}
        ></button>
      {/each}
    </div>
  {/if}
</div>
