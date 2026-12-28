<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import { Trash2 } from "$components/ui/icons.js";
  import {
    checkoutLayoutErrorCode,
    picturePlaces,
    type CheckoutPicture,
  } from "$lib/admin/checkoutLayoutsApi";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { Translate } from "$lib/webapp/types";
  import BuilderPictureThumb from "../../../builder/BuilderPictureThumb.svelte";
  import { checkoutLabels } from "../checkout/checkoutLabels";
  import { pictureUses } from "./media";
  import { mediaDraft } from "./mediaContext";

  // Asks before an uploaded picture leaves the library. A theme, its draft, a tariff
  // or a payment button keeps it (the server refuses too); templates go back to their automatic picture; an
  // older revision of a theme is only named: after a rollback its place is empty.
  let {
    at,
    pictures,
    picture,
    name,
    onclose,
  }: {
    at: Translate;
    pictures: CheckoutPictures;
    picture: CheckoutPicture | null;
    /** «Picture 2». */
    name: string;
    onclose: () => void;
  } = $props();

  const labels = $derived(checkoutLabels(at));
  const draftOf = mediaDraft();
  let busy = $state(false);
  let failed = $state("");
  // What the server named when it refused: the places may have changed meanwhile.
  let named = $state.raw<CheckoutPicture | null>(null);
  // Another picture asked about starts clean; the same one coming anew with the list does not.
  $effect.pre(() => {
    void picture?.url;
    failed = "";
    named = null;
  });
  const shown = $derived(named ?? picture);
  const uses = $derived(shown ? pictureUses(at, labels, shown) : []);
  const list = (items: typeof uses) =>
    items.map((use) => at("media_use_named", { kind: use.kind, name: use.name })).join(", ");
  const blockers = $derived(uses.filter((use) => use.blocks));
  const draft = $derived(draftOf());
  const templates = $derived([
    ...uses.filter((use) => !use.blocks && !use.older),
    ...(draft &&
    shown &&
    draft.has(shown.url) &&
    !shown.used_in.some(({ key }) => key === draft.key)
      ? [{ kind: at("media_use_template_unsaved"), name: draft.title, blocks: false, older: false }]
      : []),
  ]);
  const older = $derived(uses.filter((use) => use.older));

  async function remove() {
    if (!shown || busy || blockers.length) return;
    busy = true;
    failed = "";
    try {
      await pictures.remove(
        shown,
        shown.used_in.map(({ key }) => key)
      );
      onclose();
    } catch (cause) {
      const templatesNow = picturePlaces(cause);
      if (templatesNow) {
        named = { ...shown, used_in: templatesNow };
        failed = at("media_delete_changed");
      } else if (checkoutLayoutErrorCode(cause) === "checkout_picture_blocked") {
        const blocked = cause as Pick<CheckoutPicture, "themes" | "tariffs" | "payments">;
        named = {
          ...shown,
          themes: blocked.themes || [],
          tariffs: blocked.tariffs || [],
          payments: blocked.payments || [],
        };
        failed = at("media_delete_changed");
      } else if (checkoutLayoutErrorCode(cause) === "checkout_picture_themes_unknown") {
        failed = at("media_delete_themes_unknown");
      } else failed = at("media_delete_failed");
    } finally {
      busy = false;
    }
  }
</script>

<Dialog
  open={Boolean(picture)}
  portal
  title={at("media_delete_named", { name })}
  class="admin-dialog admin-dialog-compact cb-picture-delete"
  closeLabel={at("close")}
  {onclose}
>
  {#if shown}
    <div class="media-delete">
      <span><BuilderPictureThumb picture={shown.url} /></span>
      <div>
        {#if blockers.length}
          <p data-delete-blocked>{at("media_delete_blocked", { places: list(blockers) })}</p>
        {:else if !templates.length && !older.length}
          <p>{at("media_delete_confirm")}</p>
        {/if}
        {#if templates.length}<p>{at("media_delete_templates", { places: list(templates) })}</p
          >{/if}
        {#if older.length}<p data-delete-older>
            {at("media_delete_older", { places: list(older) })}
          </p>{/if}
      </div>
    </div>
    {#if failed}<p class="media-delete-failed" role="alert">{failed}</p>{/if}
  {/if}
  {#snippet footer()}
    <div class="media-delete-actions">
      <AdminButton onclick={onclose}>{at("cancel")}</AdminButton>
      <AdminButton variant="danger" disabled={busy || blockers.length > 0} onclick={remove}
        ><Trash2 size={14} />{at("media_delete")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<style>
  .media-delete {
    display: grid;
    grid-template-columns: 72px minmax(0, 1fr);
    align-items: start;
    gap: 16px;
  }
  .media-delete > span {
    aspect-ratio: 4 / 5;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 11px;
  }
  .media-delete > div {
    display: grid;
    gap: 8px;
  }
  p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }
  [data-delete-blocked] {
    color: var(--admin-text);
  }
  .media-delete-failed {
    margin-top: 12px;
    color: var(--danger-text, var(--danger));
  }
  .media-delete-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
  @media (max-width: 480px) {
    .media-delete-actions > :global(.admin-btn) {
      flex: 1 1 auto;
    }
  }
</style>
