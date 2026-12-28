<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Input, Textarea } from "$components/ui/index.js";
  import type { CheckoutLayout, CheckoutTariffAppearance } from "$lib/checkout/layout";
  import { CHECKOUT_NAME_LIMIT, nameIn, oneName } from "$lib/admin/checkoutLayoutEditor";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import type { CheckoutStoreSettings } from "$lib/admin/checkoutStoreSettings.svelte";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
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
    language = "ru",
    nameMissing = false,
    descriptionHidden = false,
    errorPath = "",
    errorSection = null,
    onname,
    ontariff,
    tariffPlace,
    onretry,
    moveLooks = null,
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
    /** The admin's language: the template's name is kept under it. */
    language?: string;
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
    /**
     * The template keeps looks of its own tariffs, over the tariffs' own: offers to move
     * them to «Tariffs» or to keep them here. Null: nothing to offer.
     */
    moveLooks?: { busy: boolean; onmove: () => void; onkeep: () => void } | null;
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

<section
  class={["cb-card", { "has-error": errorSection === "name" || nameMissing }]}
  data-section="name"
>
  <h3>{at("checkout_layout_name")}</h3>
  <div class="cb-card-body">
    <Input
      controlSize="md"
      value={nameIn(layout.name, language)}
      maxlength={CHECKOUT_NAME_LIMIT}
      aria-label={at("checkout_layout_name")}
      oninput={(event) => onname(oneName(event.currentTarget.value, language))}
    />
    {#if nameMissing}<p class="cb-note is-error" role="alert">
        {at("checkout_layout_name_required")}
      </p>{/if}
  </div>
</section>
{#if !classic}
  <section class={["cb-card", { "has-error": errorSection === "looks" }]} data-section="looks">
    <h3>{at("checkout_layout_section_looks")}</h3>
    {#if moveLooks}
      <div class="cb-looks-move" role="status" data-move-looks>
        <span>{at("checkout_layout_looks_move_note")}</span>
        <span class="cb-looks-move-actions">
          <AdminButton disabled={moveLooks.busy} onclick={moveLooks.onmove}
            >{at("checkout_layout_looks_move")}</AdminButton
          >
          <AdminButton variant="ghost" disabled={moveLooks.busy} onclick={moveLooks.onkeep}
            >{at("checkout_layout_looks_keep")}</AdminButton
          >
        </span>
      </div>
    {/if}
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
      {errorPath}
      onchange={ontariff}
      place={tariffPlace}
      {onretry}
    />
  </section>
{/if}
{#if store}
  <section class="cb-card" data-section="description">
    <h3>{at("checkout_layout_block_description")}</h3>
    <div class="cb-rows">
      <BuilderSettingRow
        settingKey={store.keys.enabled}
        label={at("checkout_layout_description_show")}
        hint={classic
          ? at("checkout_layout_description_hint_classic")
          : at("checkout_layout_description_hint")}
        checked={store.descriptionEnabled}
        disabled={!store.ready || store.saving}
        onchange={(value) => store.setDescriptionEnabled(value)}
      />
      <BuilderSettingRow label={at("checkout_layout_description_text")} wide>
        <div class="cb-description">
          {#each LANGUAGES as language (language)}
            <label data-settings-anchor={`settings-field:${store.keys.text[language]}`}>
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
      </BuilderSettingRow>
    </div>
  </section>
{/if}

<style>
  .cb-looks-move {
    display: grid;
    gap: 10px;
    margin: 0 0 14px;
    padding: 12px 14px;
    border: 1px solid var(--admin-border-strong);
    border-radius: 10px;
    color: var(--admin-muted);
    font-size: 13px;
  }
  .cb-looks-move-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  /* A finger's room on a phone, as the editor's other buttons. */
  .cb-looks-move-actions :global(.admin-btn) {
    min-height: 44px;
  }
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
