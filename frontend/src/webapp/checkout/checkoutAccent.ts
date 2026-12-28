/**
 * The one colour of a window: its cards, the light behind it, the chosen tiles and the
 * button. A tariff's own colour comes first, then the colour of the picture it is seen
 * with, then the one the print of the window is made for. Without any of them the
 * theme's accent is left.
 */
import type { TariffCardFact } from "$lib/checkout/layout.js";
import { pictureAccent, type CheckoutTone } from "$lib/appearance/art/pictures.js";
import type { ResolvedCheckout } from "$lib/checkout/resolve.js";
import { visibleAccent, type CheckoutTariffOption } from "./checkoutTariffs.js";

type Coloured = Pick<CheckoutTariffOption, "accent" | "image">;
type Look = Pick<ResolvedCheckout, "backdrop" | "picture" | "surface" | "blocks">;

/** The same as `--co-hue` of the palettes in checkout-surface.css. */
const PALETTE_ACCENT: Partial<Record<ResolvedCheckout["surface"]["palette"], string>> = {
  paper: "#7fb2ff",
  studio: "#8d7bff",
};

export function paletteAccent({ surface }: Pick<ResolvedCheckout, "surface">): string {
  return PALETTE_ACCENT[surface.palette] || "";
}

const CARD_FACTS: readonly TariffCardFact[] = ["description", "traffic", "devices", "from_price"];

/** What a tariff shows of itself on a screen. */
export const shownOnCards = (block: { show?: readonly TariffCardFact[] }) =>
  block.show || CARD_FACTS;

/** The customer sees the pictures of the tariffs: on the cards or behind the window. */
function picturesSeen({ backdrop, picture, blocks }: Look): boolean {
  if ((backdrop === "object" || backdrop === "picture") && picture === "tariff") return true;
  const tariffs = blocks.find((block) => block.type === "tariffs");
  return Boolean(tariffs && tariffs.view !== "tabs" && shownOnCards(tariffs).includes("image"));
}

/** A picture that stands for the whole screen behind the window. */
function screenAccent({ backdrop, picture }: Look, tone: CheckoutTone): string {
  if (backdrop !== "object" && backdrop !== "picture") return "";
  return picture === "tariff" ? "" : pictureAccent(picture, tone);
}

/** The tariffs with the colours they are drawn in. */
export function colouredTariffs<T extends Coloured>(
  tariffs: readonly T[],
  look: Look,
  tone: CheckoutTone
): T[] {
  const seen = picturesSeen(look);
  const common = screenAccent(look, tone) || paletteAccent(look);
  return tariffs.map((tariff) => ({
    ...tariff,
    accent:
      visibleAccent(tariff.accent, tone) || (seen && pictureAccent(tariff.image, tone)) || common,
  }));
}
