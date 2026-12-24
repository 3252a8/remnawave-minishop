/** Attributes of a templated window's card: the styles and themes read a screen's look from them. */
import type { CheckoutWindow } from "$lib/checkout/layout.js";
import type { CheckoutDevice, ResolvedCheckout } from "$lib/checkout/resolve.js";

export function checkoutCardAttributes(
  resolved: ResolvedCheckout,
  device: CheckoutDevice
): Record<string, string | undefined> {
  return {
    "data-window": checkoutDialogVariant(resolved, device),
    "data-backdrop": resolved.backdrop,
    "data-flow": resolved.flow,
    "data-density": resolved.density,
    "data-motion": resolved.motion,
    "data-scenario": resolved.scenario,
    "data-layout": resolved.layout.key,
    "data-title-size": resolved.typography.title,
    "data-price-size": resolved.typography.price,
    "data-align": resolved.typography.card_align,
    "data-haptics": resolved.haptics,
    "data-corners": resolved.surface.corners,
    "data-edges": resolved.surface.edges,
    "data-palette": resolved.surface.palette,
    "data-lead": resolved.surface.lead,
    "data-tiles": resolved.surface.tiles,
    "data-title-font": resolved.typography.title_font,
  };
}

/**
 * The plain dialog of a screen (a confirmation, a classic top-up). Two columns
 * are drawn by the checkout window alone, so `wide` and `split` are centred ones here.
 */
export function checkoutDialogVariant(
  resolved: Pick<ResolvedCheckout, "window">,
  device: CheckoutDevice
): CheckoutWindow {
  const kind = resolved.window[device];
  return kind === "wide" || kind === "split" ? "center" : kind;
}
