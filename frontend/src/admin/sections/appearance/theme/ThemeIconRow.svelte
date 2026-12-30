<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Undo2 } from "$components/ui/icons.js";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { glassView } from "$lib/appearance/art/glass";
  import { builtinGlassName } from "$lib/appearance/art/pictures";
  import type { NavIconName } from "$lib/webapp/navItems";
  import type { Translate } from "$lib/webapp/types";
  import NavIcon from "../../../../webapp/nav/NavIcon.svelte";
  import MediaPlace from "../media/MediaPlace.svelte";
  import type { MediaPlace as Place } from "../media/media";

  // An item of the menu and its icon, one line: the icon as the menu draws it and the
  // name, then the media library and back to the core's icon. A picture of the library
  // (SVG, PNG or WebP: a mask needs a clear ground) is filled with the item's colour or
  // stands in its own; a glass figure or an object of the screens always in its own.
  let {
    at,
    name,
    icon,
    value,
    coloured,
    pictures,
    onchange,
  }: {
    at: Translate;
    name: string;
    /** The core's own icon of the item. */
    icon: NavIconName;
    /** The address of the picture chosen, "" for the core's icon. */
    value: string;
    /** The pictures of the library stand in their own colours. */
    coloured: boolean;
    pictures: CheckoutPictures;
    onchange: (url: string) => void;
  } = $props();

  const ICON_FORMATS = ["svg", "png", "webp"] as const;
  const place = $derived<Place>({
    title: at("media_place_icon", { item: name }),
    tabs: ["uploaded", "figures", "objects"],
    reasons: { pictures: at("media_off_icon_pictures") },
    formats: ICON_FORMATS,
    formatReason: at("media_off_icon"),
    standing: [{ value: "", label: at("theme_builder_icon_set_reset") }],
  });
  const glass = $derived(builtinGlassName(value));
  /** The file drawn in its own colours, "" for one the item's colour fills. */
  const picture = $derived(
    glass ? glassView(glass, { tone: "dark" }).small : coloured ? value : ""
  );
  function choose(url: string) {
    onchange(url);
  }
</script>

<div class="cb-row theme-icon-row" data-icon-row={value ? "own" : "core"}>
  <span class="theme-icon" data-icon>
    {#if picture}
      <img src={picture} alt="" />
    {:else if value}
      <!-- The menu fills the picture with the item's colour, so does the row. -->
      <i style:--theme-icon={`url("${value}")`}></i>
    {:else}
      <NavIcon name={icon} size={22} />
    {/if}
  </span>
  <strong>{name}</strong>
  {#if value}
    <AdminButton
      size="sm"
      variant="ghost"
      aria-label={`${at("theme_builder_icon_set_reset")}: ${name}`}
      data-icon-reset
      onclick={() => choose("")}
      ><Undo2 size={14} />{at("theme_builder_icon_set_reset")}</AdminButton
    >
  {/if}
  <div class="theme-icon-actions">
    <MediaPlace {at} {pictures} {place} {value} bare onchange={choose} />
  </div>
</div>

<style>
  .theme-icon-row {
    display: grid;
    /* A refused file has its reason under the buttons: the name keeps its room. */
    grid-template-columns: 36px minmax(120px, 1fr) auto minmax(0, auto);
    align-items: center;
    gap: 8px 12px;
    min-height: 54px;
    padding: 8px 20px;
  }
  .theme-icon-row > strong {
    min-width: 0;
    font-size: 14px;
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .theme-icon {
    display: grid;
    width: 36px;
    height: 36px;
    place-items: center;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    background: var(--admin-bg);
    color: var(--admin-text);
  }
  .theme-icon i {
    width: 22px;
    height: 22px;
    background: currentcolor;
    mask: var(--theme-icon) center / contain no-repeat;
  }
  .theme-icon img {
    width: 28px;
    height: 28px;
    object-fit: contain;
  }
  .theme-icon-actions {
    grid-column: 4;
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
    min-width: 0;
  }
  /* A narrow column: the ways to a picture go under the name, the way back stays by it. */
  @container cb-mid (max-width: 540px) {
    .theme-icon-row {
      padding-inline: 16px;
    }
    .theme-icon-actions {
      grid-column: 1 / -1;
      justify-content: flex-start;
    }
  }
</style>
