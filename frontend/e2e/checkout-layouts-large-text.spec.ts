import { expect, test } from "@playwright/test";

// Phones that draw text larger than the page asks for. The Android WebView applies
// the system's setting to every font and the layout is not told: names, sums and
// tabs of every built-in template have to stay whole and inside the window.

const SCREENS: [name: string, address: string, action: string][] = [
  ["purchase", "home?mock=checkout-tariffs", "open-payment"],
  ["renewal", "home?mock=checkout-tariffs-renewal", "open-payment"],
  ["change", "home?mock=checkout-tariffs-renewal", "open-tariff-change"],
  ["addon", "devices?mock=devices", "open-device-topup"],
  ["topup", "home?mock=user-balance", "open-balance-topup"],
  ["gift", "invite?mock=checkout-tariffs-renewal", ""],
];

for (const layout of ["steps", "compact", "showcase", "poster", "prism"]) {
  for (const zoom of [130, 200]) {
    test(`${layout}: words are whole at ${zoom} %`, async ({ browser }) => {
      test.setTimeout(90_000);
      const context = await browser.newContext({
        viewport: { width: 390, height: 844 },
        hasTouch: true,
        isMobile: true,
      });
      const page = await context.newPage();
      await page.addInitScript((percent) => {
        addEventListener("DOMContentLoaded", () => {
          const style = document.createElement("style");
          style.textContent = `*{-webkit-text-size-adjust:${percent}%!important;text-size-adjust:${percent}%!important}`;
          document.head.append(style);
        });
      }, zoom);
      for (const [name, address, action] of SCREENS) {
        await page.goto(`/demo/runtime/${address}&checkout_layout=${layout}`);
        const button = action
          ? page.locator(`[data-webapp-action="${action}"]:visible`)
          : page.getByRole("button", { name: "Подарить" });
        await button.first().evaluate((node: HTMLElement) => node.click());
        const window = page.locator(".checkout");
        await expect(window.locator(".payment-submit-button")).toBeVisible();
        const faults = () =>
          window.evaluate((card) => {
            const edge = card.getBoundingClientRect();
            const found = new Set<string>();
            const texts = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
            while (texts.nextNode()) {
              const text = texts.currentNode as Text;
              const owner = text.parentElement!;
              if (owner.closest(".co-visually-hidden, [aria-hidden=true], style")) continue;
              if (getComputedStyle(owner).visibility === "hidden") continue;
              for (const word of text.data.matchAll(/[\p{L}\p{N}]{2,}/gu)) {
                const range = document.createRange();
                range.setStart(text, word.index);
                range.setEnd(text, word.index + word[0].length);
                const parts = [...range.getClientRects()].filter((part) => part.width > 1);
                if (new Set(parts.map((part) => Math.round(part.top / 4))).size > 1) {
                  found.add(`broken: ${word[0]}`);
                }
                // Neighbours of the card in front stand beyond the edge on purpose.
                if (owner.closest(".co-carousel")) continue;
                if (
                  parts.some((part) => part.right > edge.right + 1 || part.left < edge.left - 1)
                ) {
                  found.add(`cut: ${word[0]}`);
                }
              }
            }
            return [...found];
          });
        await expect.poll(faults, { message: name }).toEqual([]);
      }
      await context.close();
    });
  }
}
