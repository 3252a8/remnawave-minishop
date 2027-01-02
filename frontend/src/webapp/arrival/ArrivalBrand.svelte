<script lang="ts">
  import BrandMark from "$lib/webapp/BrandMark.svelte";
  import type { BrandConfig } from "$lib/webapp/types.js";

  // Whose shop it is, in one low line: what the person came for stands large under it.
  let { brand, brandTitle }: { brand: BrandConfig; brandTitle: string } = $props();
</script>

<div>
  <BrandMark {brand} />
  <strong>{brandTitle}</strong>
</div>

<style>
  div {
    display: flex;
    align-items: center;
    justify-content: center;
    min-width: 0;
    gap: 10px;
    overflow-wrap: anywhere;
  }
</style>
