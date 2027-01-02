import { render } from "svelte/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { arrivalState } from "$lib/webapp/arrival.svelte";
import { giftState } from "$lib/webapp/gifts.svelte";
import { giftsDemoResponse } from "$lib/webapp/mockApi/giftsDemo";
import type { Translate } from "$lib/webapp/types";
import ArrivalTold from "../arrival/ArrivalTold.svelte";
import CheckoutDelivery from "../checkout/blocks/CheckoutDelivery.svelte";

const t: Translate = (key, values = {}) => [key, ...Object.values(values)].join(":");

describe("who gave it, at the checkout", () => {
  const delivery = (view: string, emailAvailable: boolean, senderName: string) =>
    render(CheckoutDelivery, { props: { view, emailAvailable, senderName, t } }).body;

  it("is asked in every view of the block, with letters and without them, and is off", () => {
    for (const view of ["row", "tiles", "strip"])
      for (const emailAvailable of [true, false]) {
        const body = delivery(view, emailAvailable, "Anna");
        expect(body.match(/wa_gift_show_sender_as:Anna/g)).toHaveLength(1);
        const option = body.slice(body.indexOf("gift-sender"));
        expect(option).toContain('aria-checked="false"');
        expect(option).not.toContain('aria-checked="true"');
      }
    expect(giftState.showSender).toBe(false);
  });

  it("is not asked from a buyer without a name", () => {
    for (const view of ["row", "tiles", "strip"])
      expect(delivery(view, true, "")).not.toContain("wa_gift_show_sender");
  });
});

describe("who gave it, for the person with the link", () => {
  const gift = {
    status: "ready",
    tariff_title: "Premium",
    duration_days: 90,
    owned: false,
    claimed_by_me: false,
  };
  const told = (sender_name: string | null, guest: boolean) => {
    Object.assign(arrivalState, {
      current: { kind: "gift", token: "G".repeat(43), linked: true },
      loaded: true,
      gift: { ...gift, sender_name },
    });
    return render(ArrivalTold, { props: { guest, language: "en", t } }).body;
  };
  afterEach(() => Object.assign(arrivalState, { current: null, loaded: false, gift: null }));

  it("is in the headline before and after signing in, as plain text", () => {
    for (const guest of [true, false]) {
      expect(told("Anna", guest)).toContain("wa_gift_received_from:Anna");
      expect(told("<b>Anna", guest)).toContain("wa_gift_received_from:&lt;b>Anna");
    }
  });

  it("is not told about an anonymous gift", () => {
    for (const guest of [true, false]) {
      const body = told(null, guest);
      expect(body).toContain("wa_gift_received_title");
      expect(body).not.toContain("wa_gift_received_from");
    }
  });
});

describe("who gave it, in the demo", () => {
  type Answer = { gift: { sender_name: string | null } };
  const post = (path: string, body: unknown) =>
    giftsDemoResponse(path, { method: "POST", body: JSON.stringify(body) });
  const opened = (token: string) =>
    (post("/gifts/preview", { token: token.repeat(43) }) as Answer).gift.sender_name;

  beforeEach(() => void vi.stubGlobal("window", { location: { search: "" } }));
  afterEach(() => vi.unstubAllGlobals());

  it("has an anonymous gift and one with a name", () => {
    expect([opened("R"), opened("N")]).toEqual([null, "Анна"]);
  });

  it("gives a named link only to a gift bought with permission", () => {
    const bought = (choice: object) => {
      post("/payments", { gift: true, months: 1, ...choice });
      const { gifts } = giftsDemoResponse("/gifts", {}) as { gifts: { link: string }[] };
      return new URL(gifts[0].link).searchParams.get("gift")?.[0];
    };
    expect(bought({})).toBe("R");
    expect(bought({ gift_show_sender: false })).toBe("R");
    expect(bought({ gift_show_sender: true })).toBe("N");
  });
});
