<script lang="ts">
  import { AdminPersonCell } from "$components/patterns/admin/index.js";
  import type { components } from "$lib/api/openapi.generated";
  import { compactUserId } from "$lib/admin/format";
  import type { Translate } from "./types";

  type Touch = components["schemas"]["AdTouchOut"];
  type Props = {
    touch: Touch;
    at: Translate;
    onopenuser?: (userId: number) => void;
  };
  let { touch, at, onopenuser }: Props = $props();

  const person = $derived(touch.user ?? null);
  // An account merge keeps the id the touch was first recorded for.
  const merged = $derived(
    touch.original_user_id != null && touch.original_user_id !== touch.user_id
      ? touch.original_user_id
      : null
  );
</script>

{#snippet mergedNote()}
  <span class="ad-touch-merged"
    >{at("ads_touch_merged_from", { id: compactUserId(String(merged)) })}</span
  >
{/snippet}

{#if person}
  <AdminPersonCell
    user={person}
    details={merged !== null ? mergedNote : undefined}
    onopen={onopenuser ? () => onopenuser(person.user_id) : undefined}
  />
{:else if touch.user_id != null}
  <!-- The account no longer exists; the id is all that is left of it. -->
  <span class="ad-touch-gone">{at("ads_touch_deleted_user", { id: touch.user_id })}</span>
{:else}
  <AdminPersonCell vacant fallbackName={at("ads_anonymous")} />
{/if}

<style>
  .ad-touch-merged,
  .ad-touch-gone {
    color: var(--admin-muted);
    font-size: 11px;
    overflow-wrap: anywhere;
  }
</style>
