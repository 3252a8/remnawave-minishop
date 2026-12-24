<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Check, Copy } from "$components/ui/icons.js";
  import type { OwnResult } from "$lib/admin/checkoutOwnVersion.svelte";
  import type { Translate } from "$lib/webapp/types";

  // A built-in template is changed like any other, and what is saved of it becomes a
  // template of the shop's own. Before the first save this says so; after it, where
  // the new template is and what the shop shows now.

  let {
    at,
    source,
    own,
    classic = false,
    result = null,
    busy = false,
    onactivate,
    onrestore,
  }: {
    at: Translate;
    /** The built-in it is made from. */
    source: string;
    /** The name the new template has, or will have. */
    own: string;
    classic?: boolean;
    result?: OwnResult | null;
    busy?: boolean;
    onactivate: () => void;
    onrestore: () => void;
  } = $props();

  const text = $derived.by(() => {
    if (!result) {
      return classic
        ? at("checkout_layout_own_text_classic", { name: own })
        : at("checkout_layout_own_text", { name: own, base: source });
    }
    if (result.kind === "active")
      return at("checkout_layout_own_saved_active", { name: own, base: source });
    if (result.kind === "kept")
      return at("checkout_layout_own_saved", { name: own, shown: result.shown });
    if (result.kind === "activated") return at("checkout_layout_own_activated", { name: own });
    if (result.kind === "restored")
      return at("checkout_layout_own_restored", { name: own, base: source });
    return at("checkout_layout_own_unactivated", { name: own });
  });
</script>

{#if result}
  <div class="cb-own is-saved" data-own-saved={result.kind}>
    <span class="cb-own-mark" aria-hidden="true"><Check size={14} /></span>
    <p role="status">{text}</p>
    {#if result.kind === "active"}
      <AdminButton size="sm" variant="ghost" disabled={busy} data-own-restore onclick={onrestore}
        >{at("checkout_layout_own_restore", { base: source })}</AdminButton
      >
    {:else if result.kind !== "activated"}
      <AdminButton
        size="sm"
        variant="primary"
        disabled={busy}
        data-own-activate
        onclick={onactivate}>{at("checkout_layout_activate")}</AdminButton
      >
    {/if}
  </div>
{:else}
  <div class="cb-own" data-own-note>
    <Copy size={18} aria-hidden="true" />
    <div>
      <strong>{at("checkout_layout_own_title")}</strong>
      <p>{text}</p>
    </div>
  </div>
{/if}

<style>
  .cb-own {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    margin-bottom: 16px;
    padding: 12px 14px;
    border: 1px solid color-mix(in srgb, var(--accent) 35%, var(--admin-border));
    border-radius: 12px;
    background: color-mix(in srgb, var(--accent) 7%, transparent);
    color: var(--admin-text);
  }
  .cb-own > :global(svg) {
    flex: none;
    margin-top: 1px;
    color: var(--accent);
  }
  .cb-own > div {
    display: grid;
    gap: 3px;
    min-width: 0;
  }
  .cb-own strong {
    font-size: 14px;
    font-weight: 650;
  }
  .cb-own p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.5;
  }
  .cb-own.is-saved {
    flex-wrap: wrap;
    align-items: center;
    border-color: color-mix(in srgb, var(--accent) 50%, var(--admin-border));
    background: color-mix(in srgb, var(--accent) 10%, transparent);
  }
  .cb-own.is-saved p {
    flex: 1 1 260px;
    color: var(--admin-text);
  }
  .cb-own-mark {
    display: inline-flex;
    flex: none;
    align-items: center;
    justify-content: center;
    width: 22px;
    height: 22px;
    border-radius: 50%;
    background: var(--accent);
    color: var(--accent-contrast);
  }
</style>
