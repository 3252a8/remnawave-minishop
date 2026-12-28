<script lang="ts">
  import {
    CHECKOUT_BACKDROPS,
    CHECKOUT_LEADS,
    type CheckoutBackdrop,
    type CheckoutLead,
  } from "$lib/checkout/layout";
  import type { ResolvedCheckout } from "$lib/checkout/resolve";
  import {
    isPictured,
    offersObjectMotion,
    offersTariffPicture,
    screenHasTariff,
    type CheckoutScreenPatch,
  } from "$lib/admin/checkoutScreens";
  import { hasLead } from "$lib/admin/checkoutLayoutEditorBlocks";
  import { pictureGroups } from "$lib/appearance/art/groups";
  import { builtinPicture } from "$lib/appearance/art/pictures";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import MediaPlace from "../media/MediaPlace.svelte";
  import { screenPicturePlace } from "../media/places";
  import CheckoutTariffStrip from "./CheckoutTariffStrip.svelte";
  import type { CheckoutLabels } from "./checkoutLabels";

  // «Background and staging»: the light or picture behind a screen's window and how the
  // name and the numbers stand on it. They are the template's alone: colours, fonts and
  // corners of the window come from the theme (or the special style).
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
  } = $props();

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

<section class="cb-card cb-rows" data-section="staging">
  <BuilderSettingRow label={at("checkout_layout_backdrop")} hint={backdropHint}>
    <BuilderSegmented
      label={at("checkout_layout_backdrop")}
      labelHidden
      value={values.backdrop}
      items={CHECKOUT_BACKDROPS.map((value) => ({ value, label: labels.backdrops[value] }))}
      {disabled}
      onchange={(value) => setBackdrop(value as CheckoutBackdrop)}
    />
  </BuilderSettingRow>
  {#if values.backdrop === "picture" || stage}
    {#if hasTariff && values.picture === "tariff"}
      <CheckoutTariffStrip {at} {labels} {looks} onopen={ontariff} />
    {/if}
    <BuilderSettingRow
      label={at(stage ? "checkout_layout_screen_object" : "checkout_layout_screen_picture")}
      wide
    >
      {const ofTariff = $derived(
        hasTariff && (tariffPictures || values.picture === "tariff")
          ? [
              {
                value: "tariff",
                label: at("checkout_layout_picture_of_tariff"),
                picture: looks[0]?.picture,
              },
            ]
          : []
      )}
      <MediaPlace
        {at}
        {pictures}
        place={screenPicturePlace(
          at,
          at(stage ? "checkout_layout_screen_object" : "checkout_layout_screen_picture"),
          ofTariff,
          stage
        )}
        value={values.picture}
        reset={ofTariff[0] ?? null}
        {disabled}
        hold={() => {
          const put = place();
          return (picture) => put({ picture });
        }}
        onchange={(picture) => onpatch({ picture })}
      />
      {#if missing}
        <p class="cb-note cb-picture-note" data-picture-missing>
          {at("checkout_layout_picture_missing")}. {at("checkout_layout_picture_missing_hint")}
        </p>
      {/if}
    </BuilderSettingRow>
  {/if}
  {#if offersObjectMotion(values)}
    <BuilderSettingRow
      label={at("checkout_layout_object_motion")}
      checked={values.surface.object_motion === "float"}
      {disabled}
      onchange={(value) => onpatch({ surface: { object_motion: value ? "float" : "still" } })}
    />
  {/if}
  {#if hasLead(values.blocks, values.scenario)}
    <BuilderSettingRow label={at("checkout_layout_lead")}>
      <BuilderSegmented
        label={at("checkout_layout_lead")}
        labelHidden
        value={values.surface.lead}
        items={CHECKOUT_LEADS.map((value) => ({ value, label: labels.leads[value] }))}
        {disabled}
        onchange={(value) => onpatch({ surface: { lead: value as CheckoutLead } })}
      />
    </BuilderSettingRow>
  {/if}
</section>

<style>
  .cb-note.cb-picture-note {
    margin-top: 12px;
    color: var(--warning-text, var(--admin-text));
  }
</style>
