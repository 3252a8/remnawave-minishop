<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Copy, Download, Eye, Trash2 } from "$components/ui/icons.js";
  import type { CheckoutLayoutItem } from "$lib/admin/checkoutLayoutsApi";
  import type { Translate } from "$lib/webapp/types";
  import BuilderCardMenu from "../../../builder/BuilderCardMenu.svelte";
  import BuilderLibraryCard from "../../../builder/BuilderLibraryCard.svelte";
  import CheckoutLayoutThumb from "./CheckoutLayoutThumb.svelte";

  // One template card of the library. The row under the text always holds the
  // same controls whatever the card width: preview, activate, "customize" and "more"
  // with the rest, so built-in and own cards line up and nothing is clipped by the card
  // edge. A built-in is customized like any other template: what is saved becomes a
  // template of the shop's own, so it needs no copy made first.
  let {
    at,
    item,
    name,
    description,
    source,
    active,
    busy = false,
    onpreview,
    onactivate,
    ontune,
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
    busy?: boolean;
    onpreview: () => void;
    onactivate: () => void;
    ontune: () => void;
    oncopy: () => void;
    onexport: () => void;
    ondelete: () => void;
  } = $props();

  const broken = $derived(item.state === "broken");
  const reading = $derived.by(() => {
    if (broken) return at("checkout_layout_state_broken");
    return item.state === "partial" ? at("checkout_layout_state_partial") : "";
  });
  const moreLabel = $derived(at("checkout_layout_more_named", { name }));
</script>

<BuilderLibraryCard
  size="md"
  class={["cb-card", active && "is-active"]}
  attributes={{ "data-layout-key": item.key, "data-state": item.state }}
  title={name}
  {description}
  {source}
  {active}
  activeLabel={at("checkout_layout_active")}
>
  {#snippet preview()}
    <CheckoutLayoutThumb layout={item.layout} />
  {/snippet}
  {#if reading}<p class={["cb-card-state", { "is-broken": broken }]}>{reading}</p>{/if}
  {#snippet actions()}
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
          <AdminButton
            size="sm"
            data-tune
            aria-label={at("checkout_layout_tune_named", { name })}
            onclick={ontune}>{at("checkout_layout_tune")}</AdminButton
          >
          <BuilderCardMenu label={moreLabel} title={at("checkout_layout_more")}>
            {#snippet children(close)}
              <AdminButton
                class="cb-card-menu-item"
                variant="ghost"
                disabled={busy}
                aria-label={at("checkout_layout_copy_named", { name })}
                onclick={() => {
                  close();
                  oncopy();
                }}><Copy size={15} />{at("checkout_layout_copy")}</AdminButton
              >
              <AdminButton
                class="cb-card-menu-item"
                variant="ghost"
                aria-label={at("checkout_layout_export_named", { name })}
                onclick={() => {
                  close();
                  onexport();
                }}><Download size={15} />{at("checkout_layout_export")}</AdminButton
              >
              {#if !item.builtin}
                <AdminButton
                  class="cb-card-menu-item cb-card-menu-danger"
                  variant="dangerSoft"
                  disabled={busy}
                  aria-label={at("checkout_layout_delete_named", { name })}
                  onclick={() => {
                    close();
                    ondelete();
                  }}><Trash2 size={15} />{at("checkout_layout_delete")}</AdminButton
                >
              {/if}
            {/snippet}
          </BuilderCardMenu>
        </div>
      {/if}
    </div>
  {/snippet}
</BuilderLibraryCard>

<style>
  .cb-card-state {
    margin: 0;
    color: var(--warning-text, var(--admin-text));
    font-size: 12.5px;
    line-height: 1.4;
  }
  .cb-card-state.is-broken {
    color: var(--danger-text, var(--danger));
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
</style>
