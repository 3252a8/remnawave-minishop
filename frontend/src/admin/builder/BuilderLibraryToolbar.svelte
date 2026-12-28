<script lang="ts">
  import type { Snippet } from "svelte";
  import { AdminBadge, AdminListToolbar } from "$components/patterns/admin/index.js";

  // The head of an appearance library: its name with the number of items, the bar of what
  // the library as a whole does, then the list toolbar with the search and the actions
  // beside it. `size` as on the cards.
  let {
    size,
    title,
    titleId,
    count,
    class: className = "",
    bar,
    search,
    actions,
  }: {
    size: "sm" | "md";
    title: string;
    /** For the library and its grid to be named by the heading. */
    titleId?: string;
    /** Unknown while the list loads. */
    count?: number;
    class?: string;
    bar?: Snippet;
    search?: Snippet;
    actions?: Snippet;
  } = $props();
</script>

<div class={["builder-library-title", className]} data-size={size}>
  <h3 id={titleId}>{title}</h3>
  {#if count !== undefined}<AdminBadge>{count}</AdminBadge>{/if}
</div>
{@render bar?.()}
<AdminListToolbar {search} {actions} />

<style>
  .builder-library-title {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  .builder-library-title h3 {
    margin: 0;
    font-size: 17px;
    font-weight: 700;
  }
  .builder-library-title[data-size="sm"] {
    flex-wrap: nowrap;
    gap: 12px;
  }
</style>
