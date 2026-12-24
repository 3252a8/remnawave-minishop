<script lang="ts">
  import type { Snippet } from "svelte";
  import { compactUserId } from "$lib/admin/format";
  type Props = {
    name: string;
    secondary?: string;
    idText?: string;
    initials?: string;
    avatarUrl?: string;
    details?: Snippet;
    onopen?: () => void;
  };

  let {
    name,
    secondary = "",
    idText = "",
    initials = "",
    avatarUrl = "",
    details,
    onopen,
  }: Props = $props();

  // Minishop ids share a long prefix, so the tail is what tells rows apart;
  // the full id stays in the tooltip and on the user card.
  const shortId = $derived(compactUserId(idText));
</script>

{#snippet identity()}
  <span class="admin-user-cell-name">{name}</span>
  {#if secondary}<span class="admin-user-cell-secondary">{secondary}</span>{/if}
  {#if idText}
    <span class="admin-user-cell-id" title={shortId === idText ? undefined : idText}>{shortId}</span
    >
  {/if}
{/snippet}

<div class={["admin-user-cell", { "with-details": Boolean(details) }]}>
  <span class="admin-avatar admin-avatar-sm">
    {#if avatarUrl}
      <img src={avatarUrl} alt="" loading="lazy" referrerpolicy="no-referrer" />
    {:else}
      <span>{initials}</span>
    {/if}
  </span>
  <div class="admin-user-cell-text">
    {#if onopen}
      <button type="button" class="identity" aria-label={name} onclick={onopen}
        >{@render identity()}</button
      >
    {:else}
      {@render identity()}
    {/if}
    {@render details?.()}
  </div>
</div>

<style>
  .admin-user-cell {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }

  .admin-user-cell-text {
    display: grid;
    gap: 2px;
    min-width: 0;
    text-align: left;
    flex: 1;
  }

  .with-details {
    align-items: flex-start;
  }

  .admin-user-cell-name {
    font-weight: 650;
    font-size: 13px;
    line-height: 1.25;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .identity {
    display: grid;
    gap: 2px;
    align-content: center;
    min-width: 0;
    min-height: 32px;
    padding: 0;
    border: 0;
    border-radius: 4px;
    background: transparent;
    color: inherit;
    text-align: left;
    cursor: pointer;
  }

  .identity:hover .admin-user-cell-name {
    color: var(--accent-readable, var(--accent));
    text-decoration: underline;
  }

  .identity:focus-visible {
    outline: 2px solid var(--admin-ring);
    outline-offset: 2px;
  }

  .admin-user-cell-secondary {
    font-size: 11px;
    color: var(--admin-dim);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .admin-user-cell-id {
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--admin-muted);
  }
</style>
