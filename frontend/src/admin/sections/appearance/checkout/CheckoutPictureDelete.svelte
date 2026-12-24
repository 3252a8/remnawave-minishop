<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import { Trash2 } from "$components/ui/icons.js";
  import {
    picturePlaces,
    type CheckoutPicture,
    type CheckoutPictureTemplate,
  } from "$lib/admin/checkoutLayoutsApi";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutPictureThumb from "./CheckoutPictureThumb.svelte";
  import { layoutName, type CheckoutLabels } from "./checkoutLabels";

  // Asks before an uploaded picture is deleted and names the templates that show it.
  let {
    at,
    labels,
    language,
    pictures,
    picture,
    draft = null,
    onremoved,
    onclose,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    language: string;
    pictures: CheckoutPictures;
    picture: CheckoutPicture | null;
    /** The template being edited, while its changes put this picture somewhere. */
    draft?: { key: string; title: string } | null;
    onremoved: (picture: CheckoutPicture) => void;
    onclose: () => void;
  } = $props();

  let busy = $state(false);
  let failed = $state("");
  // What the server named when it refused: the list may have grown meanwhile.
  let named = $state.raw<CheckoutPictureTemplate[] | null>(null);
  $effect.pre(() => {
    void picture;
    failed = "";
    named = null;
  });
  const places = $derived(named ?? picture?.used_in ?? []);
  const templates = $derived(
    [
      ...places.map(({ key, name, active }) => {
        const shown = { name: layoutName(labels, key, name, language) };
        return active
          ? at("checkout_layout_picture_place_active", shown)
          : at("checkout_layout_picture_place", shown);
      }),
      ...(draft && !places.some(({ key }) => key === draft.key)
        ? [at("checkout_layout_picture_place_unsaved", { name: draft.title })]
        : []),
    ].join(", ")
  );

  async function remove() {
    if (!picture || busy) return;
    const gone = picture;
    busy = true;
    failed = "";
    try {
      await pictures.remove(
        gone,
        places.map(({ key }) => key)
      );
      onremoved(gone);
    } catch (cause) {
      named = picturePlaces(cause) ?? named;
      failed = picturePlaces(cause)
        ? at("checkout_layout_picture_delete_changed")
        : at("checkout_layout_picture_delete_failed");
    } finally {
      busy = false;
    }
  }
</script>

<Dialog
  open={Boolean(picture)}
  portal
  title={at("checkout_layout_picture_delete_title")}
  class="admin-dialog admin-dialog-compact cb-picture-delete"
  closeLabel={at("close")}
  {onclose}
>
  {#if picture}
    <div class="cb-delete">
      <span><CheckoutPictureThumb picture={picture.url} /></span>
      <p>
        {templates
          ? at("checkout_layout_picture_delete_used", { templates })
          : at("checkout_layout_picture_delete_confirm")}
      </p>
    </div>
    {#if failed}<p class="cb-delete-failed" role="alert">{failed}</p>{/if}
  {/if}
  {#snippet footer()}
    <div class="cb-delete-actions">
      <AdminButton onclick={onclose}>{at("cancel")}</AdminButton>
      <AdminButton variant="danger" disabled={busy} onclick={remove}
        ><Trash2 size={14} />{at("checkout_layout_picture_delete_title")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<style>
  .cb-delete {
    display: grid;
    grid-template-columns: 72px minmax(0, 1fr);
    align-items: center;
    gap: 16px;
  }
  .cb-delete > span {
    aspect-ratio: 4 / 5;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 11px;
  }
  p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }
  .cb-delete-failed {
    margin-top: 12px;
    color: var(--danger-text, var(--danger));
  }
  .cb-delete-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
  @media (max-width: 480px) {
    .cb-delete-actions > :global(.admin-btn) {
      flex: 1 1 auto;
    }
  }
</style>
