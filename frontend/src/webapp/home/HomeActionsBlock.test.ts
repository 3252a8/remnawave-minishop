import { render } from "svelte/server";
import { describe, expect, it } from "vitest";

import HomeActionsBlock from "./HomeActionsBlock.svelte";

type Props = Parameters<typeof render<typeof HomeActionsBlock>>[1] extends { props: infer P }
  ? P
  : never;

/** The words of the buttons in a theme that hides «pay». */
function buttons(active: boolean, trialCardHasPrimary = false): string[] {
  const nothing = () => {};
  const props = {
    home: {
      subscription: { active },
      depletedTopupFirst: false,
      trialCardHasPrimary,
      regularTrafficLimitVisible: () => false,
      premiumTrafficAvailable: () => false,
      premiumTrafficLimitVisible: () => false,
    },
    trafficMode: false,
    regularTrafficTopupUnlocked: false,
    premiumTrafficTopupUnlocked: false,
    openConnectLink: nothing,
    openPaymentModal: nothing,
    openRegularTopupModal: nothing,
    openPremiumTopupModal: nothing,
    primaryPayActionLabel: () => "pay",
    buttons: { layout: "icons", order: ["pay"], hidden: ["pay"] },
    t: (key: string) => key,
  } as unknown as Props;
  const html = render(HomeActionsBlock, { props }).body;
  return [...html.matchAll(/<button[^>]*>([\s\S]*?)<\/button>/g)].map(([, body]) =>
    body.replace(/<[^>]+>/g, "").trim()
  );
}

describe("«pay» hidden by a theme", () => {
  it("is gone beside a subscription, and beside the offer of a trial", () => {
    expect(buttons(true)).toEqual(["wa_install_and_configure"]);
    expect(buttons(false, true)).toEqual([]);
  });

  it("stays for a customer without one: there is no other way to buy", () => {
    expect(buttons(false)).toEqual(["pay"]);
  });
});
