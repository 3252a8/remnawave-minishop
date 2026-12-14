<script lang="ts">
  import {
    CHECKOUT_BACKDROPS,
    CHECKOUT_DENSITIES,
    CHECKOUT_WINDOWS,
    type CheckoutBackdrop,
    type CheckoutDensity,
    type CheckoutDesktopWindow,
    type CheckoutWindow,
  } from "$lib/checkout/layout";
  import type { ResolvedCheckout } from "$lib/checkout/resolve";
  import {
    desktopWindow,
    isPictured,
    offersObjectMotion,
    offersTariffPicture,
    screenDesktopWindows,
    screenFlows,
    screenHasTariff,
    type CheckoutScreenPatch,
  } from "$lib/admin/checkoutScreens";
  import { pictureGroups } from "$lib/admin/checkoutPictureGroups";
  import { builtinPicture } from "$lib/checkout/pictures";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import type { CheckoutPicture } from "$lib/admin/checkoutLayoutsApi";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutPictureChoice from "./CheckoutPictureChoice.svelte";
  import CheckoutPictureUpload from "./CheckoutPictureUpload.svelte";
  import CheckoutOptionCards from "./CheckoutOptionCards.svelte";
  import CheckoutSegmented from "./CheckoutSegmented.svelte";
  import CheckoutSettingRow from "./CheckoutSettingRow.svelte";
  import CheckoutTariffStrip from "./CheckoutTariffStrip.svelte";
  import CheckoutStepSlider from "./CheckoutStepSlider.svelte";
  import type { CheckoutLabels } from "./checkoutLabels";

  // "Window": how a screen opens on a phone and on a computer, and how it goes.
  let {
    at,
    pictures,
    labels,
    missing = false,
    values,
    looks,
    disabled = false,
    onpatch,
    place,
    ontariff,
    onremovepicture,
  }: {
    at: Translate;
    pictures: CheckoutPictures;
    /** The picture of this screen is not in the shop any more. */
    missing?: boolean;
    labels: CheckoutLabels;
    /** What the screen really has, purchase's values included. */
    values: ResolvedCheckout;
    /** The shop's tariffs as they look now. */
    looks: readonly TariffLook[];
    disabled?: boolean;
    onpatch: (patch: CheckoutScreenPatch) => void;
    /** Takes hold of this screen of this template for a change that comes later. */
    place: () => (patch: CheckoutScreenPatch) => void;
    /** Leads to the one place where the look of a tariff is set. */
    ontariff: (key: string) => void;
    onremovepicture: (picture: CheckoutPicture) => void;
  } = $props();

  // Over a picture two columns are drawn as the picture and the order: one choice of two.
  const desktop = $derived(
    values.window.desktop === "wide" ? desktopWindow(values) : values.window.desktop
  );
  const desktops = $derived(
    screenDesktopWindows(values.scenario).filter(
      (kind) => kind !== "wide" || !isPictured(values.backdrop)
    )
  );
  const flows = $derived(screenFlows(values.scenario));
  const hasTariff = $derived(screenHasTariff(values.scenario));
  /** A lit stage with an object on it instead of a picture over the whole window. */
  const stage = $derived(values.backdrop === "object");
  const tariffPictures = $derived(offersTariffPicture(values, looks));
  /** The cards have the pictures already: one of the set is seen behind them, theirs is not. */
  function setBackdrop(backdrop: CheckoutBackdrop) {
    const hidden = isPictured(backdrop) && values.picture === "tariff" && !tariffPictures;
    const [first] = pictureGroups(backdrop === "object", true);
    onpatch({
      backdrop,
      ...(hasTariff && hidden ? { picture: builtinPicture(first.names[0]) } : {}),
    });
  }
  const backdropHint = $derived.by(() => {
    if (stage) return at("checkout_layout_backdrop_object_hint");
    if (values.backdrop !== "tariff") return "";
    return hasTariff
      ? at("checkout_layout_backdrop_hint")
      : at("checkout_layout_backdrop_no_tariff");
  });
</script>

<section class="cb-card" data-section="phone">
  <h3>{at("checkout_layout_phone_window")}</h3>
  <div class="cb-card-body">
    <CheckoutOptionCards
      kind="window"
      label={at("checkout_layout_phone_window")}
      labelHidden
      value={values.window.phone}
      items={CHECKOUT_WINDOWS.map((value) => ({ value, label: labels.windows[value] }))}
      {disabled}
      onchange={(value) => onpatch({ window: { phone: value as CheckoutWindow } })}
    />
  </div>
</section>
<section class="cb-card" data-section="desktop">
  <h3>{at("checkout_layout_desktop_window")}</h3>
  <div class="cb-card-body">
    <CheckoutOptionCards
      kind="desktop"
      label={at("checkout_layout_desktop_window")}
      labelHidden
      value={desktop}
      items={desktops.map((value) => ({
        value,
        label: labels.desktopWindows[value],
      }))}
      {disabled}
      onchange={(value) => onpatch({ window: { desktop: value as CheckoutDesktopWindow } })}
    />
    {#if desktop === "wide"}
      <p class="cb-note">{at("checkout_layout_window_wide_hint")}</p>
    {:else if desktop === "split"}
      <p class="cb-note">{at("checkout_layout_window_split_hint")}</p>
    {/if}
  </div>
</section>
<section class="cb-card cb-rows" data-section="window">
  {#if flows.length > 1}
    <CheckoutSettingRow label={at("checkout_layout_flow")}>
      <CheckoutSegmented
        label={at("checkout_layout_flow")}
        labelHidden
        value={values.flow}
        items={flows.map((value) => ({ value, label: labels.flows[value] }))}
        {disabled}
        onchange={(value) => onpatch({ flow: value === "steps" ? "steps" : "single" })}
      />
    </CheckoutSettingRow>
  {/if}
  <CheckoutSettingRow label={at("checkout_layout_backdrop")} hint={backdropHint}>
    <CheckoutSegmented
      label={at("checkout_layout_backdrop")}
      labelHidden
      value={values.backdrop}
      items={CHECKOUT_BACKDROPS.map((value) => ({ value, label: labels.backdrops[value] }))}
      {disabled}
      onchange={(value) => setBackdrop(value as CheckoutBackdrop)}
    />
  </CheckoutSettingRow>
  {#if values.backdrop === "picture" || stage}
    {#if hasTariff && values.picture === "tariff"}
      <CheckoutTariffStrip {at} {labels} {looks} onopen={ontariff} />
    {/if}
    <CheckoutSettingRow
      label={at(stage ? "checkout_layout_screen_object" : "checkout_layout_screen_picture")}
      wide
    >
      <CheckoutPictureChoice
        {labels}
        label={at("checkout_layout_screen_picture")}
        value={values.picture}
        first={hasTariff && (tariffPictures || values.picture === "tariff")
          ? {
              value: "tariff",
              label: at("checkout_layout_picture_of_tariff"),
              picture: looks[0]?.picture,
            }
          : null}
        uploaded={pictures.items}
        onremove={onremovepicture}
        {stage}
        objects
        {disabled}
        onchange={(picture) => onpatch({ picture })}
      />
      {#if missing}
        <p class="cb-note cb-picture-note" data-picture-missing>
          {at("checkout_layout_picture_missing")}. {at("checkout_layout_picture_missing_hint")}
        </p>
      {/if}
      <CheckoutPictureUpload
        {at}
        {pictures}
        label={at("checkout_layout_picture_upload_own")}
        {disabled}
        place={() => {
          const put = place();
          return (picture) => put({ picture });
        }}
      />
    </CheckoutSettingRow>
  {/if}
  {#if offersObjectMotion(values)}
    <CheckoutSettingRow
      label={at("checkout_layout_object_motion")}
      checked={values.surface.object_motion === "float"}
      {disabled}
      onchange={(value) => onpatch({ surface: { object_motion: value ? "float" : "still" } })}
    />
  {/if}
  <CheckoutSettingRow label={at("checkout_layout_density")}>
    <CheckoutStepSlider
      label={at("checkout_layout_density")}
      value={values.density}
      items={CHECKOUT_DENSITIES.map((value) => ({ value, label: labels.densities[value] }))}
      {disabled}
      onchange={(value) => onpatch({ density: value as CheckoutDensity })}
    />
  </CheckoutSettingRow>
</section>

<style>
  .cb-note.cb-picture-note {
    margin-top: 12px;
    color: var(--warning-text, var(--admin-text));
  }
</style>
