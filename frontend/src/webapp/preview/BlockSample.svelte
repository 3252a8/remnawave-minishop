<script lang="ts">
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import PreviewExample from "../PreviewExample.svelte";

  // The theme editor's preview: a block with nothing to show in this shop — the help
  // without an article, a plugin's block without content — by its name and its place.
  let { name, t }: { name: string; t: Translate } = $props();
</script>

<Card>
  <h3 class="card-heading block-sample-name">
    <span>{name}</span><PreviewExample {t} />
  </h3>
  <Skeleton variant="line" />
  <Skeleton variant="short" />
</Card>

<style>
  .block-sample-name {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
</style>
