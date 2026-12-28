<script lang="ts">
  import { tick, untrack } from "svelte";
  import type { GlassView } from "$lib/appearance/art/glass.js";
  import { clipsWork } from "./glass/clipCanvas.js";
  import { glassMayMove, restingPlace, startingPlace } from "./glass/glassMotion.js";
  import { ringPlane } from "./glass/ringPlane.js";
  import { loadClip } from "./glass/clipFile.js";
  import CheckoutSoft from "./CheckoutSoft.svelte";
  import { playGlass, type GlassPlayer } from "./glass/glassPlayer.js";

  // A glass object: its still picture at once, then its clip over it, which
  // starts from the very same pose. Whatever the clip lacks (a decoder, WebGL,
  // network, speed), the picture stays and nobody sees a difference but motion.
  let {
    view,
    active = true,
    held = false,
    next = false,
    motion = "smooth",
    level = 1,
    tint = "",
    soft = false,
  }: {
    view: GlassView;
    /** In front of the customer: only such an object moves. */
    active?: boolean;
    /** The page is under a finger: the object stops where it is and goes on afterwards. */
    held?: boolean;
    /** One turn away: its clip is brought in while the one in front plays. */
    next?: boolean;
    motion?: string;
    /** fill: the share to show, 0 to 1. */
    level?: number;
    /** A filter that brings the glass to the colour of its tariff. */
    tint?: string;
    /** It may stand at the edge of the stage, out of focus. */
    soft?: boolean;
  } = $props();

  /** The object in front gets the network first. */
  const NEXT_AFTER_MS = 1500;

  let host = $state<HTMLElement>();
  let image = $state<HTMLImageElement>();
  /** How many files it has shown: another tone or another place is another one. */
  let loads = $state(0);
  /** Clips over the picture: one may still be leaving when the next one comes. */
  let clips = $state(0);
  /** The object whose entrance is over, or never was. */
  let settled = $state("");
  let player: GlassPlayer | null = null;
  /** The clip it plays. */
  let playing = "";
  let shown: { name: string; clip: string } | null = null;

  const moves = $derived(active && clipsWork() && glassMayMove(motion));
  const comesOnce = $derived(view.motion === "spin" || view.motion === "arrive");
  const rest = $derived(restingPlace(view.motion, level));
  /** An object that has made its entrance lives on: it goes on swaying a little, by styles. */
  const sways = $derived(comesOnce && motion === "smooth" && settled === view.name && clips === 0);
  const place = $derived(moves && settled !== view.name ? startingPlace(view.motion) : rest);

  // The same object in another light has made its entrance already.
  $effect.pre(() => {
    const { name, clip } = view;
    if (shown?.name === name && shown.clip !== clip) settled = name;
    shown = { name, clip };
  });

  $effect(() => {
    const target = host;
    const { name, clip, motion: kind, camera, square } = view;
    if (!moves || !target || (comesOnce && untrack(() => settled === name))) return;
    // One that has only turned away for a moment goes on from where it stopped.
    if (playing !== clip || !player?.back()) {
      player?.stop();
      player = untrack(() =>
        playGlass(target, {
          clip,
          motion: kind,
          plane: camera && ((at) => ringPlane(camera, square, at)),
          from: place,
          level: () => level,
          calm: motion === "subtle",
          onshown: (visible) => (clips += visible ? 1 : -1),
          async onrest() {
            settled = name;
            await tick();
            await image?.decode().catch(() => {});
          },
        })
      );
      playing = clip;
    }
    return player.leave;
  });

  // The clip of another light would lie over the new picture until it is let go.
  $effect(() => {
    if (playing && playing !== view.clip) player?.stop();
  });

  $effect(() => {
    void level;
    player?.wake();
  });

  $effect(() => {
    void moves;
    player?.hold(held);
  });

  $effect(() => {
    const { clip } = view;
    if (!next || !clipsWork() || !glassMayMove(motion)) return;
    const timer = setTimeout(() => void loadClip(clip).catch(() => {}), NEXT_AFTER_MS);
    return () => clearTimeout(timer);
  });

  // An entrance ends on another picture than it starts with: that one is asked for early.
  $effect(() => {
    if (place !== rest) new Image().src = view.still(rest);
  });
</script>

<span
  class={[
    "co-glass",
    {
      "is-loaded": loads > 0,
      "is-playing": clips > 0,
      "is-swaying": sways,
      "is-held": held || !active,
    },
  ]}
  style:width={`${view.square[2] * 100}%`}
  style:filter={tint || null}
  aria-hidden="true"
>
  <span bind:this={host} class="co-sharp">
    <img
      bind:this={image}
      src={view.still(place)}
      alt=""
      decoding="async"
      draggable="false"
      onload={() => (loads += 1)}
    />
  </span>
  {#if soft && loads && image}
    {#key loads}<CheckoutSoft {image} />{/key}
  {/if}
</span>
