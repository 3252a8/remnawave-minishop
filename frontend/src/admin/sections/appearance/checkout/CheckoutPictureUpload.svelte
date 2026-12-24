<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { FileInput } from "$components/ui/index.js";
  import { Upload } from "$components/ui/icons.js";
  import { CHECKOUT_ASSET_ACCEPT } from "$lib/admin/checkoutLayoutsApi";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { Translate } from "$lib/webapp/types";
  import { uploadFailure } from "./checkoutUpload";

  // A picture from the computer for one place of a template.
  let {
    at,
    pictures,
    label,
    disabled = false,
    place,
  }: {
    at: Translate;
    pictures: CheckoutPictures;
    label: string;
    disabled?: boolean;
    /** Takes hold of the place the picture is for; the answer may come after it is gone. */
    place: () => (url: string) => void;
  } = $props();

  let input = $state<HTMLInputElement | null>(null);
  let busy = $state(false);
  let failed = $state("");

  async function upload(event: Event) {
    const field = event.currentTarget;
    if (!(field instanceof HTMLInputElement) || !field.files?.length || busy) return;
    const file = field.files[0];
    field.value = "";
    failed = "";
    busy = true;
    const put = place();
    try {
      put(await pictures.upload(file));
    } catch (cause) {
      failed = uploadFailure(at, cause);
    } finally {
      busy = false;
    }
  }
</script>

<div class="cb-picture-upload">
  <FileInput
    class="sr-only"
    accept={CHECKOUT_ASSET_ACCEPT}
    tabindex={-1}
    aria-hidden="true"
    bind:element={input}
    onchange={upload}
  />
  <AdminButton disabled={disabled || busy} onclick={() => input?.click()}
    ><Upload size={14} />{busy ? at("checkout_layout_image_uploading") : label}</AdminButton
  >
  {#if failed}<p class="cb-note is-error" role="alert">{failed}</p>{/if}
</div>

<style>
  .cb-picture-upload {
    position: relative;
    display: grid;
    justify-items: start;
    gap: 8px;
    margin-top: 12px;
  }
</style>
