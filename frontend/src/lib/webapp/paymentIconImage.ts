const marks = new Set(["/provider-logos/stripe.png", "/provider-logos/yookassa.png"]);

export function providerMark(value: unknown): string {
  return typeof value === "string" && marks.has(value) ? value : "";
}

export function paymentSettingImage(value: unknown, provider?: unknown): string {
  if (typeof value !== "string") return "";
  if (value === "provider-logo") return providerMark(provider);
  if (
    /^\/webapp-uploaded-logo\/payments\/icon-[0-9a-f]{32}\.(png|svg)$/.test(value) ||
    marks.has(value)
  )
    return value;
  if (
    value.startsWith("data:image/png;base64,") &&
    (import.meta.env.DEV || location.pathname.startsWith("/demo/runtime/"))
  )
    return value;
  return "";
}
