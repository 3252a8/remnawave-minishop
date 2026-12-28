<script lang="ts">
  import { AdminButton, AdminSettingCard } from "$components/patterns/admin/index.js";
  import { ColorInput, Input } from "$components/ui/index.js";
  import { Palette, RotateCcw } from "$components/ui/icons.js";
  import type { TariffAppearance } from "$lib/checkout/tariffAppearance.svelte";
  import { builtinGlassName } from "$lib/appearance/art/pictures";
  import { CHECKOUT_LABEL_LIMIT, cornerMark } from "$lib/admin/checkoutLayoutEditor";
  import { createCheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { getAdminApi } from "$lib/admin/context";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutLanguageFields from "../appearance/checkout/CheckoutLanguageFields.svelte";
  import { checkoutLabels } from "../appearance/checkout/checkoutLabels";
  import MediaPlace from "../appearance/media/MediaPlace.svelte";
  import { tariffFigurePlace, tariffLookPlace } from "../appearance/media/places";

  // «Look» of a tariff: its colour, picture, glass figure, label and corner, on the
  // controls of the template editor; the picture and the figure through the media
  // library, uploads included. A template's own looks win over these.
  let {
    at,
    value,
    disabled = false,
    onchange,
  }: {
    at: Translate;
    value: TariffAppearance | null;
    disabled?: boolean;
    onchange: (value: TariffAppearance | null) => void;
  } = $props();

  const labels = $derived(checkoutLabels(at));
  const look = $derived(value || {});
  const pictures = createCheckoutPictures(getAdminApi());
  $effect(() => void pictures.load());
  const auto = $derived({ value: "", label: labels.tariffPictures.auto });

  function put<K extends keyof TariffAppearance>(field: K, next: TariffAppearance[K] | undefined) {
    const changed: TariffAppearance = { ...look };
    if (
      next === undefined ||
      next === "" ||
      (typeof next === "object" && !Object.keys(next).length)
    )
      delete changed[field];
    else changed[field] = next;
    onchange(Object.keys(changed).length ? changed : null);
  }
</script>

<AdminSettingCard title={at("tariff_look_accent")} description={at("tariff_look_accent_hint")}>
  <div class="tariff-look-control">
    {#if look.accent}
      <ColorInput
        value={look.accent}
        ariaLabel={at("tariff_look_accent")}
        translate={at}
        {disabled}
        oninput={(event) => put("accent", event.currentTarget.value)}
      />
      <AdminButton
        variant="ghost"
        size="icon"
        {disabled}
        aria-label={at("checkout_layout_tariff_accent_reset")}
        title={at("checkout_layout_tariff_accent_reset")}
        onclick={() => put("accent", undefined)}><RotateCcw size={16} /></AdminButton
      >
    {:else}
      <AdminButton {disabled} onclick={() => put("accent", "#19e68c")}
        ><Palette size={14} />{at("checkout_layout_tariff_accent_set")}</AdminButton
      >
    {/if}
  </div>
</AdminSettingCard>
<AdminSettingCard
  title={at("tariff_look_picture")}
  description={at("tariff_look_picture_hint")}
  class="tariff-look-picture"
>
  <MediaPlace
    {at}
    {pictures}
    place={tariffLookPlace(at, auto)}
    value={look.picture || ""}
    reset={auto}
    {disabled}
    onchange={(picture) => put("picture", picture || undefined)}
  />
</AdminSettingCard>
<AdminSettingCard
  title={at("tariff_look_figure")}
  description={at("tariff_look_figure_hint")}
  class="tariff-look-figure"
>
  <MediaPlace
    {at}
    {pictures}
    place={tariffFigurePlace(at, auto)}
    value={look.figure ? `builtin:${look.figure}` : ""}
    reset={auto}
    {disabled}
    onchange={(figure) => put("figure", builtinGlassName(figure) || undefined)}
  />
</AdminSettingCard>
<AdminSettingCard
  title={at("checkout_layout_tariff_label")}
  description={at("tariff_look_label_hint")}
>
  <CheckoutLanguageFields
    {at}
    name={at("checkout_layout_tariff_label")}
    value={look.label}
    limit={CHECKOUT_LABEL_LIMIT}
    placeholder={at("checkout_layout_tariff_label_placeholder")}
    {disabled}
    onchange={(label) => put("label", label)}
  />
</AdminSettingCard>
<AdminSettingCard
  title={at("checkout_layout_tariff_corner")}
  description={at("checkout_layout_tariff_corner_hint")}
>
  <Input
    controlSize="md"
    value={look.corner || ""}
    maxlength={4}
    placeholder={at("checkout_layout_tariff_corner_placeholder")}
    aria-label={at("checkout_layout_tariff_corner")}
    {disabled}
    oninput={(event) => {
      const corner = cornerMark(event.currentTarget.value);
      event.currentTarget.value = corner;
      put("corner", corner);
    }}
  />
</AdminSettingCard>

<style>
  .tariff-look-control {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
</style>
