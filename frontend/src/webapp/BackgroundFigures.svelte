<script lang="ts">
  import { untrack } from "svelte";
  import { screenPoints } from "$lib/appearance/art/screenPoints";
  import { themeArtFigure } from "$lib/appearance/art/themeArtLazy";

  // The glass figures of the media library behind the screens (the background `shapes` with
  // the drawing `figures`), the nearest first: where each stands and how it moves is in
  // styles/theme-background-figures.css. A figure comes in once its file is there; without
  // one there is no figure.
  let {
    figures,
    tone,
    lang = "",
  }: { figures: readonly string[]; tone: "light" | "dark"; lang?: string } = $props();

  // The nearest is as wide as the screen: it is measured before its file is asked for, and
  // takes the large one where the usual would be stretched. The others are soft with distance.
  let points = $state(0);
  /** The large file did not come: the usual one does. */
  let usual = $state(false);
  function measure(node: HTMLElement) {
    if (node.dataset.figure !== "1") return;
    const look = () => (points = Math.max(points, screenPoints(node.offsetWidth)));
    untrack(look);
    const sizes = new ResizeObserver(look);
    sizes.observe(node);
    return () => sizes.disconnect();
  }
  const drawn = $derived(
    figures
      .map((name, index) => themeArtFigure(name, tone, lang, index || usual ? 0 : points))
      .filter((figure) => figure !== null)
  );
  /** The file each figure is drawn from: the one before stays until the next has come. */
  let shown = $state.raw<Record<number, string>>({});
</script>

{#if drawn.length}
  <div class="bg-figures" aria-hidden="true" data-count={drawn.length}>
    {#each drawn as { url, accent }, index (index)}
      <span
        class={["bg-figure", { "is-drawn": shown[index] }]}
        data-figure={index + 1}
        style:--figure={shown[index] ? `url("${shown[index]}")` : undefined}
        style:--figure-accent={accent}
        {@attach measure}
        ><i></i>{#if index || points}<img
            src={url}
            alt=""
            hidden
            onload={() => (shown = { ...shown, [index]: url })}
            onerror={() => index || (usual = true)}
          />{/if}</span
      >
    {/each}
  </div>
{/if}
