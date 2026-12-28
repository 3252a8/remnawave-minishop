/**
 * How the active checkout template draws the subscription's tariff: its picture
 * or glass figure, its colour and its caption. Without a template, or for a tariff
 * it says nothing about, a picture of the set by the tariff's place in the store,
 * the same one the windows would show.
 */
import { localizedText } from "$lib/checkout/resolve.js";
import { tariffPicture } from "../../checkout/checkoutPictures.js";
import { activeCheckoutLayout } from "../../checkout/checkoutTemplate.svelte.js";
import { mergedTariffLook, shopTariffLook } from "$lib/checkout/tariffAppearance.svelte.js";

export type HomeTariffLook = {
  picture: string;
  /** #rrggbb, or empty for the theme's accent. */
  accent: string;
  label: string;
  corner: string;
};

export function homeTariffLook(
  key: string,
  order: readonly string[],
  { stage = false, lang = "" }: { stage?: boolean; lang?: string } = {}
): HomeTariffLook {
  const look = mergedTariffLook(shopTariffLook(key), activeCheckoutLayout()?.tariffs?.[key]);
  const image = look.image || look.figure || "";
  return {
    picture: tariffPicture({ key, image, figure: look.figure || "" }, order, stage),
    accent: look.accent || "",
    label: localizedText(look.label, lang),
    corner: look.corner || "",
  };
}

/** The view follows the shell's motion, and the visitor's wish for less of it. */
export function homeMotion(): "smooth" | "none" {
  if (typeof window === "undefined") return "smooth";
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  return still || document.querySelector('[data-motion="none"]') ? "none" : "smooth";
}
