import { readFileSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { sampleCalendar } from "./checkoutEditor";

// Checkout templates (docs demo): the active template comes from
// `?checkout_layout=` and four demo tariffs from `?mock=checkout-tariffs`.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 800 };

function trackErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error" && !/favicon|telegram\.org/i.test(message.text())) {
      errors.push(message.text());
    }
  });
  page.on("pageerror", (error) => errors.push(error.message));
  return errors;
}

async function openCheckout(page: Page, mock: string, layout = "", action = "open-payment") {
  const query = `mock=${mock}${layout ? `&checkout_layout=${layout}` : ""}`;
  await page.goto(`/demo/runtime/home?${query}`);
  await page.locator(`[data-webapp-action="${action}"]:visible`).first().click();
}

function payButton(window: Locator): Locator {
  return window.locator(".dialog-footer .payment-submit-button");
}

async function swipe(page: Page, track: Locator, dx: number): Promise<void> {
  const box = (await track.boundingBox())!;
  const x = box.x + box.width / 2;
  const y = box.y + box.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  for (let step = 1; step <= 8; step += 1) await page.mouse.move(x + (dx * step) / 8, y);
  await page.mouse.up();
}

test("showcase: swipe the tariff carousel, pick a period, pay", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  await openCheckout(page, "checkout-tariffs", "showcase");
  const window = page.locator('.checkout[data-window="page"][data-layout="showcase"]');
  await expect(window).toBeVisible();
  const carousel = window.locator('.checkout-block[data-block="tariffs"][data-view="carousel"]');
  const active = carousel.locator('.co-carousel-card[aria-checked="true"]');
  await expect(active).toHaveAccessibleName("Стандарт");
  await expect(active.locator(".co-tariff-picture img")).toHaveClass(/is-loaded/);

  await swipe(page, carousel.locator(".co-carousel-track"), -160);
  await expect(active).toHaveAccessibleName("Премиум");
  await expect(window).toHaveAttribute("data-accent", "tariff");

  await active.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(active).toHaveAccessibleName("Стандарт");
  await page.keyboard.press("End");
  await expect(active).toHaveAccessibleName("Премиум");

  // The bar next to the button names the tariff, the period and the new end.
  await expect(window.locator(".co-subtitle")).toHaveCount(0);
  const bar = window.locator(".co-bar-copy");
  await expect(bar).toHaveText(/^Премиум · 1.месяц\s*до \d\d\.\d\d\.\d{4}$/);
  const before = await bar.textContent();
  const periods = window.locator('.checkout-block[data-block="periods"] [role="radio"]');
  await periods.filter({ hasText: "3 месяца" }).click();
  await expect(bar).not.toHaveText(before || "");
  await expect(periods.filter({ hasText: "3 месяца" })).toHaveAttribute("aria-checked", "true");
  await expect(payButton(window)).toContainText("Оплатить");
  await expect(payButton(window).locator("number-flow-svelte").first()).toHaveAttribute(
    "aria-label",
    /1\D?090/
  );
  await expect(payButton(window)).toBeEnabled();
  expect(errors).toEqual([]);
});

test("showcase opens in two columns on a desktop", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(DESKTOP);
  await openCheckout(page, "checkout-tariffs", "showcase");
  const window = page.locator('.checkout[data-window="wide"]');
  await expect(window.locator(".co-choices .co-carousel-card")).toHaveCount(4);
  await expect(window.locator(".co-order .payment-submit-button")).toBeVisible();
  expect(errors).toEqual([]);
});

test("steps: tariff, period and payment with back navigation", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  await openCheckout(page, "checkout-tariffs", "steps");
  const window = page.locator('.checkout[data-window="sheet"][data-flow="steps"]');
  const caption = window.locator(".co-subtitle");
  const next = window.locator(".dialog-footer .payment-submit-button");
  await expect(caption).toContainText("Шаг 1 из 3");
  await window.locator(".co-tariff-row", { hasText: "Премиум" }).click();
  await next.click();

  await expect(caption).toContainText("Шаг 2 из 3");
  const sixMonths = window.locator(".co-period-row", { hasText: "6 месяцев" });
  await sixMonths.click();
  await expect(window.locator(".co-period-row .co-pill")).toHaveCount(1);
  await next.click();

  await expect(caption).toContainText("Шаг 3 из 3");
  await expect(window.locator(".co-bar-copy")).toContainText(/Премиум · 6.месяцев/);
  await expect(payButton(window).locator("number-flow-svelte").first()).toHaveAttribute(
    "aria-label",
    /1\D?990/
  );

  await window.locator(".co-back").click();
  await expect(caption).toContainText("Шаг 2 из 3");
  await expect(sixMonths).toHaveAttribute("aria-checked", "true");
  await window.locator(".co-back").click();
  await expect(caption).toContainText("Шаг 1 из 3");
  await expect(window.locator(".co-tariff-row", { hasText: "Премиум" })).toHaveAttribute(
    "aria-checked",
    "true"
  );
  expect(errors).toEqual([]);
});

test("steps skip a choice of one", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  await openCheckout(page, "checkout-tariffs-one", "steps");
  const window = page.locator('.checkout[data-flow="steps"]');
  await expect(window.locator(".co-progress")).toHaveCount(0);
  await expect(payButton(window)).toContainText("Оплатить");
  expect(errors).toEqual([]);
});

test("compact renewal: rows open in place, switch and pay", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  await openCheckout(page, "checkout-tariffs-renewal", "compact");
  const window = page.locator('.checkout[data-window="sheet"][data-density="regular"]');
  await expect(window.locator(".co-title")).toHaveText("Продление подписки");
  // The customer's tariff has a row of its own: the header does not repeat it.
  await expect(window.locator(".co-subtitle")).toHaveCount(0);
  await expect(window.locator(".co-current-name")).toHaveText("Стандарт");
  const group = window.locator(".co-row-group");
  await expect(group.locator(".checkout-block:visible")).toHaveCount(2);
  await expect(group.locator(".balance-icon")).toBeHidden();
  await expect(window.locator('.checkout-block[data-block="tariffs"] [role="radio"]')).toHaveCount(
    0
  );

  await window
    .locator('.checkout-block[data-block="periods"] [role="radio"]', { hasText: "1 год" })
    .click();
  await expect(payButton(window).locator("number-flow-svelte").first()).toHaveAttribute(
    "aria-label",
    /1\D?790/
  );

  await window.locator(".co-promo-disclosure .co-row-button").click();
  await expect(window.locator(".checkout-promo-input")).toBeVisible();

  const methods = window.locator('.checkout-block[data-block="methods"]');
  await methods.locator(".co-row-button").click();
  await methods.locator(".co-method-row", { hasText: "СБП" }).click();
  await expect(methods.locator(".co-row-value")).toContainText("СБП");
  expect(errors).toEqual([]);
});

/** A tariff change with the table and the strategy cards, whatever the template draws itself. */
function tableChange(based_on: string): string {
  const blocks = [
    { type: "header" },
    { type: "tariffs", view: "tabs" },
    { type: "compare", view: "table" },
    { type: "strategy", view: "cards" },
    { type: "methods", view: "row" },
    { type: "summary", view: "sticky" },
  ];
  return patchLayout({ based_on, scenarios: { tariff_change: { blocks } } });
}

test("tariff change from blocks: compare, strategy and button", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  const layout = tableChange("showcase");
  await openCheckout(page, "checkout-tariffs-renewal", layout, "open-tariff-change");
  const window = page.locator('.checkout[data-scenario="tariff_change"]');
  await expect(window.locator(".co-compare-table")).toContainText("Премиум");
  await expect(payButton(window)).toContainText("Доплатить");
  await window.locator(".co-strategy-option", { hasText: "Без доплаты" }).click();
  await expect(payButton(window)).toHaveText("Перейти");
  expect(errors).toEqual([]);
});

test("without a template the classic window is unchanged", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  await openCheckout(page, "checkout-tariffs");
  const dialog = page.locator(".dialog-card.webapp-payment-dialog");
  await expect(dialog).toBeVisible();
  await expect(page.locator(".checkout")).toHaveCount(0);
  await expect(dialog.locator(".tariff-row")).toHaveCount(4);
  await dialog.locator(".tariff-row", { hasText: "Стандарт" }).click();
  await dialog.locator(".payment-submit-button").click();
  await expect(dialog.locator(".period-card")).toHaveCount(4);
  expect(errors).toEqual([]);
});

test("the editor preview draws inside its box without locking the page", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize({ width: 1000, height: 820 });
  await page.goto("/demo/runtime/app/?checkout_preview=showcase&scenario=first_purchase");
  const preview = page.locator(".checkout-layout-preview");
  await expect(preview.locator(".dialog.dialog--contained .checkout")).toBeVisible();
  await expect(preview.locator(".co-carousel-card")).toHaveCount(4);
  await preview.locator(".co-carousel-dot").first().click();
  await expect(preview.locator('.co-carousel-card[aria-checked="true"]')).toHaveAccessibleName(
    "Пробный"
  );
  expect(await page.evaluate(() => document.body.dataset.scrollLocked)).toBeUndefined();
  await page.goto(
    `/demo/runtime/app/?checkout_preview=${tableChange("showcase")}&scenario=tariff_change`
  );
  await expect(page.locator(".checkout-layout-preview .co-compare-table")).toBeVisible();
  expect(errors).toEqual([]);
});

test("renewal: the new end follows the current end and the chosen period", async ({ page }) => {
  const sampleDay = await sampleCalendar(page);
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  await openCheckout(page, "checkout-tariffs-renewal", "compact");
  const window = page.locator(".checkout[data-scenario='renewal']");
  const dates = window.locator(".co-current-date");
  await expect(dates).toHaveText([`до ${sampleDay()}`, `до ${sampleDay(30)}`]);
  await expect(window.locator(".co-period-until")).toHaveText(`Подписка до ${sampleDay(30)}`);
  await window
    .locator('.checkout-block[data-block="periods"] [role="radio"]', { hasText: "3 мес." })
    .click();
  await expect(window.locator(".co-period-until")).toHaveText(`Подписка до ${sampleDay(90)}`);
  await expect(dates.last()).toHaveText(`до ${sampleDay(90)}`);
  expect(errors).toEqual([]);
});

for (const layout of ["steps", "compact", "showcase"]) {
  test(`tariff change compares tariffs in ${layout}`, async ({ page }) => {
    const errors = trackErrors(page);
    await page.setViewportSize(PHONE);
    await openCheckout(page, "checkout-tariffs-renewal", tableChange(layout), "open-tariff-change");
    const table = page.locator('.checkout[data-scenario="tariff_change"] .co-compare-table');
    await expect(table).toBeVisible();
    await expect(table.locator("thead")).toContainText("Стандарт");
    await expect(table.locator("tbody tr")).toHaveCount(3);
    expect(errors).toEqual([]);
  });
}

test("the editor preview gives every scenario its own window", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize({ width: 1000, height: 900 });
  const preview = page.locator(".checkout-layout-preview");
  const title = preview.locator(".co-title");
  const pay = payButton(preview);

  // Add-ons and top-ups are the Mini App's own windows, drawn from demo data.
  await page.goto("/demo/runtime/app/?checkout_preview=compact&scenario=addon");
  await expect(title).toHaveText("Купить устройства");
  const addons = preview.locator('.checkout-block[data-block="addons"]');
  await expect(addons).toContainText("Ещё устройства");
  await expect(pay).toContainText("Оплатить");
  await expect(pay).toContainText("120");
  await addons.getByRole("button", { name: "Больше" }).click();
  await expect(pay).toContainText("290");
  const order = await preview
    .locator(".checkout-block")
    .evaluateAll((items) => items.map((item) => item.getAttribute("data-block")));
  expect(order).toEqual(["addons", "promo", "balance", "methods", "summary"]);

  // "Classic" previews the classic dialog itself.
  await page.goto("/demo/runtime/app/?checkout_preview=classic&scenario=addon");
  await expect(preview.locator(".webapp-device-topup-dialog .option-row")).toHaveCount(2);
  await expect(preview.locator(".checkout")).toHaveCount(0);

  await page.goto("/demo/runtime/app/?checkout_preview=compact&scenario=balance_topup");
  await expect(title).toHaveText("Пополнить баланс");
  await expect(preview.locator(".co-topup")).toContainText("1 250");
  await preview.getByRole("button", { name: "+1 000 ₽" }).click();
  await expect(pay.locator("number-flow-svelte").first()).toHaveAttribute("aria-label", /1\D?000/);
  await expect(preview.locator('.checkout-block[data-block="promo"]')).toHaveCount(0);

  await page.goto("/demo/runtime/app/?checkout_preview=showcase&scenario=gift");
  await expect(title).toHaveText("Подписка в подарок");
  // As the server's gift catalog: every subscription tariff, the 7-day one too.
  await expect(preview.locator(".co-carousel-card")).toHaveCount(4);
  // A template of its own words: the showcase gives the gift by tiles, the others by a note.
  await expect(preview.locator(".co-delivery-tiles")).toBeVisible();
  await expect(preview.locator(".co-period-until")).toHaveCount(0);
  await page.goto("/demo/runtime/app/?checkout_preview=compact&scenario=gift");
  await expect(preview.locator(".co-gift-note")).toContainText("ссылку на подарок");

  await page.goto("/demo/runtime/app/?checkout_preview=steps&scenario=addon");
  await expect(preview.locator(".co-subtitle")).toHaveText("Шаг 1 из 2 · Докупка");
  expect(errors).toEqual([]);
});

test("demo tariffs follow the language of the preview and the Mini App", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize({ width: 1000, height: 900 });
  const preview = page.locator(".checkout-layout-preview");
  const cyrillic = /[\u0400-\u04ff]/;

  await page.goto("/demo/runtime/app/?checkout_preview=compact&scenario=tariff_change&lang=en");
  await expect(preview.locator(".co-subtitle")).toContainText("Standard");
  expect(await preview.innerText()).not.toMatch(cyrillic);

  await page.goto("/demo/runtime/app/?checkout_preview=showcase&lang=en");
  const cards = preview.locator(".co-carousel-card");
  await expect(cards.filter({ hasText: "Premium" }).first()).toBeVisible();
  expect(await preview.innerText()).not.toMatch(cyrillic);

  await page.goto("/demo/runtime/home?mock=checkout-tariffs&checkout_layout=showcase&lang=en");
  await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
  const window = page.locator(".checkout").first();
  await expect(window).toContainText("Standard");
  await expect(window).toContainText("7 days");
  expect(await window.innerText()).not.toMatch(cyrillic);
  expect(errors).toEqual([]);
});

test("the editor preview fills the width of its frame", async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 900 });
  await page.goto("/demo/runtime/app/?checkout_preview=showcase&scenario=first_purchase");
  const box = page.locator(".checkout-preview-demo-box");
  await expect(page.locator(".checkout-layout-preview .checkout")).toBeVisible();
  await box.evaluate((node) => {
    (node as HTMLElement).style.width = "300px";
    (node as HTMLElement).style.height = "520px";
  });
  await expect
    .poll(async () => {
      const stage = await page.locator(".checkout-layout-preview-stage").boundingBox();
      const frame = await box.boundingBox();
      return Math.round(
        Math.abs(stage!.width - (frame!.width - 2)) + Math.abs(stage!.x - (frame!.x + 1))
      );
    })
    .toBeLessThanOrEqual(1);
});

test("the last card keeps off the line over the pinned button", async ({ page }) => {
  for (const [layout, width, height] of [
    ["steps", 390, 844],
    ["steps", 1366, 600],
    ["showcase", 390, 844],
  ] as const) {
    await page.setViewportSize({ width, height });
    await page.goto(`/demo/runtime/home?mock=checkout-tariffs&checkout_layout=${layout}`);
    await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
    const window = page.locator(".checkout");
    await expect(window.locator(".payment-submit-button")).toBeVisible();
    await expect
      .poll(() =>
        window.evaluate((card) => {
          const view = card.querySelector(".scroll-area__viewport")!;
          view.scrollTop = view.scrollHeight;
          const ends = [...view.querySelectorAll(".checkout-block")].map(
            (block) => block.getBoundingClientRect().bottom
          );
          const line = card.querySelector(".dialog-footer")!.getBoundingClientRect().top;
          return line - Math.max(...ends);
        })
      )
      .toBeGreaterThan(12);
  }
});

test("period cards fit a phone and keep the same lines when selected", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  const layout = encodeURIComponent(
    JSON.stringify({
      based_on: "compact",
      blocks: [
        { type: "header" },
        { type: "tariffs", view: "tabs" },
        { type: "periods", view: "cards", badge: "auto", per_month: true },
        { type: "methods", view: "row" },
        { type: "summary", view: "sticky" },
      ],
    })
  );
  await openCheckout(page, "checkout-tariffs", layout);
  const window = page.locator(".checkout");
  const cards = window.locator(".co-period-card");
  await expect(cards).toHaveCount(4);
  const card = (await window.boundingBox())!;
  const boxes = await cards.evaluateAll((items) =>
    items.map((item) => {
      const rect = item.getBoundingClientRect();
      return { left: rect.left, right: rect.right, height: Math.round(rect.height) };
    })
  );
  for (const box of boxes) {
    expect(box.left).toBeGreaterThanOrEqual(card.x);
    expect(box.right).toBeLessThanOrEqual(card.x + card.width);
  }
  expect(new Set(boxes.map((box) => box.height)).size).toBe(1);
  await cards.filter({ hasText: "6 месяцев" }).click();
  await expect(cards.filter({ hasText: "6 месяцев" })).toHaveAttribute("aria-checked", "true");
  await expect(cards.locator("svg")).toHaveCount(0);
  await expect(cards.locator(".co-period-card-unit")).toHaveCount(4);
  expect(errors).toEqual([]);
});

test("the comparison fits a phone without a sideways scroll bar", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await openCheckout(page, "checkout-tariffs-renewal", tableChange("steps"), "open-tariff-change");
  const window = page.locator('.checkout[data-scenario="tariff_change"]');
  const table = window.locator(".co-compare-table");
  await expect(table).toBeVisible();
  const fits = await table.evaluate(
    (node) => node.getBoundingClientRect().width <= node.parentElement!.clientWidth + 0.5
  );
  expect(fits).toBe(true);
  await expect(window.locator(".scroll-area__scrollbar--horizontal")).toHaveCount(0);
});

test("arrow keys move the choice inside a radio group", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await openCheckout(page, "checkout-tariffs-renewal", "steps");
  const window = page.locator(".checkout[data-flow='steps']");
  const periods = window.locator('.checkout-block[data-block="periods"] [role="radio"]');
  const checked = window.locator('.checkout-block[data-block="periods"] [aria-checked="true"]');
  await expect(checked).toHaveCount(1);
  await expect(periods).toHaveCount(4);
  const first = await checked.textContent();
  await expect(window.locator('.checkout-block[data-block="periods"] [tabindex="0"]')).toHaveCount(
    1
  );
  await checked.focus();
  await page.keyboard.press("ArrowDown");
  await expect(checked).not.toHaveText(first || "");
  await page.keyboard.press("Home");
  await expect(periods.first()).toHaveAttribute("aria-checked", "true");
  await expect(periods.first()).toBeFocused();
});

async function blockOrder(window: Locator): Promise<string[]> {
  return window
    .locator(".checkout-block")
    .evaluateAll((items) => items.map((item) => String(item.getAttribute("data-block"))));
}

// The views only the showcase uses on these screens are in checkout-layouts-screens.spec.ts.
for (const layout of ["compact"]) {
  test(`${layout}: buying devices is drawn from the template`, async ({ page }) => {
    const errors = trackErrors(page);
    await page.setViewportSize(PHONE);
    await page.goto(`/demo/runtime/devices?mock=devices&checkout_layout=${layout}`);
    await page.locator('[data-webapp-action="open-device-topup"]:visible').first().click();
    const window = page.locator('.checkout[data-scenario="addon"]');
    await expect(window.locator(".co-title")).toHaveText("Купить устройства");
    // The packages load after the window opens.
    await expect
      .poll(() => blockOrder(window))
      .toEqual(["addons", "promo", "balance", "methods", "summary"]);
    const addons = window.locator('.checkout-block[data-block="addons"]');
    await expect(addons).toContainText("+1 устройство · 120 ₽");
    await expect(payButton(window)).toHaveText(/Оплатить\s*120\s*₽/);
    await addons.getByRole("button", { name: "Больше" }).click();
    await expect(payButton(window)).toHaveText(/Оплатить\s*290\s*₽/);
    expect(errors).toEqual([]);
  });

  test(`${layout}: buying traffic is drawn from the template`, async ({ page }) => {
    const errors = trackErrors(page);
    await page.setViewportSize(PHONE);
    await openCheckout(page, "depleted", layout, "open-regular-topup");
    const window = page.locator('.checkout[data-scenario="addon"]');
    await expect(window.locator(".co-title")).toHaveText("Докупить трафик");
    // The packages load after the window opens.
    await expect
      .poll(() => blockOrder(window))
      .toEqual(["addons", "promo", "balance", "methods", "summary"]);
    await expect(window.locator(".topup-carryover-note")).toBeVisible();
    await expect(payButton(window)).toHaveText(/Оплатить\s*190\s*₽/);
    expect(errors).toEqual([]);
  });

  test(`${layout}: a balance top-up is drawn from the template`, async ({ page }) => {
    const errors = trackErrors(page);
    await page.setViewportSize(PHONE);
    await openCheckout(page, "user-balance", layout, "open-balance-topup");
    const window = page.locator('.checkout[data-scenario="balance_topup"]');
    await expect(window.locator(".co-title")).toHaveText("Пополнить баланс");
    await expect
      .poll(() => blockOrder(window))
      .toEqual(expect.arrayContaining(["methods", "summary"]));
    const amount = window.locator(".co-topup input");
    await expect(amount).toHaveValue("300");
    await window.getByRole("button", { name: "+500 ₽" }).click();
    await expect(amount).toHaveValue("500");
    await expect(payButton(window)).toContainText("Пополнить на");
    await expect(payButton(window).locator("number-flow-svelte").first()).toHaveAttribute(
      "aria-label",
      /500/
    );
    await amount.fill("abc");
    await expect(window.locator(".co-topup-error")).toBeVisible();
    await expect(payButton(window)).toBeDisabled();
    expect(errors).toEqual([]);
  });
}

for (const layout of ["showcase", "compact"]) {
  test(`${layout}: a gift purchase is drawn from the template`, async ({ page }) => {
    const errors = trackErrors(page);
    await page.setViewportSize(PHONE);
    await page.goto(`/demo/runtime/invite?mock=checkout-tariffs-renewal&checkout_layout=${layout}`);
    await page.getByRole("button", { name: "Подарить" }).first().click();
    const window = page.locator('.checkout[data-scenario="gift"]');
    await expect(window.locator(".co-title")).toHaveText("Подписка в подарок");
    const delivery = window.locator('.checkout-block[data-block="delivery"]');
    await expect(delivery).toBeVisible();
    const order = await blockOrder(window);
    expect(order.indexOf("tariffs")).toBeLessThan(order.indexOf("periods"));
    expect(order.indexOf("periods")).toBeLessThan(order.indexOf("delivery"));
    expect(order.at(-1)).toBe("summary");
    await expect(delivery).toContainText(/активир|активации/);
    await expect(window.locator(".co-period-until")).toHaveCount(0);
    // The button says what it does: this is a gift.
    await expect(payButton(window)).toContainText("Подарить за");
    await expect(payButton(window).locator("number-flow-svelte").first()).toHaveAttribute(
      "aria-label",
      /190/
    );
    expect(errors).toEqual([]);
  });
}

test("the grid of payment methods has a caption like the other views", async ({ page }) => {
  await page.setViewportSize(PHONE);
  const layout = encodeURIComponent(
    JSON.stringify({
      based_on: "compact",
      blocks: [
        { type: "header" },
        { type: "tariffs", view: "tabs" },
        { type: "periods", view: "list" },
        { type: "methods", view: "grid" },
        { type: "summary", view: "sticky" },
      ],
    })
  );
  await openCheckout(page, "checkout-tariffs", layout);
  await expect(
    page.locator('.checkout-block[data-block="methods"][data-view="grid"] .checkout-block-caption')
  ).toHaveText("Способ оплаты");
});

// Each screen follows its own settings ------------------------------------

function patchLayout(patch: Record<string, unknown>): string {
  return encodeURIComponent(JSON.stringify(patch));
}

async function fontSize(locator: Locator): Promise<number> {
  return locator.first().evaluate((node) => parseFloat(getComputedStyle(node).fontSize));
}

test("a renewal with its own price size shows bigger prices than a purchase", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  const layout = patchLayout({
    based_on: "compact",
    typography: { title: "m", price: "s", card_align: "start" },
    blocks: [
      { type: "header" },
      { type: "tariffs", view: "tabs" },
      { type: "periods", view: "list" },
      { type: "methods", view: "row" },
      { type: "summary", view: "sticky" },
    ],
    scenarios: { renewal: { typography: { price: "l" } } },
  });
  await openCheckout(page, "checkout-tariffs", layout);
  const purchase = page.locator('.checkout[data-scenario="first_purchase"]');
  await expect(purchase).toHaveAttribute("data-price-size", "s");
  const purchasePrice = await fontSize(purchase.locator(".co-period-row .co-option-price"));

  await openCheckout(page, "checkout-tariffs-renewal", layout);
  const renewal = page.locator('.checkout[data-scenario="renewal"]');
  await expect(renewal).toHaveAttribute("data-price-size", "l");
  const renewalPrice = await fontSize(renewal.locator(".co-period-row .co-option-price"));
  expect(renewalPrice).toBeGreaterThan(purchasePrice + 3);
  expect(errors).toEqual([]);
});

test("a tariff change opens in its own window kind", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  const layout = patchLayout({
    based_on: "compact",
    window: { phone: "sheet", desktop: "center" },
    scenarios: { tariff_change: { window: { phone: "center" }, density: "compact" } },
  });
  await openCheckout(page, "checkout-tariffs-renewal", layout);
  const renewal = page.locator('.checkout[data-scenario="renewal"]');
  await expect(renewal).toHaveAttribute("data-window", "sheet");
  await expect(renewal).toHaveAttribute("data-density", "regular");

  await openCheckout(page, "checkout-tariffs-renewal", layout, "open-tariff-change");
  const change = page.locator('.checkout[data-scenario="tariff_change"]');
  await expect(change).toHaveAttribute("data-window", "center");
  await expect(change).toHaveAttribute("data-density", "compact");
  await expect(change.locator(".co-strategy-option").first()).toBeVisible();
  expect(errors).toEqual([]);
});

test("an add-on purchase keeps its own block order and preselection", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  const layout = patchLayout({
    based_on: "compact",
    scenarios: {
      addon: {
        preselect: "longest",
        blocks: [
          { type: "header" },
          { type: "methods", view: "list" },
          { type: "addons", view: "sliders" },
          { type: "balance", view: "checkbox" },
          { type: "summary", view: "inline" },
        ],
      },
    },
  });
  await page.goto(`/demo/runtime/devices?mock=devices&checkout_layout=${layout}`);
  await page.locator('[data-webapp-action="open-device-topup"]:visible').first().click();
  const window = page.locator('.checkout[data-scenario="addon"]');
  await expect.poll(() => blockOrder(window)).toEqual(["methods", "addons", "balance", "summary"]);
  // "Longest" picks the biggest package.
  await expect(
    window.locator('.co-addon-package[aria-checked="true"]', { hasText: "+3" })
  ).toBeVisible();
  await expect(window.locator(".checkout-block .payment-submit-button")).toHaveText(
    /Оплатить\s*290\s*₽/
  );

  // The purchase keeps the template's own order.
  await openCheckout(page, "checkout-tariffs", layout);
  const purchase = page.locator('.checkout[data-scenario="first_purchase"]');
  await expect(purchase.locator('.checkout-block[data-block="methods"]')).toBeVisible();
  const order = await blockOrder(purchase);
  expect(order.indexOf("periods")).toBeLessThan(order.indexOf("methods"));
  expect(order.slice(-3)).toEqual(["methods", "description", "summary"]);
  expect(errors).toEqual([]);
});

test("a balance top-up stays on one screen even when the template uses steps", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  await openCheckout(page, "user-balance", "steps", "open-balance-topup");
  const window = page.locator('.checkout[data-scenario="balance_topup"]');
  await expect(window).toHaveAttribute("data-flow", "single");
  await expect(window.locator(".co-progress")).toHaveCount(0);
  await expect(payButton(window)).toContainText("Пополнить на");
  expect(errors).toEqual([]);
});

test("the best value chip never covers the period text", async ({ page }) => {
  const errors = trackErrors(page);
  for (const viewport of [PHONE, DESKTOP]) {
    await page.setViewportSize(viewport);
    for (const view of ["tiles", "cards", "list", "switch"]) {
      const layout = patchLayout({
        based_on: "compact",
        blocks: [
          { type: "header" },
          { type: "tariffs", view: "tabs" },
          { type: "periods", view, badge: "auto", per_month: true },
          { type: "methods", view: "row" },
          { type: "summary", view: "sticky" },
        ],
      });
      await page.goto(`/demo/runtime/home?mock=checkout-tariffs&checkout_layout=${layout}&lang=en`);
      await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
      const block = page.locator('.checkout .checkout-block[data-block="periods"]');
      const chip = block.locator(".co-pill.is-best, .co-saving");
      await expect(chip).toHaveCount(1);
      await expect(chip).toBeVisible();
      const overlaps = await chip.evaluate((node) => {
        const box = node.getBoundingClientRect();
        const card = node.closest('button, [role="radio"]') || node.parentElement!;
        const hits: string[] = [];
        const walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
        for (let text = walker.nextNode(); text; text = walker.nextNode()) {
          if (!text.textContent?.trim() || node.contains(text)) continue;
          const range = document.createRange();
          range.selectNodeContents(text);
          for (const rect of range.getClientRects()) {
            const x = Math.min(box.right, rect.right) - Math.max(box.left, rect.left);
            const y = Math.min(box.bottom, rect.bottom) - Math.max(box.top, rect.top);
            if (x > 0.5 && y > 0.5) hits.push(text.textContent.trim());
          }
        }
        // Nothing around it cuts the chip off.
        for (let parent = node.parentElement; parent; parent = parent.parentElement) {
          const style = getComputedStyle(parent);
          if (style.overflowX === "visible" && style.overflowY === "visible") continue;
          const frame = parent.getBoundingClientRect();
          if (
            box.top < frame.top - 0.5 ||
            box.bottom > frame.bottom + 0.5 ||
            box.left < frame.left - 0.5 ||
            box.right > frame.right + 0.5
          ) {
            hits.push(`clipped by ${parent.className}`);
          }
          if (parent.classList.contains("dialog-card")) break;
        }
        if (node.scrollWidth > node.clientWidth + 1) hits.push("ellipsis");
        return hits;
      });
      expect(overlaps, `${view} at ${viewport.width}`).toEqual([]);
    }
  }
  expect(errors).toEqual([]);
});

test("the editor preview draws each screen with its own settings", async ({ page }) => {
  const errors = trackErrors(page);
  await page.setViewportSize({ width: 1000, height: 900 });
  const layout = patchLayout({
    based_on: "compact",
    flow: "steps",
    typography: { title: "m", price: "s", card_align: "start" },
    scenarios: {
      renewal: { flow: "single", typography: { price: "l" }, density: "compact" },
    },
  });
  const preview = page.locator(".checkout-layout-preview .checkout");
  await page.goto(`/demo/runtime/app/?checkout_preview=${layout}&scenario=renewal`);
  await expect(preview).toHaveAttribute("data-price-size", "l");
  await expect(preview).toHaveAttribute("data-density", "compact");
  await expect(preview).toHaveAttribute("data-flow", "single");
  await expect(preview).toHaveAttribute("data-haptics", /.+/);
  await page.goto(`/demo/runtime/app/?checkout_preview=${layout}&scenario=first_purchase`);
  await expect(preview).toHaveAttribute("data-price-size", "s");
  await expect(preview).toHaveAttribute("data-flow", "steps");
  await page.goto(`/demo/runtime/app/?checkout_preview=${layout}&scenario=balance_topup`);
  await expect(preview).toHaveAttribute("data-flow", "single");
  expect(errors).toEqual([]);
});

// Haptics: a stand-in for Telegram's HapticFeedback, installed after the app
// has started so the demo boots as a plain browser page.
async function recordHaptics(page: Page): Promise<void> {
  await page.evaluate(() => {
    const calls: string[] = [];
    (window as unknown as { __haptics: string[] }).__haptics = calls;
    (window as unknown as { Telegram: unknown }).Telegram = {
      WebApp: {
        HapticFeedback: {
          selectionChanged: () => calls.push("selection"),
          impactOccurred: (style: string) => calls.push(`impact:${style}`),
        },
      },
    };
  });
}

function hapticCalls(page: Page): Promise<string[]> {
  return page.evaluate(() => (window as unknown as { __haptics: string[] }).__haptics);
}

test("checkout windows tick on choices and tap on next with their screen's strength", async ({
  page,
}) => {
  const errors = trackErrors(page);
  await page.setViewportSize(PHONE);
  const layout = patchLayout({
    based_on: "steps",
    haptics: "light",
    scenarios: {
      tariff_change: { haptics: "medium", flow: "single" },
      renewal: { haptics: "off" },
    },
  });
  await page.goto(`/demo/runtime/home?mock=checkout-tariffs-renewal&checkout_layout=${layout}`);
  await recordHaptics(page);

  // Renewal: haptics off.
  await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
  const renewal = page.locator('.checkout[data-scenario="renewal"]');
  await renewal.locator(".co-period-row", { hasText: "6 месяцев" }).click();
  await expect(renewal.locator(".co-period-row", { hasText: "6 месяцев" })).toHaveAttribute(
    "aria-checked",
    "true"
  );
  expect(await hapticCalls(page)).toEqual([]);

  // Purchase: the template's light haptics on a new tariff, a period and Next.
  await page.goto(`/demo/runtime/home?mock=checkout-tariffs&checkout_layout=${layout}`);
  await recordHaptics(page);
  await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
  const purchase = page.locator('.checkout[data-scenario="first_purchase"]');
  await purchase.locator(".co-tariff-row", { hasText: "Премиум" }).click();
  await payButton(purchase).click();
  await purchase.locator(".co-period-row", { hasText: "6 месяцев" }).click();
  expect(await hapticCalls(page)).toEqual(["selection", "impact:light", "selection"]);

  // Tariff change: a tick for another strategy, a medium tap on the button.
  await page.goto(`/demo/runtime/home?mock=checkout-tariffs-renewal&checkout_layout=${layout}`);
  await recordHaptics(page);
  await page.locator('[data-webapp-action="open-tariff-change"]:visible').first().click();
  const change = page.locator('.checkout[data-scenario="tariff_change"]');
  await change.locator(".co-strategy-option", { hasText: "Без доплаты" }).click();
  await change.locator(".co-strategy-option", { hasText: "Без доплаты" }).click();
  await payButton(change).click();
  expect(await hapticCalls(page)).toEqual(["selection", "impact:medium"]);
  expect(errors).toEqual([]);
});

test("haptics stay silent in the classic window and the editor preview", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto("/demo/runtime/home?mock=checkout-tariffs");
  await recordHaptics(page);
  await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
  const dialog = page.locator(".dialog-card.webapp-payment-dialog");
  await dialog.locator(".tariff-row", { hasText: "Стандарт" }).click();
  await dialog.locator(".payment-submit-button").click();
  await dialog.locator(".period-card").nth(1).click();
  expect(await hapticCalls(page)).toEqual([]);

  await page.setViewportSize({ width: 1000, height: 900 });
  await page.goto("/demo/runtime/app/?checkout_preview=steps&scenario=first_purchase");
  await recordHaptics(page);
  const preview = page.locator(".checkout-layout-preview");
  await preview.locator(".co-tariff-row", { hasText: "Премиум" }).click();
  await payButton(preview).click();
  expect(await hapticCalls(page)).toEqual([]);
});

const NOTICE = JSON.parse(readFileSync("../locales/ru.json", "utf8"))
  .checkout_partner_promo_exhausted as string;
const DESCRIPTION = "Покупая или продлевая подписку";
const storeSettings = (page: Page, values: Record<string, unknown>) =>
  page.addInitScript(
    (entries) => sessionStorage.setItem("minishop-demo-settings-changes", JSON.stringify(entries)),
    Object.entries(values).map(([key, value]) => [key, { value, deleted: false }])
  );

for (const layout of ["classic", "steps", "compact", "showcase"]) {
  test(`${layout}: the subscription description follows the store setting`, async ({ page }) => {
    const errors = trackErrors(page);
    await page.setViewportSize(PHONE);
    await openCheckout(page, "checkout-tariffs-renewal", layout);
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText(DESCRIPTION)).toHaveCount(1);

    await storeSettings(page, { SUBSCRIPTION_PURCHASE_DESCRIPTION_ENABLED: false });
    await openCheckout(page, "checkout-tariffs-renewal", layout);
    await expect(dialog.locator(".payment-submit-button")).toBeVisible();
    await expect(dialog.getByText(DESCRIPTION)).toHaveCount(0);
    await expect(dialog.locator('[data-block="description"]')).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}

test("templates keep their own payment method view whatever the store setting", async ({
  page,
}) => {
  await page.setViewportSize(PHONE);
  await storeSettings(page, { PAYMENT_METHODS_DISPLAY_MODE: "buttons" });
  await openCheckout(page, "checkout-tariffs-renewal", "classic");
  await expect(page.locator(".method-grid")).toBeVisible();
  await openCheckout(page, "checkout-tariffs-renewal", "compact");
  await expect(page.locator('.checkout-block[data-block="methods"]')).toHaveAttribute(
    "data-view",
    "row"
  );
  await expect(page.locator(".method-grid")).toHaveCount(0);
});

test("a notice to the customer shows once in every template, described or not", async ({
  page,
}) => {
  await page.setViewportSize(PHONE);
  const bare = patchLayout({
    based_on: "compact",
    blocks: ["header", "tariffs", "periods", "methods", "summary"].map((type) => ({ type })),
  });
  for (const layout of ["classic", "steps", "compact", "showcase", bare]) {
    await page.goto(
      `/demo/runtime/home?mock=checkout-tariffs-renewal&checkout_notice=1&checkout_layout=${layout}`
    );
    await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
    const dialog = page.getByRole("dialog");
    // In steps the notice stands on the payment step.
    if (layout === "steps") await dialog.getByRole("button", { name: "Далее" }).click();
    await expect(dialog.getByText(NOTICE)).toHaveCount(1);
  }
});
