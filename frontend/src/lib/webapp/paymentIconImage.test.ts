import { describe, expect, it } from "vitest";
import { isOwnPaymentIcon, paymentSettingImage } from "./paymentIconImage";

const picture = `/api/checkout-layouts/assets/${"a".repeat(64)}.webp`;
const former = `/webapp-uploaded-logo/payments/icon-${"b".repeat(32)}.png`;

describe("the picture of a payment button", () => {
  it("is one of the media library or one uploaded before it", () => {
    for (const url of [picture, former]) {
      expect(isOwnPaymentIcon(url)).toBe(true);
      expect(paymentSettingImage(url)).toBe(url);
    }
  });

  it("is never another address or a font of the same store", () => {
    for (const value of [
      "CreditCard",
      "",
      null,
      `https://example.com${picture}`,
      `${picture}?x=1`,
      picture.replace("webp", "woff2"),
      "data:text/html;base64,AAAA",
    ])
      expect(paymentSettingImage(value)).toBe("");
  });

  it("shows the provider's logo by its own word only", () => {
    const logo = "/provider-logos/stripe.png";
    expect(paymentSettingImage("provider-logo", logo)).toBe(logo);
    expect(paymentSettingImage("provider-logo", "/custom.svg")).toBe("");
  });
});
