<script lang="ts">
  import { familyColor } from "$lib/webapp/familyColors";

  /** A person by the first letter, in the colour their devices have in the bar. */
  let { name, index, size = 40 }: { name: string; index: number; size?: number } = $props();
  const letter = $derived([...name.trim()][0]?.toUpperCase() ?? "?");
</script>

<span
  class="family-face"
  style:--family-tone={familyColor(index)}
  style:--family-face="{size}px"
  aria-hidden="true">{letter}</span
>

<style>
  .family-face {
    display: grid;
    flex: none;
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
</style>
