<script lang="ts">
  import { Check, ImageOff, Trash2 } from "$components/ui/icons.js";
  import type { CheckoutPicture } from "$lib/admin/checkoutLayoutsApi";
  import { pictureGroups } from "$lib/admin/checkoutPictureGroups";
  import { builtinGlassName, builtinPicture } from "$lib/checkout/pictures";
  import CheckoutPictureThumb from "./CheckoutPictureThumb.svelte";
  import type { CheckoutLabels } from "./checkoutLabels";

  // The pictures to choose from as thumbnails by groups: what is shown without a
  // choice, the uploaded ones of the shop, which can be deleted here, and the set.
  let {
    labels,
    label,
    value,
    first = null,
    uploaded = null,
    stage = false,
    objects = false,
    disabled = false,
    onchange,
    onremove,
  }: {
    labels: CheckoutLabels;
    label: string;
    /** `builtin:<name>`, an address or the value of the first place. */
    value: string;
    first?: { value: string; label: string; picture?: string } | null;
    /** The shop's own pictures; null until they are known. */
    uploaded?: readonly CheckoutPicture[] | null;
    /** The picture stands on a lit stage: glass figures come first. */
    stage?: boolean;
    /** For a whole screen: its ring, coin, phones and gift are offered too. */
    objects?: boolean;
    disabled?: boolean;
    onchange: (value: string) => void;
    onremove: (picture: CheckoutPicture) => void;
  } = $props();

  type Place = { value: string; label: string; picture: string };
  const standing = $derived<Place[]>([
    ...(first ? [{ ...first, picture: first.picture || "" }] : []),
  ]);
  const groups = $derived(
    pictureGroups(stage, objects).map(({ group, names }) => ({
      group,
      places: names.map((name): Place => {
        const picture = builtinPicture(name);
        return { value: picture, label: labels.setPictures[name], picture };
      }),
    }))
  );
</script>

{#snippet choices(places: Place[])}
  {#each places as place (place.value)}
    {const pressed = $derived(place.value === value)}
    <button
      type="button"
      class="cb-picture-choice"
      data-picture={place.value}
      aria-pressed={pressed}
      {disabled}
      onclick={() => onchange(place.value)}
    >
      <span class={["cb-picture-box", { "is-glass": Boolean(builtinGlassName(place.picture)) }]}>
        {#if place.picture}<CheckoutPictureThumb picture={place.picture} />
        {:else}<ImageOff size={18} aria-hidden="true" />{/if}
        {#if pressed}<span class="cb-picture-mark" aria-hidden="true"><Check size={13} /></span
          >{/if}
      </span>
      <span class="cb-picture-name">{place.label}</span>
    </button>
  {/each}
{/snippet}

<div class="cb-picture-groups" role="group" aria-label={label}>
  {#if standing.length}<div class="cb-pictures">{@render choices(standing)}</div>{/if}
  {#if uploaded?.length}
    <section data-picture-group="uploaded">
      <h5>{labels.uploadedPictures}</h5>
      <div class="cb-pictures">
        {#each uploaded as picture, index (picture.url)}
          {const pressed = $derived(picture.url === value)}
          {const name = $derived(labels.uploadedPicture(index + 1))}
          <div class="cb-picture-own" data-uploaded={picture.sha256}>
            <button
              type="button"
              class="cb-picture-choice"
              data-picture={picture.url}
              aria-pressed={pressed}
              aria-label={name}
              {disabled}
              onclick={() => onchange(picture.url)}
            >
              <span class="cb-picture-box">
                <CheckoutPictureThumb picture={picture.url} />
                {#if pressed}<span class="cb-picture-mark" aria-hidden="true"
                    ><Check size={13} /></span
                  >{/if}
              </span>
            </button>
            {#if !disabled}
              <button
                type="button"
                class="cb-picture-remove"
                aria-label={labels.deleteUploaded(name)}
                title={labels.deleteUploaded(name)}
                onclick={() => onremove(picture)}><Trash2 size={15} aria-hidden="true" /></button
              >
            {/if}
          </div>
        {/each}
      </div>
    </section>
  {/if}
  {#each groups as { group, places } (group)}
    <section data-picture-group={group}>
      <h5>{labels.pictureGroups[group]}</h5>
      <div class="cb-pictures">{@render choices(places)}</div>
    </section>
  {/each}
</div>

<style>
  .cb-picture-groups {
    display: grid;
    gap: 18px;
  }
  .cb-picture-groups h5 {
    margin: 0 0 8px;
    color: var(--admin-muted);
    font-size: 12.5px;
    font-weight: 600;
  }
  .cb-pictures {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(84px, 1fr));
    gap: 10px;
  }
  .cb-picture-choice {
    display: grid;
    align-content: start;
    gap: 5px;
    min-width: 0;
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    cursor: pointer;
  }
  .cb-picture-choice:disabled {
    cursor: default;
    opacity: 0.6;
  }
  .cb-picture-box {
    position: relative;
    display: grid;
    place-items: center;
    aspect-ratio: 4 / 5;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 11px;
    background: var(--admin-surface-2);
    color: var(--admin-muted);
    transition:
      border-color 160ms ease,
      box-shadow 160ms ease;
  }
  .cb-picture-box.is-glass {
    aspect-ratio: 1;
  }
  .cb-picture-choice:hover:not(:disabled) .cb-picture-box {
    border-color: var(--admin-border-strong);
  }
  .cb-picture-choice[aria-pressed="true"] .cb-picture-box {
    border-color: var(--accent);
    box-shadow: 0 0 0 1px var(--accent);
  }
  .cb-picture-choice:focus-visible {
    outline: none;
  }
  .cb-picture-choice:focus-visible .cb-picture-box {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 3px;
  }
  .cb-picture-mark {
    position: absolute;
    right: 5px;
    bottom: 5px;
    display: grid;
    place-items: center;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: var(--accent);
    color: var(--accent-contrast);
  }
  .cb-picture-own {
    position: relative;
    display: grid;
  }
  .cb-picture-remove {
    --cb-remove-scrim: rgb(0 0 0 / 62%);
    --cb-remove-ink: #fff;
    position: absolute;
    top: 0;
    right: 0;
    display: grid;
    place-items: center;
    width: 38px;
    height: 38px;
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--cb-remove-ink);
    cursor: pointer;
  }
  /* On a plate of its own: the picture under it may be of any colour. */
  .cb-picture-remove::before {
    content: "";
    position: absolute;
    inset: 5px;
    border-radius: 8px;
    background: var(--cb-remove-scrim);
    transition: background-color 140ms ease;
  }
  .cb-picture-remove > :global(svg) {
    position: relative;
  }
  .cb-picture-remove:hover::before {
    background: var(--danger);
  }
  .cb-picture-remove:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -3px;
    border-radius: 11px;
  }
  .cb-picture-name {
    font-size: 12px;
    line-height: 1.3;
    text-align: center;
    overflow-wrap: anywhere;
  }
  /* Three in a row of the narrowest phone, each with its whole name. */
  @container cb-mid (max-width: 560px) {
    .cb-pictures {
      grid-template-columns: repeat(auto-fill, minmax(78px, 1fr));
      gap: 10px 8px;
    }
    .cb-picture-name {
      font-size: 11px;
    }
  }
</style>
