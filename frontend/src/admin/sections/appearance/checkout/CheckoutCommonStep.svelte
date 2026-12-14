<script lang="ts">
  import { Textarea } from "$components/ui/index.js";
  import type { CheckoutLayout, CheckoutTariffAppearance } from "$lib/checkout/layout";
  import { CHECKOUT_NAME_LIMIT } from "$lib/admin/checkoutLayoutEditor";
  import type { CheckoutPicture } from "$lib/admin/checkoutLayoutsApi";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import type { CheckoutStoreSettings } from "$lib/admin/checkoutStoreSettings.svelte";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutLanguageFields from "./CheckoutLanguageFields.svelte";
  import CheckoutSettingRow from "./CheckoutSettingRow.svelte";
  import CheckoutTariffLooks from "./CheckoutTariffLooks.svelte";
  import type { CheckoutLabels, TariffRow } from "./checkoutLabels";

  // What every screen of a template shares: its name, the picture and colour of each
  // tariff and the subscription description.
  let {
    at,
    pictures,
    labels,
    layout,
    store = null,
    tariffs,
    shownLooks,
    openTariff = $bindable(),
    tariffsLoading = false,
    tariffsFailed = false,
    classic = false,
    readOnly = false,
    nameMissing = false,
    descriptionHidden = false,
    errorPath = "",
    errorSection = null,
    onname,
    ontariff,
    tariffPlace,
    onretry,
    onremovepicture,
  }: {
    at: Translate;
    pictures: CheckoutPictures;
    labels: CheckoutLabels;
    layout: CheckoutLayout;
    /** The description is a store setting, so a built-in template changes it too. */
    store?: CheckoutStoreSettings | null;
    tariffs: TariffRow[];
    shownLooks: readonly TariffLook[];
    openTariff: string | null | undefined;
    tariffsLoading?: boolean;
    tariffsFailed?: boolean;
    classic?: boolean;
    readOnly?: boolean;
    nameMissing?: boolean;
    /** No screen of this template shows the description. */
    descriptionHidden?: boolean;
    errorPath?: string;
    errorSection?: "name" | "looks" | null;
    onname: (name: CheckoutLayout["name"]) => void;
    ontariff: (key: string, patch: Partial<CheckoutTariffAppearance>) => void;
    /** A tariff of this very template, for a picture that is still on its way. */
    tariffPlace: (key: string) => (patch: Partial<CheckoutTariffAppearance>) => void;
    onretry?: () => void;
    onremovepicture: (picture: CheckoutPicture) => void;
  } = $props();

  const LANGUAGES = ["ru", "en"] as const;
  const stage = $derived(
    [layout, ...Object.values(layout.scenarios)].some((screen) => screen.backdrop === "object")
  );
  const descriptionNote = $derived.by(() => {
    if (!store?.descriptionEnabled) return at("checkout_layout_description_off_hint");
    return descriptionHidden ? at("checkout_layout_description_hidden_here") : "";
  });
</script>

{#if !readOnly}
  <section
    class="cb-card"
    data-section="name"
    class:has-error={errorSection === "name" || nameMissing}
  >
    <h3>{at("checkout_layout_name")}</h3>
    <div class="cb-card-body">
      <CheckoutLanguageFields
        {at}
        name={at("checkout_layout_name")}
        value={layout.name}
        limit={CHECKOUT_NAME_LIMIT}
        onchange={(name) => onname(name || {})}
      />
      {#if nameMissing}<p class="cb-note is-error" role="alert">
          {at("checkout_layout_name_required")}
        </p>{/if}
    </div>
  </section>
{/if}
{#if !classic}
  <section class="cb-card" data-section="looks" class:has-error={errorSection === "looks"}>
    <h3>{at("checkout_layout_section_looks")}</h3>
    <CheckoutTariffLooks
      {at}
      {pictures}
      {labels}
      {tariffs}
      loading={tariffsLoading}
      failedToLoad={tariffsFailed}
      looks={layout.tariffs}
      shown={shownLooks}
      bind:chosen={openTariff}
      {stage}
      disabled={readOnly}
      {errorPath}
      onchange={ontariff}
      place={tariffPlace}
      {onretry}
      onremove={onremovepicture}
    />
  </section>
{/if}
{#if store}
  <section class="cb-card" data-section="description">
    <h3>{at("checkout_layout_block_description")}</h3>
    <div class="cb-rows">
      <CheckoutSettingRow
        label={at("checkout_layout_description_show")}
        hint={classic
          ? at("checkout_layout_description_hint_classic")
          : at("checkout_layout_description_hint")}
        checked={store.descriptionEnabled}
        disabled={!store.ready || store.saving}
        onchange={(value) => store.setDescriptionEnabled(value)}
      />
      <CheckoutSettingRow label={at("checkout_layout_description_text")} wide>
        <div class="cb-description">
          {#each LANGUAGES as language (language)}
            <label>
              <span>{at(language === "ru" ? "banners_ru" : "banners_en")}</span>
              <Textarea
                rows={4}
                value={store.descriptionText(language)}
                disabled={!store.ready || !store.descriptionEnabled}
                ariaLabel={at(`settings_field_subscription_purchase_description_${language}_label`)}
                oninput={(event) => store.setDescriptionText(language, event.currentTarget.value)}
              />
            </label>
          {/each}
        </div>
        {#if descriptionNote}<p class="cb-note" data-description-note>{descriptionNote}</p>{/if}
      </CheckoutSettingRow>
    </div>
  </section>
{/if}

<style>
  .cb-description {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }
  .cb-description label {
    display: grid;
    gap: 6px;
    min-width: 0;
  }
  .cb-description span {
    color: var(--admin-muted);
    font-size: 12.5px;
  }
  .cb-description + .cb-note {
    margin-top: 10px;
  }
  @container cb-mid (max-width: 560px) {
    .cb-description {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
