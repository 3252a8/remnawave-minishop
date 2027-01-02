<script lang="ts">
  import { familyColor } from "$lib/webapp/familyColors";

  import AvatarImage from "$components/patterns/webapp/AvatarImage.svelte";

  /** A person by the picture or the first letter, in the colour their devices have in the bar. */
  let {
    name,
    index,
    avatar = "",
    size = 40,
  }: { name: string; index: number; avatar?: string; size?: number } = $props();
  const letter = $derived([...name.trim()][0]?.toUpperCase() ?? "?");
</script>

<span
  class="family-face"
  style:--family-tone={familyColor(index)}
  style:--family-face="{size}px"
  aria-hidden="true"
>
  <!-- The letter is there until the picture has loaded, and when it does not. -->
  {letter}
  {#if avatar}<AvatarImage src={avatar}>{#snippet placeholder()}{/snippet}</AvatarImage>{/if}
</span>

<style>
  .family-face {
    position: relative;
    display: grid;
    flex: none;
    box-sizing: border-box;
    overflow: hidden;
    width: var(--family-face);
    height: var(--family-face);
    place-items: center;
    border: 1px solid color-mix(in srgb, var(--family-tone) 55%, transparent);
    border-radius: 999px;
    background: color-mix(in srgb, var(--family-tone) 20%, transparent);
    color: color-mix(in srgb, var(--family-tone) 62%, var(--text));
    font-size: calc(var(--family-face) * 0.4);
    font-weight: 700;
    line-height: 1;
  }
  .family-face :global(img) {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
</style>
