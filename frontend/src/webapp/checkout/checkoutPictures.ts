/** Which picture a window shows behind its blocks. */
import type { CheckoutBackdrop } from "$lib/checkout/layout.js";
import { automaticPicture } from "$lib/appearance/art/pictures.js";
import type { ResolvedCheckout } from "$lib/checkout/resolve.js";
import type { CheckoutTariffOption } from "./checkoutTariffs.js";

type Pictured = Pick<CheckoutTariffOption, "key" | "image"> &
  Partial<Pick<CheckoutTariffOption, "figure">>;

/**
 * A tariff's own picture, or one of the set by the tariff's place in the store,
 * so that a tariff looks the same on every screen. `order` lists the keys of the
 * store's tariffs; one that is not there (no longer sold) goes after the last. A
 * `stage` takes glass figures.
 */
export function tariffPicture(
  tariff: Pictured | null | undefined,
  order: readonly string[] = [],
  stage = false
): string {
  const own = stage ? tariff?.figure || tariff?.image : tariff?.image;
  if (own) return own;
  const place = tariff ? order.indexOf(tariff.key) : 0;
  return automaticPicture(place < 0 ? order.length : place, stage);
}

const isPictured = (backdrop: CheckoutBackdrop | undefined) =>
  backdrop === "picture" || backdrop === "object";

/**
 * The tariffs with the pictures they have behind a window, on cards and rows too:
 * a tariff looks the same in every view and on every screen of a template that
 * draws pictures behind any of them. Elsewhere one without its own keeps its letter.
 */
export function picturedTariffs<T extends Pictured>(
  tariffs: readonly T[],
  order: readonly string[],
  { backdrop, layout }: Pick<ResolvedCheckout, "backdrop" | "layout">
): T[] {
  const drawn = [
    backdrop,
    layout.backdrop,
    ...Object.values(layout.scenarios).map((screen) => screen?.backdrop),
  ].find(isPictured);
  return tariffs.map((tariff) =>
    drawn && (!tariff.image || (drawn === "object" && tariff.figure))
      ? { ...tariff, image: tariffPicture(tariff, order, drawn === "object") }
      : tariff
  );
}

/** "02" of a counter. */
export function twoDigits(value: number): string {
  return String(value).padStart(2, "0");
}
