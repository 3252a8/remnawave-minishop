<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Images } from "$components/ui/icons.js";
  import { createCheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { getAdminApi } from "$lib/admin/context";
  import type { AdminSettingField } from "$lib/admin/settingsSections";
  import {
    isOwnPaymentIcon,
    paymentSettingImage,
    providerMark,
  } from "$lib/webapp/paymentIconImage";
  import MediaLibraryDialog from "../appearance/media/MediaLibraryDialog.svelte";
  import { paymentIconPlace } from "../appearance/media/places";
  import IconPickerDialog from "./IconPickerDialog.svelte";
  import { paymentIconButton } from "./paymentWords";
  import { getSettingsPage } from "./settingsPage.svelte";

  // The icon of a setting: one of the set; for a payment button also the provider's logo
  // or a picture of the media library, whose window opens over this one.
  let {
    field,
    iconValue,
  }: {
    field: AdminSettingField;
    iconValue: (field: AdminSettingField) => string;
  } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  const pictures = createCheckoutPictures(getAdminApi());
  let library = $state(false);

  const value = $derived(iconValue(field));
  const payment = $derived(field.key.endsWith("_WEBAPP_ICON"));
  const mark = $derived(providerMark(field.provider_logo_url));
  const place = $derived(
    paymentIconPlace(at, paymentIconButton(tools, field, page.language) || tools.label(field))
  );
  const logo = $derived(String(tools.effective("WEBAPP_LOGO_URL") || ""));

  // A picture deleted from the library leaves the unsaved choices too: the server knows
  // only the saved ones and lets it go.
  $effect(() =>
    pictures.onremoved((picture) => {
      for (const [key, change] of Object.entries(tools.store.settingsDirty)) {
        const own = tools.field(key);
        if (own && key.endsWith("_WEBAPP_ICON") && change?.value === picture.url) tools.undo(own);
      }
    })
  );

  const close = () => page.pickIcon(null);
  function select(name: string): void {
    tools.set(field, name);
    close();
  }
</script>

{#snippet images()}
  <div class="payment-images">
    {#if mark}
      <AdminButton aria-pressed={value === "provider-logo"} onclick={() => select("provider-logo")}
        ><img src={mark} alt="" width="18" height="18" />{at("payment_icon_provider")}</AdminButton
      >
    {/if}
    <AdminButton
      aria-pressed={isOwnPaymentIcon(value)}
      data-payment-icon-library
      onclick={() => (library = true)}><Images size={16} />{at("payment_icon_custom")}</AdminButton
    >
  </div>
{/snippet}

<IconPickerDialog
  currentImage={paymentSettingImage(value, field.provider_logo_url)}
  images={payment ? images : undefined}
  {at}
  open
  description={tools.label(field)}
  currentIconName={value}
  currentIconLabel={page.iconLabel(field)}
  isDefault={!String(tools.value(field) || "").trim()}
  onClose={close}
  onUseDefault={() => tools.set(field, "")}
  onSelect={select}
/>
{#if payment}
  <MediaLibraryDialog
    {at}
    {pictures}
    {place}
    value={isOwnPaymentIcon(value) ? value : ""}
    open={library}
    {logo}
    onchoose={select}
    onclose={() => (library = false)}
  />
{/if}

<style>
  .payment-images {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  img {
    object-fit: contain;
  }
</style>
