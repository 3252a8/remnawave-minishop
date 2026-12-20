<script lang="ts">
  import { Skeleton } from "$components/ui/index.js";

  type Props = { label: string; admin?: boolean };
  let { label, admin = false }: Props = $props();
</script>

<div class={["section-skeleton", { admin }]} role="status" aria-label={label} aria-busy="true">
  {#if admin}
    <Skeleton height="36px" />
  {:else}
    <div class="heading">
      <Skeleton width="40px" />
      <div class="lines">
        <Skeleton variant="title" width="min(180px, 70%)" />
        <Skeleton variant="short" width="min(260px, 90%)" />
      </div>
    </div>
  {/if}
  <div class="rows">
    {#each ["62%", "48%", "56%", "42%"] as width (width)}
      <div class="row">
        <div class="lines">
          <Skeleton variant="title" {width} />
          <Skeleton variant="line" width="32%" />
        </div>
        <Skeleton variant="badge" />
      </div>
    {/each}
  </div>
</div>

<style>
  .section-skeleton,
  .lines {
    display: grid;
    gap: 12px;
    min-width: 0;
  }
  .lines {
    gap: 8px;
  }
  .heading,
  .row {
    display: grid;
    align-items: center;
    gap: 12px;
    grid-template-columns: auto minmax(0, 1fr);
  }
  .rows {
    border: 1px solid var(--border);
    border-radius: var(--radius-card);
    background: var(--panel);
  }
  .row {
    grid-template-columns: minmax(0, 1fr) auto;
    padding: 16px;
  }
  .row + .row {
    border-top: 1px solid var(--border);
  }
  .admin {
    --border: var(--admin-border);
    --panel: var(--admin-surface);
    --muted: var(--admin-muted);
    gap: 16px;
  }
</style>
