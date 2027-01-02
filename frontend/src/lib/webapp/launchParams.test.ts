import { describe, expect, it } from "vitest";

import { referralStartParam } from "./launchParams.js";

const TOKEN = "F".repeat(43);

describe("referral start parameter", () => {
  it.each(["page_family", "page_devices", "devices", "gifts", "ext_sample__view", "/family"])(
    "does not take the link to a screen %s for an invitation",
    (value) => {
      expect(referralStartParam(value)).toBe("");
    }
  );

  it("keeps secrets of gifts and shared access out of the attribution", () => {
    expect(referralStartParam(`family_${TOKEN}`)).toBe("");
    expect(referralStartParam(`gift_${TOKEN}`)).toBe("");
  });

  it("keeps the codes a shop already has with the word family", () => {
    for (const code of ["family", "family_sale", `family_${TOKEN}F`])
      expect(referralStartParam(code)).toBe(code);
  });
});
