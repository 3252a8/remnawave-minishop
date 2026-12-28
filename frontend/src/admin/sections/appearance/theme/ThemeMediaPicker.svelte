<script lang="ts">
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { Translate } from "$lib/webapp/types";
  import MediaPlace from "../media/MediaPlace.svelte";
  import type { MediaPlace as Place } from "../media/media";

  // A picture of a place of the theme through the media library: the background of a
  // scheme, the hero, a frame of the hero, a block. Each takes the built-in pictures and glass
  // figures too, drawn in the tone of the scheme (`themeArt.ts`).
  let {
    at,
    label,
    value,
    none,
    nonePicture = "",
    pictures,
    kind = "background",
    onchange,
  }: {
    at: Translate;
    label: string;
    /** The address chosen, "" for none. */
    value: string;
    /** What «none» means here: «as the dark one», «no picture». */
    none: string;
    /** The picture that stands there with «none», where there is one. */
    nonePicture?: string;
    pictures: CheckoutPictures;
    /**
     * The background of a scheme, the hero's picture, one of its frames, a block's picture;
     * `figure`: a glass one of the background, an object of the screens too; `stage`: the
     * same on the stage of «Devices».
     */
    kind?: "background" | "hero" | "frame" | "block" | "figure" | "stage";
    onchange: (url: string) => void;
  } = $props();

  const place = $derived<Place>({
    title: at(`media_place_${kind}`, { place: label }),
    ...(kind === "figure" || kind === "stage"
      ? {
          tabs: ["figures", "objects"],
          reasons: { uploaded: at("media_off_glass_only"), pictures: at("media_off_glass_only") },
        }
      : {
          tabs: ["uploaded", "pictures", "figures"],
          reasons: { objects: at("media_off_objects") },
        }),
    standing: [{ value: "", label: none, picture: nonePicture }],
  });
</script>

<div class="theme-media" data-media-picker>
  <MediaPlace {at} {pictures} {place} {value} reset={{ value: "", label: none }} {onchange} />
</div>
