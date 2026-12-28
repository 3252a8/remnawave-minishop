<script lang="ts">
  import { AdminBadge, AdminButton, AdminEmptyState } from "$components/patterns/admin/index.js";
  import { ColorInput, Input } from "$components/ui/index.js";
  import { ChevronDown, Palette, RotateCcw } from "$components/ui/icons.js";
  import type { CheckoutTariffAppearance } from "$lib/checkout/layout";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import {
    CHECKOUT_LABEL_LIMIT,
    cornerMark,
    isTariffLookError,
    tariffLookKey,
  } from "$lib/admin/checkoutLayoutEditor";
  import type { Translate } from "$lib/webapp/types";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import CheckoutLanguageFields from "./CheckoutLanguageFields.svelte";
  import MediaPlace from "../media/MediaPlace.svelte";
  import { tariffPicturePlace } from "../media/places";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import CheckoutTariffThumb from "./CheckoutTariffThumb.svelte";
  import { tariffPictureLabel, type CheckoutLabels, type TariffRow } from "./checkoutLabels";

  // Each tariff of the shop with its picture, colour and words; one is open at a time.
  const PALETTE = ["#19e68c", "#5aa9ff", "#b18cff", "#f5a524", "#ff6b8b", "#2dd4bf"];

  let {
    at,
    pictures,
    labels,
    tariffs,
    looks,
    shown,
    chosen = $bindable(),
    stage = false,
    loading = false,
    failedToLoad = false,
    disabled = false,
    errorPath = "",
    onchange,
    place,
    onretry,
  }: {
    at: Translate;
    pictures: CheckoutPictures;
    labels: CheckoutLabels;
    tariffs: TariffRow[];
    looks: Record<string, CheckoutTariffAppearance>;
    /** The same tariffs as the customer meets them. */
    shown: readonly TariffLook[];
    /** The open tariff: the first one until the owner opens another or closes it. */
    chosen: string | null | undefined;
    /** Some screen of the template shows its tariffs on a lit stage. */
    stage?: boolean;
    loading?: boolean;
    /** The tariffs of the shop did not come. */
    failedToLoad?: boolean;
    disabled?: boolean;
    errorPath?: string;
    onchange: (key: string, patch: Partial<CheckoutTariffAppearance>) => void;
    /** Takes hold of a tariff of this template for a change that comes later. */
    place: (key: string) => (patch: Partial<CheckoutTariffAppearance>) => void;
    onretry?: () => void;
  } = $props();

  const lookOf = (tariff: TariffRow) =>
    looks[tariffLookKey(looks, tariff.key, tariff.legacyKeys)] || {};
  const refused = $derived(
    tariffs.find((tariff) => isTariffLookError(errorPath, [tariff.key, ...tariff.legacyKeys]))?.key
  );
  // The first one is open from the start: it shows what can be set.
  const open = $derived(chosen === undefined ? (refused ?? tariffs[0]?.key) : chosen);
  $effect(() => {
    if (refused) chosen = refused;
  });
</script>

<div class="cb-looks">
  {#if !tariffs.length && failedToLoad && !loading}
    <div class="cb-looks-failed" role="alert">
      <p class="cb-note">{at("checkout_layout_tariffs_failed")}</p>
      {#if onretry}<AdminButton onclick={onretry}
          ><RotateCcw size={14} />{at("checkout_layout_retry")}</AdminButton
        >{/if}
    </div>
  {:else if !tariffs.length}
    <AdminEmptyState title={loading ? at("loading") : at("checkout_layout_tariffs_empty")} />
  {/if}
  {#each tariffs as tariff, index (tariff.key)}
    {const look = $derived(lookOf(tariff))}
    {const missing = $derived(shown[index].missing)}
    {const opened = $derived(open === tariff.key)}
    <article
      class={["cb-look", { "is-open": opened, "has-error": refused === tariff.key }]}
      data-tariff={tariff.key}
    >
      <h4>
        <button
          type="button"
          class="cb-look-head"
          aria-expanded={opened}
          onclick={() => (chosen = opened ? null : tariff.key)}
        >
          <CheckoutTariffThumb look={shown[index]} />
          <span class="cb-look-copy">
            <strong>{tariff.name}</strong>
            <small class={{ "is-missing": missing }} data-picture-missing={missing || undefined}
              >{missing ? at("checkout_layout_picture_missing") : tariff.meta}</small
            >
          </span>
          {#if tariff.linkOnly}
            <AdminBadge>{at("checkout_layout_tariff_link_only")}</AdminBadge>
          {/if}
          <ChevronDown size={17} aria-hidden="true" />
        </button>
      </h4>
      {#if opened}
        <div class="cb-look-body cb-rows">
          <BuilderSettingRow
            label={at("checkout_layout_picture")}
            hint={missing
              ? at("checkout_layout_picture_missing_hint")
              : tariffPictureLabel(labels, shown[index])}
          >
            {const none = $derived({
              value: "",
              label: shown[index].automatic
                ? labels.tariffPictures.auto
                : labels.tariffPictures.none,
              picture: shown[index].automatic,
            })}
            <MediaPlace
              {at}
              {pictures}
              place={tariffPicturePlace(at, tariff.name, none, stage)}
              value={look.image || ""}
              reset={none}
              {disabled}
              hold={() => {
                const put = place(tariff.key);
                return (image) => put({ image: image || undefined });
              }}
              onchange={(image) => onchange(tariff.key, { image: image || undefined })}
            />
          </BuilderSettingRow>
          <BuilderSettingRow label={at("checkout_layout_tariff_accent")}>
            <div class="cb-look-control">
              {#if look.accent}
                <ColorInput
                  value={look.accent}
                  ariaLabel={at("checkout_layout_tariff_accent_named", { tariff: tariff.name })}
                  translate={at}
                  {disabled}
                  oninput={(event) => onchange(tariff.key, { accent: event.currentTarget.value })}
                />
                <AdminButton
                  variant="ghost"
                  size="icon"
                  {disabled}
                  aria-label={at("checkout_layout_tariff_accent_reset_named", {
                    tariff: tariff.name,
                  })}
                  title={at("checkout_layout_tariff_accent_reset")}
                  onclick={() => onchange(tariff.key, { accent: undefined })}
                  ><RotateCcw size={16} /></AdminButton
                >
              {:else}
                <AdminButton
                  {disabled}
                  aria-label={at("checkout_layout_tariff_accent_named", { tariff: tariff.name })}
                  onclick={() => onchange(tariff.key, { accent: PALETTE[index % PALETTE.length] })}
                  ><Palette size={14} />{at("checkout_layout_tariff_accent_set")}</AdminButton
                >
              {/if}
            </div>
          </BuilderSettingRow>
          <BuilderSettingRow
            label={at("checkout_layout_tariff_corner")}
            hint={at("checkout_layout_tariff_corner_hint")}
          >
            <Input
              controlSize="md"
              value={look.corner || ""}
              maxlength={4}
              placeholder={at("checkout_layout_tariff_corner_placeholder")}
              aria-label={at("checkout_layout_tariff_corner_named", { tariff: tariff.name })}
              {disabled}
              oninput={(event) => {
                const corner = cornerMark(event.currentTarget.value);
                event.currentTarget.value = corner;
                onchange(tariff.key, { corner });
              }}
            />
          </BuilderSettingRow>
          <BuilderSettingRow label={at("checkout_layout_tariff_label")} wide>
            <CheckoutLanguageFields
              {at}
              name={at("checkout_layout_tariff_label_named", { tariff: tariff.name })}
              value={look.label}
              limit={CHECKOUT_LABEL_LIMIT}
              placeholder={at("checkout_layout_tariff_label_placeholder")}
              {disabled}
              onchange={(label) => onchange(tariff.key, { label })}
            />
          </BuilderSettingRow>
        </div>
      {/if}
    </article>
  {/each}
</div>

<style>
  .cb-looks-failed {
    display: grid;
    justify-items: start;
    gap: 12px;
    padding: 16px 20px;
    border-top: 1px solid var(--admin-border);
  }
  .cb-looks {
    min-width: 0;
  }
  .cb-look {
    /* Anchors the hidden file input: positioned outside the scrolled content it
       made the whole editor dialog scrollable and pushed its header away. */
    position: relative;
    border-top: 1px solid var(--admin-border);
  }
  .cb-look.has-error {
    box-shadow: inset 3px 0 0 var(--danger);
  }
  .cb-look:last-child:not(.is-open) .cb-look-head {
    border-radius: 0 0 15px 15px;
  }
  .cb-look h4 {
    margin: 0;
  }
  .cb-look-head {
    display: grid;
    grid-template-columns: 44px minmax(0, 1fr) auto 18px;
    align-items: center;
    gap: 14px;
    width: 100%;
    min-height: 64px;
    padding: 9px 20px;
    border: 0;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
    transition: background-color 140ms ease;
  }
  .cb-look-head:hover {
    background: color-mix(in srgb, var(--admin-surface-2) 60%, transparent);
  }
  .cb-look-head:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -2px;
  }
  .cb-look-head > :global(svg) {
    grid-column: -2;
    color: var(--admin-muted);
    transition: transform 160ms ease;
  }
  .is-open .cb-look-head > :global(svg) {
    transform: rotate(180deg);
  }
  .cb-look-copy {
    display: grid;
    gap: 1px;
    min-width: 0;
  }
  .cb-look-copy strong {
    font-size: 14px;
    font-weight: 600;
  }
  .cb-look-copy small {
    color: var(--admin-muted);
    font-size: 12.5px;
    font-weight: 400;
  }
  .cb-look-copy small.is-missing {
    color: var(--warning-text, var(--admin-text));
  }
  .cb-look-body {
    border-top: 1px solid var(--admin-border);
    background: var(--admin-bg);
  }
  .cb-look:last-child .cb-look-body {
    border-radius: 0 0 15px 15px;
  }
  .cb-look-control {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }
  .cb-look-control > :global(:first-child) {
    flex: 1;
    min-width: 0;
  }
  @container cb-mid (max-width: 560px) {
    .cb-look-head {
      padding-inline: 16px;
    }
    /* A finger needs more than the field's own 38 pixels. */
    .cb-look-control :global(.ui-color-trigger) {
      min-height: 44px;
    }
  }
</style>
