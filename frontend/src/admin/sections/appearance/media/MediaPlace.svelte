<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Images, Undo2 } from "$components/ui/icons.js";
  import { getSettingsStore } from "$lib/admin/context";
  import { shownSetting } from "$lib/admin/shownSetting";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { builtinGlassName, builtinPictureName } from "$lib/appearance/art/pictures";
  import type { Translate } from "$lib/webapp/types";
  import BuilderPictureThumb from "../../../builder/BuilderPictureThumb.svelte";
  import BuilderPictureUpload from "../../../builder/BuilderPictureUpload.svelte";
  import { checkoutLabels } from "../checkout/checkoutLabels";
  import { uploadFailure } from "../checkout/checkoutUpload";
  import MediaLibraryDialog from "./MediaLibraryDialog.svelte";
  import { acceptOf, fileOff, uploadedNumber, type MediaPlace, type MediaStanding } from "./media";

  // A place of an editor that takes a picture, one line: what stands there, the media
  // library, an upload straight into the place, and the way back to what stands without
  // a picture. Every editor's picture goes through this line and the one window.
  let {
    at,
    pictures,
    place,
    value,
    reset = null,
    disabled = false,
    upload = true,
    bare = false,
    hold,
    onchange,
  }: {
    at: Translate;
    pictures: CheckoutPictures;
    place: MediaPlace;
    value: string;
    /** What a click on «back» puts here; none, no such button. */
    reset?: MediaStanding | null;
    disabled?: boolean;
    /** The upload button of the line; the window has its own. */
    upload?: boolean;
    /** Only the buttons: the line around draws what stands (an icon of the menu). */
    bare?: boolean;
    /** Takes hold of the place for an answer that may come when it is gone. */
    hold?: () => (value: string) => void;
    onchange: (value: string) => void;
  } = $props();

  const labels = $derived(checkoutLabels(at));
  let open = $state(false);
  // The shop's logo, offered in the library; the settings of the admin hold it.
  const settings = (() => {
    try {
      return getSettingsStore();
    } catch {
      return null;
    }
  })();
  const logo = $derived(settings ? String(shownSetting(settings, "WEBAPP_LOGO_URL") || "") : "");

  const standing = $derived(place.standing?.find((item) => item.value === value));
  const shown = $derived.by(() => {
    if (standing) return { label: standing.label, picture: standing.picture || "" };
    if (!value) return { label: reset?.label || at("media_none"), picture: "" };
    const name = builtinPictureName(value) || builtinGlassName(value);
    if (name) return { label: labels.setPictures[name], picture: value };
    if (value === logo) return { label: at("media_logo"), picture: value };
    const number = uploadedNumber(pictures.items || [], value);
    return {
      label: number ? at("media_picture", { number }) : at("media_picture_own"),
      picture: value,
    };
  });
</script>

<div class={["media-place", { "is-bare": bare }]} data-media-place data-value={value || undefined}>
  {#if !bare}
    <span class="media-place-thumb"
      >{#if shown.picture}<BuilderPictureThumb picture={shown.picture} />{/if}</span
    >
    <span class="media-place-name">{shown.label}</span>
  {/if}
  <div class="media-place-actions">
    <AdminButton
      size="sm"
      {disabled}
      aria-label={at("media_open_named", { place: place.title })}
      data-media-open
      onclick={() => (open = true)}><Images size={14} />{at("media_open")}</AdminButton
    >
    {#if upload && place.tabs.includes("uploaded")}
      <BuilderPictureUpload
        {pictures}
        size="sm"
        accept={acceptOf(place)}
        refuse={(file) => fileOff(at, place, file)}
        label={at("media_upload")}
        uploadingLabel={at("checkout_layout_image_uploading")}
        failure={(cause, file) => uploadFailure(at, cause, file)}
        {disabled}
        place={hold ?? (() => onchange)}
      />
    {/if}
    {#if reset && value !== reset.value}
      <AdminButton
        size="sm"
        variant="ghost"
        {disabled}
        aria-label={`${reset.label}: ${place.title}`}
        data-media-reset
        onclick={() => onchange(reset.value)}><Undo2 size={14} />{reset.label}</AdminButton
      >
    {/if}
  </div>
</div>

<MediaLibraryDialog
  {at}
  {pictures}
  {place}
  {value}
  {open}
  {logo}
  onchoose={onchange}
  onclose={() => (open = false)}
/>

<style>
  .media-place {
    display: grid;
    grid-template-columns: 64px minmax(0, 1fr);
    align-items: center;
    gap: 8px 12px;
  }
  .media-place.is-bare {
    display: block;
  }
  .media-place-thumb {
    display: block;
    grid-row: span 2;
    width: 64px;
    aspect-ratio: 4 / 3;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 9px;
    background: var(--admin-surface-2);
  }
  .media-place-name {
    font-size: 13px;
    overflow-wrap: anywhere;
  }
  .media-place-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
</style>
