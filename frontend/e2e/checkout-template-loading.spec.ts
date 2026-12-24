import { expect, test, type Page } from "@playwright/test";

// The windows of checkout templates are a chunk of their own. A shop that sells in
// the classic windows never asks for it; a shop with a template has it before
// anybody opens a purchase, and a purchase opened too early waits instead of
// showing the classic window first.

const CHUNK = /\.checkoutWindows\.[\w-]+\.js/;
const CHUNK_ROUTE = "**/*.checkoutWindows.*.js";

type Screen = { address: string; action: string };
const SCREENS: Record<string, Screen> = {
  purchase: { address: "home?mock=checkout-tariffs", action: "open-payment" },
  change: { address: "home?mock=checkout-tariffs-renewal", action: "open-tariff-change" },
  addon: { address: "devices?mock=devices", action: "open-device-topup" },
  topup: { address: "home?mock=user-balance", action: "open-balance-topup" },
};

test.use({ viewport: { width: 390, height: 844 }, actionTimeout: 15_000 });

function chunkRequests(page: Page): string[] {
  const requests: string[] = [];
  page.on("request", (request) => {
    if (CHUNK.test(request.url())) requests.push(request.url());
  });
  return requests;
}

/** Writes down every kind of dialog card that is drawn, in order, however short. */
async function watchCards(page: Page): Promise<() => Promise<string[]>> {
  await page.addInitScript(() => {
    const cards: string[] = [];
    Object.assign(window, { checkoutCards: cards });
    new MutationObserver(() => {
      for (const card of document.querySelectorAll(".dialog-card")) {
        const kind = card.classList.contains("checkout") ? "template" : "classic";
        const text = (card.textContent || "").trim() ? kind : "empty";
        if (cards.at(-1) !== text) cards.push(text);
      }
    }).observe(document, { childList: true, subtree: true, attributes: true });
  });
  return () =>
    page.evaluate(() => (window as unknown as { checkoutCards: string[] }).checkoutCards);
}

async function press(page: Page, screen: Screen): Promise<void> {
  const button = page.locator(`[data-webapp-action="${screen.action}"]:visible`).first();
  await button.waitFor();
  await button.evaluate((node: HTMLElement) => node.click());
}

for (const layout of ["", "&checkout_layout=classic"]) {
  test(`a shop without a template never downloads one${layout && " (classic)"}`, async ({
    page,
  }) => {
    const requests = chunkRequests(page);
    await page.goto(`/demo/runtime/${SCREENS.purchase.address}${layout}`);
    await press(page, SCREENS.purchase);
    await expect(page.locator(".dialog-card.webapp-payment-dialog")).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(requests).toEqual([]);
    await expect(page.locator(".checkout, #checkout-template-styles")).toHaveCount(0);
  });
}

test("a shop with a template has its windows before a purchase is opened", async ({ page }) => {
  const requests = chunkRequests(page);
  const cards = await watchCards(page);
  await page.goto(`/demo/runtime/${SCREENS.purchase.address}&checkout_layout=poster`);
  await expect(page.locator("#checkout-template-styles")).toBeAttached();
  expect(requests).toHaveLength(1);
  // The app's sheet and the theme's keep the last word over the template's styles.
  expect(
    await page.evaluate(() => {
      const styles = document.getElementById("checkout-template-styles")!;
      return [...document.querySelectorAll("link[rel=stylesheet]")].every(
        (link) => styles.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING
      );
    })
  ).toBe(true);
  for (let opening = 0; opening < 2; opening += 1) {
    await press(page, SCREENS.purchase);
    await expect(page.locator(".checkout .payment-submit-button")).toBeVisible();
    await page
      .locator(".checkout .dialog-close-button, .checkout [aria-label='Закрыть']")
      .first()
      .click();
    await expect(page.locator(".dialog-card")).toHaveCount(0);
  }
  expect(await cards()).toEqual(["template"]);
  expect(requests).toHaveLength(1);
});

for (const [name, screen] of Object.entries(SCREENS)) {
  test(`${name}: opened before its code is there, it waits and never shows classic`, async ({
    page,
  }) => {
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route(CHUNK_ROUTE, async (route) => {
      await held;
      await route.continue();
    });
    const cards = await watchCards(page);
    await page.goto(`/demo/runtime/${screen.address}&checkout_layout=steps`);
    await press(page, screen);
    // The page says that it heard the press.
    const waiting = page.locator(".checkout-waiting");
    await expect(waiting).toHaveCSS("opacity", "1");
    await page.waitForTimeout(600);
    expect(await cards()).toEqual([]);
    release();
    await expect(page.locator(".checkout").first()).toBeVisible();
    await expect(waiting).toHaveCount(0);
    expect(await cards()).toEqual(["template"]);
  });

  test(`${name}: opens classic when the code cannot be loaded`, async ({ page }) => {
    const requests = chunkRequests(page);
    await page.route(CHUNK_ROUTE, (route) => route.fulfill({ status: 404, body: "gone" }));
    await page.goto(`/demo/runtime/${screen.address}&checkout_layout=steps`);
    await press(page, screen);
    const window = page.locator(".dialog-card");
    await expect(window).toBeVisible();
    await expect(window).not.toHaveClass(/(^|\s)checkout(\s|$)/);
    await expect(window.getByRole("button").first()).toBeVisible();
    expect(requests).toHaveLength(2);
  });
}

for (const [layout, files] of [
  ["classic", 0],
  ["showcase", 0],
  ["poster", 1],
] as const) {
  test(`${layout}: the serif font is ${files ? "downloaded once and used" : "not downloaded"}`, async ({
    page,
  }) => {
    const fonts: string[] = [];
    page.on("request", (request) => {
      if (request.url().endsWith("/fonts/Spectral.woff2")) fonts.push(request.url());
    });
    await page.goto(`/demo/runtime/${SCREENS.purchase.address}&checkout_layout=${layout}`);
    await press(page, SCREENS.purchase);
    await expect(page.locator(".dialog-card")).toBeVisible();
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.fonts.ready);
    expect(fonts).toHaveLength(files);
    const used = await page.evaluate(
      () => [...document.fonts].filter((font) => /Checkout Serif/.test(font.family))[0]?.status
    );
    expect(used).toBe({ classic: undefined, showcase: "unloaded", poster: "loaded" }[layout]);
  });
}

test("a purchase is paid in the classic window when the code cannot be loaded", async ({
  page,
}) => {
  await page.route(CHUNK_ROUTE, (route) => route.abort());
  await page.goto(`/demo/runtime/${SCREENS.purchase.address}&checkout_layout=showcase`);
  await press(page, SCREENS.purchase);
  const window = page.locator(".dialog-card.webapp-payment-dialog");
  await window.locator(".tariff-row").first().click();
  await window.getByRole("button", { name: "Далее" }).click();
  await expect(window.locator(".period-card").first()).toBeVisible();
  await expect(window.locator(".payment-submit-button")).toBeEnabled();
});

test("the template editor is loaded when somebody reaches for a template", async ({ page }) => {
  const requests: string[] = [];
  page.on("request", (request) => {
    if (/\.checkoutEditorParts\./.test(request.url())) requests.push(request.url());
  });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  const edit = page
    .locator("[data-checkout-layouts]")
    .getByRole("button", { name: "Настроить «Классический»" });
  await edit.waitFor();
  expect(requests).toEqual([]);
  await edit.hover();
  await expect.poll(() => requests.length).toBe(1);
  await edit.click();
  await expect(page.locator(".cb-editor-dialog .cb-editor")).toBeVisible();
  expect(requests).toHaveLength(1);
});

test("the library says so when the template editor cannot be loaded", async ({ page }) => {
  await page.route("**/*.checkoutEditorParts.*.js", (route) =>
    route.fulfill({ status: 404, body: "gone" })
  );
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  const library = page.locator("[data-checkout-layouts]");
  await library.getByRole("button", { name: "Настроить «Классический»" }).click();
  await expect(library.getByRole("alert")).toHaveText("Не получилось. Попробуйте ещё раз.");
  await page.unroute("**/*.checkoutEditorParts.*.js");
  await library.getByRole("button", { name: "Настроить «Классический»" }).click();
  await expect(page.locator(".cb-editor-dialog .cb-editor")).toBeVisible();
});
