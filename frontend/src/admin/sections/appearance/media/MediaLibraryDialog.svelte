<script lang="ts">
  import { untrack } from "svelte";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import { Ban, Check, ChevronRight, Trash2 } from "$components/ui/icons.js";
  import type { CheckoutPicture } from "$lib/admin/checkoutLayoutsApi";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { pictureGroups } from "$lib/appearance/art/groups";
  import { builtinGlassName, builtinPicture } from "$lib/appearance/art/pictures";
  import type { Translate } from "$lib/webapp/types";
  import BuilderPictureThumb from "../../../builder/BuilderPictureThumb.svelte";
  import BuilderPictureUpload from "../../../builder/BuilderPictureUpload.svelte";
  import { uploadFailure } from "../checkout/checkoutUpload";
  import { checkoutLabels } from "../checkout/checkoutLabels";
  import MediaDelete from "./MediaDelete.svelte";
  import {
    MEDIA_TABS,
    acceptOf,
    fileKind,
    fileOff,
    pictureMeta,
    pictureUses,
    tabOf,
    uploadLimits,
    uploadedNumber,
    type MediaPlace,
    type MediaTab,
  } from "./media";

  // The media library: the shop's uploaded pictures, its logo and the built-in set, in
  // the same tabs and order for every place that takes a picture. A card is chosen,
  // then «Choose» puts it in the place; what does not fit the place stays dimmed with
  // the reason.
  let {
    at,
    pictures,
    place,
    value,
    open,
    logo = "",
    onchoose,
    onclose,
  }: {
    at: Translate;
    pictures: CheckoutPictures;
    place: MediaPlace;
    /** What the place holds now: an address, `builtin:<name>` or a value of `standing`. */
    value: string;
    open: boolean;
    /** The shop's logo, offered among the uploaded pictures. */
    logo?: string;
    onchoose: (value: string) => void;
    onclose: () => void;
  } = $props();

  const labels = $derived(checkoutLabels(at));
  type Card = { value: string; label: string; off: string; uses?: number; badge?: string };

  let tab = $state<MediaTab>("uploaded");
  let pending = $state("");
  let removing = $state.raw<CheckoutPicture | null>(null);
  let busy = $state(false);
  let failed = $state("");
  $effect.pre(() => {
    if (!open) return;
    untrack(() => {
      const shown = value && !place.standing?.some((item) => item.value === value) ? value : "";
      pending = shown;
      tab = place.start ?? (shown ? tabOf(shown) : place.tabs[0] || "uploaded");
      failed = "";
      void pictures.load();
    });
  });

  const tabOff = (name: MediaTab) => (place.tabs.includes(name) ? "" : place.reasons?.[name] || "");
  const formatOff = (url: string) => {
    const kind = fileKind(url);
    return place.formats && !place.formats.includes(kind)
      ? place.formatReason || at("media_off_format", { format: kind.toUpperCase() })
      : "";
  };
  const items = $derived(pictures.items || []);
  const nameOf = (picture: CheckoutPicture) =>
    at("media_picture", { number: uploadedNumber(items, picture.url) });
  const logoCard = $derived<Card | null>(
    logo
      ? {
          value: logo,
          label: at("media_logo"),
          badge: at("media_logo_badge"),
          off: place.logo ? "" : tabOff("uploaded") || formatOff(logo),
        }
      : null
  );
  const uploaded = $derived<Card[]>(
    items.map((picture) => ({
      value: picture.url,
      label: nameOf(picture),
      off: tabOff("uploaded") || formatOff(picture.url),
      uses: pictureUses(at, labels, picture).length,
    }))
  );
  const builtin = $derived(
    pictureGroups(false, true).map(({ group, names }) => ({
      group,
      tab: (group === "pictures"
        ? "pictures"
        : group === "objects"
          ? "objects"
          : "figures") as MediaTab,
      cards: names.map((name): Card => ({
        value: builtinPicture(name),
        label: labels.setPictures[name],
        off: "",
      })),
    }))
  );
  const counts = $derived<Record<MediaTab, number>>({
    uploaded: uploaded.length + (logoCard ? 1 : 0),
    pictures: builtin.filter((part) => part.tab === "pictures").flatMap((p) => p.cards).length,
    figures: builtin.filter((part) => part.tab === "figures").flatMap((p) => p.cards).length,
    objects: builtin.filter((part) => part.tab === "objects").flatMap((p) => p.cards).length,
  });
  const chosenPicture = $derived(items.find((picture) => picture.url === pending) ?? null);
  const chosenCard = $derived(
    [logoCard, ...uploaded, ...builtin.flatMap((part) => part.cards)].find(
      (card) => card?.value === pending
    ) ?? null
  );
  const chosenOff = $derived(
    chosenCard
      ? chosenCard.off || (tabOf(pending) === "uploaded" ? "" : tabOff(tabOf(pending)))
      : ""
  );

  // A row of tabs wider than a phone scrolls; its edge says there is more.
  let strip = $state<HTMLElement | null>(null);
  let more = $state(false);
  function measure() {
    if (strip) more = strip.scrollLeft + strip.clientWidth < strip.scrollWidth - 2;
  }
  $effect(() => {
    if (!open || !strip) return;
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(strip);
    return () => observer.disconnect();
  });

  /** The logo goes into the library once and the place takes that copy (it travels with a theme). */
  async function fromLogo(): Promise<string> {
    const answer = await fetch(logo, { credentials: "same-origin" });
    if (!answer.ok) throw new Error(String(answer.status));
    const blob = await answer.blob();
    const name = logo.split("/").pop()?.split("?")[0] || "logo";
    return pictures.upload(new File([blob], name, { type: blob.type }));
  }
  async function choose(next = pending) {
    if (!next || busy) return;
    busy = true;
    failed = "";
    try {
      onchoose(!place.logo && next === logo ? await fromLogo() : next);
      onclose();
    } catch (cause) {
      failed = uploadFailure(at, cause);
    } finally {
      busy = false;
    }
  }
</script>

{#snippet card(item: Card)}
  {const pressed = $derived(item.value === pending)}
  <button
    type="button"
    class={["cb-picture-choice", "media-card", { "is-off": Boolean(item.off) }]}
    data-picture={item.value}
    data-uploaded={items.find((picture) => picture.url === item.value)?.sha256}
    aria-pressed={pressed}
    aria-disabled={item.off ? "true" : undefined}
    title={item.off || undefined}
    onclick={() => (pending = item.value)}
    ondblclick={() => !item.off && choose(item.value)}
  >
    <span class={["media-box", { "is-glass": Boolean(builtinGlassName(item.value)) }]}>
      <BuilderPictureThumb picture={item.value} />
      {#if item.badge}<span class="media-badge">{item.badge}</span>
      {:else if item.uses}<span class="media-badge"
          >{at("media_used_count", { count: item.uses })}</span
        >{/if}
      {#if item.off}<span class="media-off" aria-hidden="true"><Ban size={18} /></span>{/if}
      {#if pressed}<span class="media-mark" aria-hidden="true"><Check size={13} /></span>{/if}
    </span>
    <span class="media-name">{item.label}</span>
  </button>
{/snippet}

<Dialog
  {open}
  portal
  mobileFullscreen
  title={at("media_title")}
  description={place.within
    ? at("media_for_within", { place: place.title, within: place.within })
    : at("media_for", { place: place.title })}
  class="admin-dialog media-dialog"
  closeLabel={at("close")}
  {onclose}
>
  <div class="media-tabs-wrap" data-more={more || undefined}>
    <div class="media-tabs" role="tablist" bind:this={strip} onscroll={measure}>
      {#each MEDIA_TABS as name (name)}
        <button
          type="button"
          role="tab"
          class={["media-tab", { "is-off": Boolean(tabOff(name)) }]}
          aria-selected={tab === name}
          data-media-tab={name}
          onclick={() => (tab = name)}
          >{at(`media_tab_${name}`)}<small>{counts[name]}</small></button
        >
      {/each}
    </div>
    {#if more}<span class="media-tabs-more" aria-hidden="true"><ChevronRight size={16} /></span
      >{/if}
  </div>
  <div class="media-body">
    <div class="media-grid-wrap" role="tabpanel">
      {#if tabOff(tab)}<p class="media-note" data-media-off>{tabOff(tab)}</p>{/if}
      {#if tab === "uploaded"}
        {#if place.formats && place.formatReason && !tabOff(tab)}<p class="media-note">
            {place.formatReason}
          </p>{/if}
        <section class="media-grid" data-picture-group="uploaded">
          <BuilderPictureUpload
            {pictures}
            size="tile"
            accept={acceptOf(place)}
            refuse={(file) => fileOff(at, place, file)}
            label={at("media_upload")}
            uploadingLabel={at("checkout_layout_image_uploading")}
            failure={(cause, file) => uploadFailure(at, cause, file)}
            disabled={Boolean(tabOff("uploaded"))}
            place={() => (url) => {
              pending = url;
              tab = "uploaded";
            }}
          />
          {#if logoCard}{@render card(logoCard)}{/if}
          {#each uploaded as item (item.value)}{@render card(item)}{/each}
        </section>
        <p class="media-limits">{uploadLimits(at)}</p>
      {:else}
        {#each builtin.filter((part) => part.tab === tab) as part (part.group)}
          <section data-picture-group={part.group}>
            {#if tab === "figures"}<h5>{labels.pictureGroups[part.group]}</h5>{/if}
            <div class="media-grid">
              {#each part.cards as item (item.value)}
                {@render card({ ...item, off: tabOff(tab) })}
              {/each}
            </div>
          </section>
        {/each}
      {/if}
    </div>
    <aside class="media-info" data-media-info>
      {#if chosenCard}
        <span class={["media-big", { "is-glass": Boolean(builtinGlassName(pending)) }]}
          ><BuilderPictureThumb picture={pending} /></span
        >
        <h4>{chosenCard.label}</h4>
        {#if chosenPicture}
          {const uses = $derived(pictureUses(at, labels, chosenPicture))}
          <p class="media-meta">{pictureMeta(at, chosenPicture)}</p>
          {#if uses.length}
            <h5>{at("media_used")}</h5>
            <ul class="media-uses">
              {#each uses as use, index (index)}
                <li><span>{use.kind}</span><span>{use.name}</span></li>
              {/each}
            </ul>
          {:else}<p class="media-meta">{at("media_unused")}</p>{/if}
          <AdminButton
            variant="ghost"
            class="media-remove"
            onclick={() => (removing = chosenPicture)}
            ><Trash2 size={14} />{at("media_delete_ask")}</AdminButton
          >
        {:else if pending === logo}
          <p class="media-meta">{at(place.logo ? "media_logo_current" : "media_logo_meta")}</p>
        {:else}
          <p class="media-meta">{at("media_builtin_meta")}</p>
        {/if}
        {#if chosenOff}<p class="media-why" role="note">{chosenOff}</p>{/if}
      {:else}
        <p class="media-meta">{at("media_pick")}</p>
      {/if}
    </aside>
  </div>
  {#snippet footer()}
    <div class="media-foot">
      {#if failed}<p class="media-failed" role="alert">{failed}</p>{/if}
      <span class="media-chosen"
        >{chosenCard ? at("media_chosen", { name: chosenCard.label }) : ""}</span
      >
      {#each place.standing || [] as item (item.value)}
        <AdminButton
          data-picture={item.value}
          aria-pressed={value === item.value}
          onclick={() => {
            onchoose(item.value);
            onclose();
          }}>{item.label}</AdminButton
        >
      {/each}
      <AdminButton
        variant="primary"
        data-media-choose
        disabled={busy || !chosenCard || Boolean(chosenOff)}
        onclick={() => choose()}
        >{busy ? at("checkout_layout_image_uploading") : at("media_choose")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<MediaDelete
  {at}
  {pictures}
  picture={removing ? (items.find((item) => item.url === removing?.url) ?? removing) : null}
  name={removing ? nameOf(removing) : ""}
  onclose={() => {
    if (removing && !items.some((picture) => picture.url === removing?.url)) pending = "";
    removing = null;
  }}
/>

<style>
  :global(.dialog-card.admin-dialog.media-dialog) {
    width: min(1040px, calc(100vw - 32px));
    inline-size: min(1040px, calc(100vw - 32px));
    max-width: none;
  }
  /* The scrolled row of tabs adds nothing to the window's width: the dialog's scroll area
     takes the width of its content, and the row would push a phone's screen wider. */
  .media-tabs-wrap {
    position: relative;
    width: 0;
    min-width: 100%;
    margin: -4px 0 0;
    border-bottom: 1px solid var(--admin-border);
  }
  .media-tabs {
    display: flex;
    gap: 4px;
    overflow-x: auto;
    scrollbar-width: none;
  }
  .media-tabs::-webkit-scrollbar {
    display: none;
  }
  .media-tab {
    position: relative;
    flex: none;
    min-height: 44px;
    padding: 9px 12px;
    border: 0;
    background: transparent;
    color: var(--admin-muted);
    font: inherit;
    font-weight: 500;
    white-space: nowrap;
    cursor: pointer;
  }
  .media-tab small {
    margin-left: 6px;
    font-weight: 400;
  }
  .media-tab[aria-selected="true"] {
    color: var(--admin-text);
  }
  .media-tab[aria-selected="true"]::after {
    content: "";
    position: absolute;
    inset: auto 8px -1px;
    height: 2px;
    border-radius: 2px;
    background: var(--accent);
  }
  .media-tab.is-off {
    opacity: 0.55;
  }
  /* The tabs go on past the edge: a fade and an arrow say so. */
  .media-tabs-more {
    position: absolute;
    inset: 0 0 1px auto;
    display: grid;
    place-items: center end;
    width: 44px;
    padding-right: 2px;
    background: linear-gradient(to right, transparent, var(--admin-surface, var(--surface)) 70%);
    color: var(--admin-muted);
    pointer-events: none;
  }
  .media-body {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 280px;
    min-width: 0;
    min-height: min(520px, 60vh);
  }
  .media-grid-wrap {
    display: grid;
    align-content: start;
    gap: 14px;
    padding: 16px 16px 16px 0;
    min-width: 0;
  }
  .media-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(104px, 1fr));
    gap: 12px;
  }
  section h5,
  .media-info h5 {
    margin: 0 0 8px;
    color: var(--admin-muted);
    font-size: 12.5px;
    font-weight: 600;
  }
  .media-note,
  .media-why {
    margin: 0;
    padding: 8px 10px;
    border-radius: 9px;
    background: var(--admin-surface-2);
    color: var(--admin-muted);
    font-size: 12.5px;
    line-height: 1.45;
  }
  .media-limits {
    margin: 0;
    color: var(--admin-muted);
    font-size: 12px;
  }
  .media-card {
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
  .media-box {
    position: relative;
    display: block;
    aspect-ratio: 4 / 3;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 11px;
    background: var(--admin-surface-2);
  }
  .media-box.is-glass {
    aspect-ratio: 1;
  }
  .media-card[aria-pressed="true"] .media-box {
    border-color: var(--accent);
    box-shadow: 0 0 0 1px var(--accent);
  }
  .media-card:focus-visible {
    outline: none;
  }
  .media-card:focus-visible .media-box {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 3px;
  }
  .media-card.is-off .media-box :global(.cb-picture) {
    opacity: 0.35;
    filter: grayscale(1);
  }
  .media-card.is-off .media-name {
    color: var(--admin-muted);
  }
  .media-off {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    color: var(--admin-muted);
  }
  .media-badge {
    position: absolute;
    top: 6px;
    left: 6px;
    padding: 1px 7px;
    border-radius: 999px;
    border-radius: calc(0.5lh + 1px);
    background: rgb(0 0 0 / 62%);
    color: #fff;
    font-size: 11px;
  }
  .media-mark {
    position: absolute;
    right: 6px;
    bottom: 6px;
    display: grid;
    place-items: center;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: var(--accent);
    color: var(--accent-contrast);
  }
  /* White over the shop's bright accent is not read in the light scheme (base.css). */
  :global(.theme-variant-light) .media-mark {
    background: color-mix(in srgb, var(--accent) 50%, #000000);
    color: #ffffff;
  }
  .media-name {
    font-size: 12px;
    line-height: 1.3;
    text-align: center;
    overflow-wrap: anywhere;
  }
  .media-info {
    display: grid;
    align-content: start;
    gap: 10px;
    padding: 16px 0 16px 16px;
    border-left: 1px solid var(--admin-border);
    min-width: 0;
  }
  .media-big {
    display: block;
    aspect-ratio: 4 / 3;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--admin-surface-2);
  }
  .media-big.is-glass {
    aspect-ratio: 1;
  }
  .media-info h4 {
    margin: 0;
    font-size: 15px;
  }
  .media-meta {
    margin: 0;
    color: var(--admin-muted);
    font-size: 12.5px;
  }
  .media-uses {
    display: grid;
    gap: 6px;
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: 13px;
  }
  .media-uses li {
    display: grid;
    grid-template-columns: 96px minmax(0, 1fr);
    gap: 8px;
  }
  .media-uses li > :first-child {
    color: var(--admin-muted);
  }
  .media-info :global(.media-remove) {
    justify-self: start;
    color: var(--danger-text, var(--danger));
  }
  .media-foot {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    width: 100%;
  }
  .media-chosen {
    flex: 1 1 160px;
    color: var(--admin-muted);
    font-size: 12.5px;
  }
  .media-failed {
    flex-basis: 100%;
    margin: 0;
    color: var(--danger-text, var(--danger));
    font-size: 13px;
  }
  /* A phone: the whole screen, three in a row, what is chosen under the cards. */
  @media (max-width: 720px) {
    :global(.dialog-mobile-fullscreen .dialog-card.admin-dialog.media-dialog) {
      width: 100%;
      inline-size: 100%;
      height: 100%;
      max-height: none;
    }
    .media-body {
      grid-template-columns: minmax(0, 1fr);
    }
    .media-grid-wrap {
      padding: 12px 0;
    }
    .media-grid {
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px 8px;
    }
    .media-name {
      font-size: 11px;
    }
    .media-info {
      padding: 12px 0 0;
      border-left: 0;
      border-top: 1px solid var(--admin-border);
    }
    .media-big {
      display: none;
    }
    .media-chosen {
      flex-basis: 100%;
    }
    .media-foot > :global(.admin-btn) {
      flex: 1 1 auto;
    }
  }
</style>
