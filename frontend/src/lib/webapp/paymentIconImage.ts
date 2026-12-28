const marks = new Set(["/provider-logos/stripe.png", "/provider-logos/yookassa.png"]);
// A picture of the media library, or one uploaded before the icons moved there.
const OWN =
  /^(?:\/api\/checkout-layouts\/assets\/[0-9a-f]{64}\.(?:png|jpg|webp|svg)|\/webapp-uploaded-logo\/payments\/icon-[0-9a-f]{32}\.(?:png|svg))$/;
// The demo keeps its uploads as the files themselves.
const DEMO = /^data:image\/(?:png|jpeg|webp|svg\+xml);base64,/;

export function providerMark(value: unknown): string {
  return typeof value === "string" && marks.has(value) ? value : "";
}

/** The shop's own picture of a payment button, not an icon's name or the provider's logo. */
export function isOwnPaymentIcon(value: unknown): value is string {
  if (typeof value !== "string") return false;
  return (
    OWN.test(value) ||
    (DEMO.test(value) && (import.meta.env.DEV || location.pathname.startsWith("/demo/runtime/")))
  );
}

export function paymentSettingImage(value: unknown, provider?: unknown): string {
  if (value === "provider-logo") return providerMark(provider);
  return isOwnPaymentIcon(value) ? value : providerMark(value);
}
