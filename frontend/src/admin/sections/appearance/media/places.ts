/**
 * The places of the purchase templates and «Tariffs» that take a picture, as the media
 * library's window is asked for them (`media.ts`).
 */
import type { Translate } from "$lib/webapp/types";
import type { MediaPlace, MediaStanding } from "./media";

/** A tariff's own picture: uploaded or of the set; a figure where the window is a stage. */
export function tariffPicturePlace(
  at: Translate,
  tariff: string,
  none: MediaStanding,
  stage = false
): MediaPlace {
  return {
    title: at("media_place_tariff", { tariff }),
    tabs: ["uploaded", "pictures", "figures"],
    reasons: { objects: at("media_off_objects") },
    standing: [none],
    start: stage ? "figures" : undefined,
  };
}

/** A screen of a template: its picture, or the object a whole screen stands for. */
export function screenPicturePlace(
  at: Translate,
  title: string,
  standing: readonly MediaStanding[],
  stage = false
): MediaPlace {
  return {
    title,
    tabs: ["uploaded", "pictures", "figures", "objects"],
    standing,
    start: stage ? "figures" : undefined,
  };
}

/** «Tariffs»: the picture of a tariff's look, for every template. */
export function tariffLookPlace(at: Translate, none: MediaStanding): MediaPlace {
  return {
    title: at("media_place_tariff_look"),
    tabs: ["uploaded", "pictures"],
    reasons: {
      figures: at("media_off_tariff_figure"),
      objects: at("media_off_objects"),
    },
    standing: [none],
  };
}

/** «Tariffs»: the glass figure of a tariff on a stage. */
export function tariffFigurePlace(at: Translate, none: MediaStanding): MediaPlace {
  const only = at("media_off_figure_only");
  return {
    title: at("media_place_tariff_figure"),
    tabs: ["figures"],
    reasons: { uploaded: only, pictures: only, objects: only },
    standing: [none],
    start: "figures",
  };
}
