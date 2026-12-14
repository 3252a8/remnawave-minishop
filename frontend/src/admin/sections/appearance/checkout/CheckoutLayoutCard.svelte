<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Popover } from "$components/ui/primitives.js";
  import {
    Check,
    Copy,
    Download,
    Ellipsis,
    Eye,
    Pencil,
    Sliders,
    Trash2,
  } from "$components/ui/icons.js";
  import type { CheckoutLayoutItem } from "$lib/admin/checkoutLayoutsApi";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutLayoutThumb from "./CheckoutLayoutThumb.svelte";

  // One template card of the library. The row under the text always holds the
  // same four controls whatever the card width: preview, activate, the main
  // action (edit an own copy or classic, copy a built-in) and "more" with the rest, so
  // built-in and own cards line up and nothing is clipped by the card edge.
  let {
    at,
    item,
    name,
    description,
    source,
    active,
    editable = !item.builtin,
    busy = false,
    onpreview,
    onactivate,
    onedit,
    oncopy,
    onexport,
    ondelete,
  }: {
    at: Translate;
    item: CheckoutLayoutItem;
    name: string;
    description: string;
    source: string;
    active: boolean;
    /** Its editor changes something of its own: an own copy, or classic. */
    editable?: boolean;
    busy?: boolean;
    onpreview: () => void;
    onactivate: () => void;
    onedit: () => void;
    oncopy: () => void;
    onexport: () => void;
    ondelete: () => void;
  } = $props();

  const broken = $derived(item.state === "broken");
  const reading = $derived.by(() => {
    if (broken) return at("checkout_layout_state_broken");
    return item.state === "partial" ? at("checkout_layout_state_partial") : "";
  });
  let menuOpen = $state(false);
  const moreLabel = $derived(at("checkout_layout_more_named", { name }));

  function choose(action: () => void) {
    menuOpen = false;
    action();
  }
</script>

<article
  class="cb-card"
  class:is-active={active}
  data-layout-key={item.key}
  data-state={item.state}
>
  <div class="cb-card-preview">
    {#if active}<span class="cb-card-active"><Check size={12} />{at("checkout_layout_active")}</span
      >{/if}
    <CheckoutLayoutThumb layout={item.layout} />
  </div>
  <div class="cb-card-body">
    <h4>{name}</h4>
    <p>{description}</p>
    <small>{source}</small>
    {#if reading}<p class="cb-card-state" class:is-broken={broken}>{reading}</p>{/if}
    <div class="cb-card-actions">
      {#if broken}
        <AdminButton
          size="sm"
          variant="dangerSoft"
          disabled={busy}
          aria-label={at("checkout_layout_delete_named", { name })}
          onclick={ondelete}><Trash2 size={14} />{at("checkout_layout_delete")}</AdminButton
        >
      {:else}
        <div class="cb-card-main">
          <AdminButton
            size="icon"
            aria-label={at("checkout_layout_preview_named", { name })}
            title={at("checkout_layout_preview")}
            onclick={onpreview}><Eye size={15} /></AdminButton
          >
          {#if active}
            <span class="cb-card-selected">{at("checkout_layout_selected")}</span>
          {:else}
            <AdminButton
              size="sm"
              disabled={busy}
              aria-label={at("checkout_layout_activate_named", { name })}
              onclick={onactivate}>{at("checkout_layout_activate")}</AdminButton
            >
          {/if}
        </div>
        <div class="cb-card-tools">
          {#if !editable}
            <AdminButton
              size="icon"
              disabled={busy}
              aria-label={at("checkout_layout_copy_named", { name })}
              title={at("checkout_layout_copy_edit")}
              onclick={oncopy}><Copy size={15} /></AdminButton
            >
          {:else}
            <AdminButton
              size="icon"
              aria-label={at("checkout_layout_edit_named", { name })}
              title={at("checkout_layout_edit")}
              onclick={onedit}><Pencil size={15} /></AdminButton
            >
          {/if}
          <Popover.Root bind:open={menuOpen}>
            <Popover.Trigger>
              {#snippet child({ props })}
                <AdminButton
                  {...props}
                  size="icon"
                  variant="ghost"
                  aria-label={moreLabel}
                  title={at("checkout_layout_more")}><Ellipsis size={16} /></AdminButton
                >
              {/snippet}
            </Popover.Trigger>
            <Popover.Portal>
              <Popover.Content
                class="cb-card-menu"
                align="end"
                sideOffset={6}
                collisionPadding={12}
                aria-label={moreLabel}
              >
                {#if !editable}
                  <AdminButton
                    class="cb-card-menu-item"
                    variant="ghost"
                    onclick={() => choose(onedit)}
                    ><Sliders size={15} />{at("checkout_layout_open_settings")}</AdminButton
                  >
                {:else}
                  <AdminButton
                    class="cb-card-menu-item"
                    variant="ghost"
                    disabled={busy}
                    onclick={() => choose(oncopy)}
                    ><Copy size={15} />{at("checkout_layout_copy")}</AdminButton
                  >
                {/if}
                <AdminButton
                  class="cb-card-menu-item"
                  variant="ghost"
                  aria-label={at("checkout_layout_export_named", { name })}
                  onclick={() => choose(onexport)}
                  ><Download size={15} />{at("checkout_layout_export")}</AdminButton
                >
                {#if !item.builtin}
                  <AdminButton
                    class="cb-card-menu-item cb-card-menu-danger"
                    variant="dangerSoft"
                    disabled={busy}
                    aria-label={at("checkout_layout_delete_named", { name })}
                    onclick={() => choose(ondelete)}
                    ><Trash2 size={15} />{at("checkout_layout_delete")}</AdminButton
                  >
                {/if}
              </Popover.Content>
            </Popover.Portal>
          </Popover.Root>
        </div>
      {/if}
    </div>
  </div>
</article>

<style>
  .cb-card-body .cb-card-state {
    margin: 0;
    color: var(--warning-text, var(--admin-text));
    font-size: 12.5px;
    line-height: 1.4;
  }
  .cb-card-body .cb-card-state.is-broken {
    color: var(--danger-text, var(--danger));
  }
  .cb-card {
    display: flex;
    flex-direction: column;
    min-width: 0;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 14px;
    background: var(--admin-surface);
    transition: border-color 160ms ease;
  }
  .cb-card:hover {
    border-color: var(--admin-border-strong);
  }
  .cb-card.is-active {
    border-color: color-mix(in srgb, var(--accent) 70%, var(--admin-border));
  }
  .cb-card-preview {
    position: relative;
    display: flex;
    align-items: flex-end;
    justify-content: center;
    height: 190px;
    border-bottom: 1px solid var(--admin-border);
    background: var(--admin-bg);
  }
  .cb-card-active {
    position: absolute;
    top: 10px;
    left: 10px;
    z-index: 1;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 9px;
    border-radius: 8px;
    background: var(--accent);
    color: var(--accent-contrast);
    font-size: 12px;
    font-weight: 700;
  }
  .cb-card-body {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
    padding: 16px;
  }
  .cb-card-body h4 {
    margin: 0;
    font-size: 15px;
    font-weight: 700;
    overflow-wrap: anywhere;
  }
  .cb-card-body p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.45;
  }
  .cb-card-body small {
    color: var(--admin-muted);
    font-size: 12px;
    opacity: 0.85;
  }
  /* Two groups that wrap as wholes: on a very narrow card the tools move to
     their own line instead of being pushed past the card edge. */
  .cb-card-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px 6px;
    min-width: 0;
    margin-top: auto;
    padding-top: 8px;
  }
  .cb-card-main,
  .cb-card-tools {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .cb-card-tools {
    margin-left: auto;
  }
  .cb-card-selected {
    padding: 0 6px;
    color: var(--admin-muted);
    font-size: 13px;
    font-weight: 600;
  }
  :global(.cb-card-menu) {
    z-index: 60;
    display: grid;
    gap: 2px;
    min-width: 200px;
    max-width: calc(100vw - 24px);
    padding: 6px;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--panel-2);
    box-shadow: var(--shadow-popover);
  }
  :global(.cb-card-menu .cb-card-menu-item) {
    width: 100%;
    justify-content: flex-start;
    white-space: nowrap;
  }
  :global(.cb-card-menu .cb-card-menu-danger) {
    margin-top: 4px;
  }
</style>
