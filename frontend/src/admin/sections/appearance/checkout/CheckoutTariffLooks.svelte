<script lang="ts">
  import { AdminBadge, AdminButton, AdminEmptyState } from "$components/patterns/admin/index.js";
  import { ColorInput, FileInput, Input } from "$components/ui/index.js";
  import {
    ChevronDown,
    ImageOff,
    Images,
    Palette,
    RotateCcw,
    Upload,
  } from "$components/ui/icons.js";
  import type { CheckoutTariffAppearance } from "$lib/checkout/layout";
  import { CHECKOUT_ASSET_ACCEPT, type CheckoutPicture } from "$lib/admin/checkoutLayoutsApi";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import {
    CHECKOUT_LABEL_LIMIT,
    cornerMark,
    isTariffLookError,
    tariffLookKey,
  } from "$lib/admin/checkoutLayoutEditor";
  import type { Translate } from "$lib/webapp/types";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import { uploadFailure } from "./checkoutUpload";
  import CheckoutLanguageFields from "./CheckoutLanguageFields.svelte";
  import CheckoutPictureChoice from "./CheckoutPictureChoice.svelte";
  import CheckoutSettingRow from "./CheckoutSettingRow.svelte";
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
    onremove,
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
    onremove: (picture: CheckoutPicture) => void;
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
  // The set of a tariff unfolds under its picture; one of it is there from the start.
  let picking = $state("");
  let busyKey = $state("");
  let failed = $state<{ key: string; message: string } | null>(null);
  const inputs: Record<string, HTMLInputElement | null> = $state({});

  async function upload(key: string, event: Event) {
    const field = event.currentTarget;
    if (!(field instanceof HTMLInputElement) || !field.files?.length || busyKey) return;
    const file = field.files[0];
    field.value = "";
    failed = null;
    busyKey = key;
    // The answer may come when another template is open: it is for this one.
    const put = place(key);
    try {
      put({ image: await pictures.upload(file) });
    } catch (cause) {
      failed = { key, message: uploadFailure(at, cause) };
    } finally {
      busyKey = "";
    }
  }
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
          <CheckoutSettingRow
            label={at("checkout_layout_picture")}
            hint={missing
              ? at("checkout_layout_picture_missing_hint")
              : tariffPictureLabel(labels, shown[index])}
          >
            <FileInput
              class="sr-only"
              accept={CHECKOUT_ASSET_ACCEPT}
              tabindex={-1}
              aria-hidden="true"
              bind:element={() => inputs[tariff.key] ?? null, (node) => (inputs[tariff.key] = node)}
              onchange={(event) => upload(tariff.key, event)}
            />
            <div class="cb-look-control">
              <AdminButton
                disabled={disabled || Boolean(busyKey)}
                aria-label={at(
                  look.image
                    ? "checkout_layout_image_replace_named"
                    : "checkout_layout_image_upload_named",
                  { tariff: tariff.name }
                )}
                onclick={() => inputs[tariff.key]?.click()}
                ><Upload size={14} />{busyKey === tariff.key
                  ? at("checkout_layout_image_uploading")
                  : look.image
                    ? at("checkout_layout_image_replace")
                    : at("checkout_layout_image_upload")}</AdminButton
              >
              {#if look.image}
                <AdminButton
                  size="icon"
                  variant="ghost"
                  {disabled}
                  aria-label={at("checkout_layout_image_remove_named", { tariff: tariff.name })}
                  title={at("checkout_layout_image_remove")}
                  onclick={() => onchange(tariff.key, { image: undefined })}
                  ><ImageOff size={16} /></AdminButton
                >
              {/if}
            </div>
            <AdminButton
              class="cb-look-set"
              variant="ghost"
              {disabled}
              aria-expanded={picking === tariff.key}
              aria-label={at("checkout_layout_picture_from_set_named", { tariff: tariff.name })}
              onclick={() => (picking = picking === tariff.key ? "" : tariff.key)}
              ><Images size={14} />{at("checkout_layout_picture_from_set")}</AdminButton
            >
            {#if failed?.key === tariff.key}<p class="cb-note is-error" role="alert">
                {failed.message}
              </p>{/if}
          </CheckoutSettingRow>
          {#if picking === tariff.key}
            <div class="cb-look-pictures">
              <CheckoutPictureChoice
                {labels}
                label={at("checkout_layout_picture_set_named", { tariff: tariff.name })}
                value={look.image || ""}
                first={{
                  value: "",
                  label: shown[index].automatic
                    ? labels.tariffPictures.auto
                    : labels.tariffPictures.none,
                  picture: shown[index].automatic,
                }}
                {stage}
                uploaded={pictures.items}
                {disabled}
                {onremove}
                onchange={(image) => onchange(tariff.key, { image: image || undefined })}
              />
            </div>
          {/if}
          <CheckoutSettingRow label={at("checkout_layout_tariff_accent")}>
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
          </CheckoutSettingRow>
          <CheckoutSettingRow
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
          </CheckoutSettingRow>
          <CheckoutSettingRow label={at("checkout_layout_tariff_label")} wide>
            <CheckoutLanguageFields
              {at}
              name={at("checkout_layout_tariff_label_named", { tariff: tariff.name })}
              value={look.label}
              limit={CHECKOUT_LABEL_LIMIT}
              placeholder={at("checkout_layout_tariff_label_placeholder")}
              {disabled}
              onchange={(label) => onchange(tariff.key, { label })}
            />
          </CheckoutSettingRow>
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
  .cb-look-pictures {
    padding: 14px 20px 16px;
  }
  .cb-look-body :global(.cb-look-set) {
    justify-self: stretch;
    margin-top: 8px;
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
