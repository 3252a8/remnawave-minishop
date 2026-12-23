<script lang="ts">
  import { Label } from "$components/ui/primitives.js";
  import type { Snippet } from "svelte";

  type Props = {
    children?: Snippet;
    hint?: string;
    /** What is wrong with the value; it takes the place of the hint. */
    error?: string;
    label?: string;
  };

  let { label = "", hint = "", error = "", children }: Props = $props();
</script>

<div class="admin-field">
  <Label.Root class="admin-field-label">
    {#if label}<span>{label}</span>{/if}
    {@render children?.()}
    {#if error}
      <small class="admin-field-error" role="alert">{error}</small>
    {:else if hint}
      <small>{hint}</small>
    {/if}
  </Label.Root>
</div>

<style>
  .admin-field {
    min-width: 0;
  }
  .admin-field :global(.admin-field-label) {
    display: grid;
    gap: 6px;
    min-width: 0;
    align-content: start;
  }
  .admin-field :global(.admin-field-error) {
    color: var(--danger);
  }
</style>
