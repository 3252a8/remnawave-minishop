import { builtinCheckoutLayout } from "$lib/checkout/builtins";
import type { CheckoutLayout } from "$lib/checkout/layout";
import { automaticPicture } from "$lib/appearance/art/pictures";
import { describe, expect, it } from "vitest";

import { uploadedPictures, withoutPictures } from "./checkoutPictureFields";
import { tariffLooks } from "./checkoutTariffLooks";

const url = (digit: string) => `/api/checkout-layouts/assets/${digit.repeat(64)}.webp`;
const layout: CheckoutLayout = {
  ...builtinCheckoutLayout("poster")!,
  key: "mine",
  picture: url("a"),
  tariffs: {
    start: { image: url("a") },
    plus: { image: url("a"), accent: "#112233" },
    max: { image: "builtin:wave" },
  },
  scenarios: {
    renewal: { picture: url("a"), motion: "none" },
    addon: { picture: url("a") },
    gift: { picture: url("b") },
  },
};

describe("uploaded pictures of a template", () => {
  it("are found in every place, the set is not among them", () => {
    expect([...uploadedPictures(layout)]).toEqual([url("a"), url("b")]);
  });

  // The server does the same to the stored template (`without_pictures`).
  it("leave every place at once", () => {
    const left = withoutPictures(layout, new Set([url("a")]));
    expect(left.picture).toBeUndefined();
    expect(left.tariffs).toEqual({ plus: { accent: "#112233" }, max: { image: "builtin:wave" } });
    expect(left.scenarios).toEqual({ renewal: { motion: "none" }, gift: { picture: url("b") } });
    expect(withoutPictures(left, new Set([url("a")]))).toBe(left);
  });

  it("give their place to the automatic one when the shop lost them", () => {
    const tariff = { key: "plus", legacyKeys: [], name: "Plus" };
    const [look] = tariffLooks(layout, [tariff], ["plus"], "renewal", new Set([url("a")]));
    expect(look).toMatchObject({ picture: automaticPicture(0), chosen: true, missing: true });
  });
});
