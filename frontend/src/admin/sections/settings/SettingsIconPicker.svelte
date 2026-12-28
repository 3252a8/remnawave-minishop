<script lang="ts">
  import * as UiIcons from "$components/ui/icons.js";
  import { paymentSettingImage, providerMark } from "$lib/webapp/paymentIconImage";
  import type { AdminSettingField } from "$lib/admin/settingsSections";
  import IconPickerDialog from "./IconPickerDialog.svelte";
  import PaymentIconFiles from "./PaymentIconFiles.svelte";
  import { getSettingsPage } from "./settingsPage.svelte";

  let {
    field = null,
    search = $bindable(""),
    iconValue,
  }: {
    field?: AdminSettingField | null;
    search?: string;
    iconValue: (field: AdminSettingField | null) => string;
  } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  const names = Object.keys(UiIcons)
    .filter((name) => /^[A-Z]/.test(name))
    .sort((a, b) => a.localeCompare(b));
  const options = $derived(
    names.filter((name) => name.toLowerCase().includes(search.trim().toLowerCase()))
  );
  function close(): void {
    page.pickIcon(null);
    search = "";
  }
  function select(name: string): void {
    if (field) tools.set(field, name);
    close();
  }
</script>

{#snippet paymentImages()}{#if field}<PaymentIconFiles
      {at}
      logo={providerMark(field.provider_logo_url)}
      onselect={select}
    />{/if}{/snippet}

<IconPickerDialog
  currentImage={paymentSettingImage(iconValue(field), field?.provider_logo_url)}
  images={field?.key?.endsWith("_WEBAPP_ICON") ? paymentImages : undefined}
  {at}
  open={Boolean(field)}
  description={field ? tools.label(field) : ""}
  bind:search
  {options}
  currentIconName={iconValue(field)}
  currentIconLabel={field ? page.iconLabel(field) : ""}
  isDefault={field ? !String(tools.value(field) || "").trim() : true}
  iconComponent={page.icon}
  onClose={close}
  onUseDefault={() => field && tools.set(field, "")}
  onSelect={select}
/>
