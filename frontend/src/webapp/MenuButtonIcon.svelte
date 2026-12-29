<script lang="ts">
  import { iconByName } from "$components/ui/iconSet";

  let {
    icon = "",
    fallback = "",
    size = 21,
  }: {
    icon?: string;
    /** Drawn for a name this version does not know. */
    fallback?: string;
    size?: number;
  } = $props();
  const Icon = $derived(iconByName(icon) ?? iconByName(fallback));
</script>

{#if Icon}<Icon {size} />{/if}
