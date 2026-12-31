<script lang="ts">
  import type { Snippet } from "svelte";
  import { compactUserId } from "$lib/admin/format";
  type Props = {
    name: string;
    secondary?: string;
    idText?: string;
    initials?: string;
    avatarUrl?: string;
    /** Hint of the open action, e.g. "Open user card". */
    title?: string;
    /** Nobody is known here yet: a "?" for the photo and a bar for the second line. */
    vacant?: boolean;
    details?: Snippet;
    onopen?: () => void;
  };

  let {
    name,
    secondary = "",
    idText = "",
    initials = "",
    avatarUrl = "",
    title = "",
    vacant = false,
    details,
    onopen,
  }: Props = $props();

  // Minishop ids share a long prefix, so the tail is what tells rows apart;
  // the full id stays in the tooltip and on the user card.
  const shortId = $derived(compactUserId(idText));
</script>

{#snippet identity()}
  <span class="admin-user-cell-name">{name}</span>
  {#if secondary}
    <span class="admin-user-cell-secondary">{secondary}</span>
  {:else if vacant}
    <span class="vacant-line" aria-hidden="true"></span>
  {/if}
  {#if idText}
    <span class="admin-user-cell-id" title={shortId === idText ? undefined : idText}>{shortId}</span
    >
  {/if}
{/snippet}

<div
  class={["admin-user-cell", { "with-details": Boolean(details), opens: Boolean(onopen), vacant }]}
>
  <span class="admin-avatar admin-avatar-sm" aria-hidden={vacant || undefined}>
    {#if vacant}
      <span>?</span>
    {:else if avatarUrl}
      <img src={avatarUrl} alt="" loading="lazy" referrerpolicy="no-referrer" />
    {:else}
      <span>{initials}</span>
    {/if}
  </span>
  <div class="admin-user-cell-text">
    {#if onopen}
      <button
        type="button"
        class="identity"
        title={title || undefined}
        aria-label={name}
        onclick={onopen}>{@render identity()}</button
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

  /* The photo opens the card too, without a second tab stop next to the name. A cell that opens
     nothing stays in the flow: its row may have a checkbox stretched over it. */
  .opens {
    position: relative;
  }

  .identity::after {
    content: "";
    position: absolute;
    inset: 0 auto 0 0;
    width: 46px;
  }

  .with-details .identity {
    min-height: 24px;
  }

  .identity:hover .admin-user-cell-name {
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

  .vacant .admin-avatar {
    border-style: dashed;
    background: transparent;
    color: var(--admin-muted);
    font-size: 14px;
  }

  .vacant .admin-user-cell-name {
    color: var(--admin-muted);
    font-weight: 500;
  }

  .vacant-line {
    width: min(72px, 60%);
    height: 6px;
    margin-top: 4px;
    border-radius: 3px;
    background: var(--admin-border);
  }

  .admin-user-cell-id {
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--admin-muted);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
