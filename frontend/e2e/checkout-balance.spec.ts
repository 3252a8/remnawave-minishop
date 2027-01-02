import { expect, test } from "@playwright/test";

test("balance code link confirms the credited amount", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/demo/runtime/home?mock=checkout-balance-partial&startapp=promo_BALANCE150");
  const dialog = page.getByRole("dialog", { name: "Промокод активирован" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(/На личный баланс начислено.+150,50/)).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("balance-code-credited.png") });
});

for (const width of [390, 1280]) {
  test(`activation link opens checkout with the adjusted price at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/home?mock=checkout-balance-partial&startapp=promo_DEMO20");
    const dialog = page.locator(".dialog-card.webapp-payment-dialog");
    await expect(dialog).toBeVisible();
    const code = dialog.locator(".checkout-promo-input");
    await expect(code).toHaveValue("DEMO20");
    await expect(code).toHaveAttribute("readonly", "");
    await expect(dialog.locator(".payment-submit-button .promo-price-pair")).toBeVisible();
    await expect(page).not.toHaveURL(/startapp=/);
    await page.screenshot({ path: testInfo.outputPath(`activation-link-${width}.png`) });
    await dialog.locator(".dialog-close-button").click();
    await expect(dialog).toBeHidden();
  });

  test(`code entry selects the first compatible method at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto("/demo/runtime/home?mock=checkout-balance-partial&theme_preview=dark");
    await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
    const dialog = page.locator(".dialog-card.webapp-payment-dialog");
    await expect(dialog).toBeVisible();
    const tariffs = dialog.locator(".tariff-row");
    if (await tariffs.count()) {
      await tariffs.first().click();
      await dialog.locator(".payment-submit-button").first().click();
    }
    const picker = dialog.locator(".payment-method-select-trigger");
    const codeInput = dialog.locator(".checkout-promo-input");
    await expect(picker).toContainText("Tribute");
    await codeInput.fill("SAVE20");
    await expect(picker).toContainText("СБП");
    await dialog.locator(".checkout-promo-action .btn").click();
    await expect(codeInput).toHaveAttribute("readonly", "");
    await picker.click();
    await expect(page.getByRole("option", { name: "Tribute", exact: true })).toHaveCount(0);
    await page.keyboard.press("Escape");
    await dialog.locator(".checkout-promo-clear").click();
    await expect(picker).toContainText("СБП");
    await picker.click();
    await expect(page.getByRole("option", { name: "Tribute", exact: true })).toBeEnabled();
    await page.keyboard.press("Home");
    await page.keyboard.press("Enter");
    await expect(picker).toContainText("Tribute");
    expect(errors).toEqual([]);
  });

  test(`renewal opens current tariff directly at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto("/demo/runtime/home?mock=tariffs&theme_preview=dark");
    for (let attempt = 0; attempt < 2; attempt++) {
      await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
      const dialog = page.locator(".dialog-card.webapp-payment-dialog");
      await expect(dialog).toHaveCount(1);
      await expect(dialog).toBeVisible();
      await expect(dialog.locator(".period-card").first()).toBeVisible();
      await expect(dialog.locator(".tariff-row")).toHaveCount(0);
      await dialog.locator(".dialog-close-button").click();
      await expect(dialog).toHaveCount(0);
    }
    expect(errors).toEqual([]);
  });

  for (const funding of ["partial", "full"]) {
    test(`${funding} balance checkout at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(`/demo/runtime/home?mock=checkout-balance-${funding}&theme_preview=dark`);
      await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
      const dialog = page.locator(".dialog-card.webapp-payment-dialog");
      await expect(dialog).toBeVisible();
      const tariffs = dialog.locator(".tariff-row");
      if (await tariffs.count()) {
        await tariffs.first().click();
        await dialog.locator(".payment-submit-button").first().click();
      }
      const picker = dialog.locator(".payment-method-select-trigger");
      await expect(picker).toContainText("Tribute");
      await dialog.locator('.balance-discount [role="checkbox"]').click();
      if (funding === "partial") {
        await expect(picker).toContainText("СБП");
        await picker.click();
        await expect(page.getByRole("option", { name: "Tribute", exact: true })).toHaveCount(0);
        await page.keyboard.press("Escape");
      } else {
        await expect(picker).toBeVisible();
        await expect(picker).toBeDisabled();
        await expect(picker).toContainText("Tribute");
        await expect(dialog).not.toContainText("Внешняя оплата не требуется");
      }
      await expect(dialog.locator(".payment-submit-button").last()).toBeEnabled();
      await dialog.locator(".balance-source-trigger").click();
      await page.getByRole("option", { name: /Партнёрский баланс/ }).click();
      await expect(dialog.locator(".balance-source-trigger")).toContainText("баланса партнёрки");
      if (funding === "partial") await expect(picker).toContainText("СБП");
      else await expect(picker).toBeDisabled();
      await expect(dialog.locator(".payment-submit-button").last()).toBeEnabled();
      expect(errors).toEqual([]);
    });
  }
}

const GIFT_CHECKOUT = "/demo/runtime/invite/gifts/new?theme_preview=dark&mock=";

for (const width of [390, 1280]) {
  // Tribute renews by itself, so a shop with nothing else has no method for a gift.
  for (const layout of ["classic", "showcase"]) {
    test(`a gift needs no other method when the balance covers it: ${layout}, ${width}px`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      const templated = layout !== "classic";
      await page.goto(
        `${GIFT_CHECKOUT}checkout-balance-full${templated ? `&checkout_layout=${layout}` : ""}`
      );
      const dialog = templated
        ? page.locator('.checkout[data-scenario="gift"]')
        : page.locator(".dialog-card.webapp-payment-dialog");
      const pay = dialog.locator(".payment-submit-button").last();
      const unconfigured = dialog.getByText("Способы оплаты пока не настроены");
      const toggle = dialog
        .locator(".balance-discount")
        .getByRole(templated ? "switch" : "checkbox");
      await expect(toggle).toBeVisible();
      await expect(unconfigured).toBeVisible();
      await expect(pay).toBeDisabled();
      await toggle.click();
      await expect(unconfigured).toHaveCount(0);
      await expect(pay).toBeEnabled();
      // Nobody renews a gift, whichever balance pays for it.
      await expect(dialog.locator(".balance-recurring-row")).toHaveCount(0);
      await pay.click();
      await expect(page.locator(".gift-ready-title")).toHaveText("Подарок готов к отправке");
      expect(errors).toEqual([]);
    });
  }

  test(`a code works for a gift that only the balance can pay at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`${GIFT_CHECKOUT}checkout-balance-full`);
    const dialog = page.locator(".dialog-card.webapp-payment-dialog");
    const toggle = dialog.locator(".balance-discount").getByRole("checkbox");
    const pay = dialog.locator(".payment-submit-button").last();
    const code = dialog.locator(".checkout-promo-input");
    const apply = dialog.locator(".checkout-promo-action .btn");
    const price = dialog.locator(".period-card.active .promo-price-pair b .animated-price");
    const failed = dialog.getByText("Сначала выберите тариф");
    await expect(toggle).toBeVisible();
    // The code comes before the balance, and stays when the balance is switched off and on.
    await code.fill("SAVE20");
    await apply.click();
    await expect(code).toHaveAttribute("readonly", "");
    await expect(price).toHaveAttribute("aria-label", "232 ₽");
    await expect(pay).toBeDisabled();
    for (const enabled of [true, false, true]) {
      await toggle.click();
      if (enabled) await expect(pay).toBeEnabled();
      else await expect(pay).toBeDisabled();
      await expect(price).toHaveAttribute("aria-label", "232 ₽");
      await expect(failed).toHaveCount(0);
    }
    // Closed with the code and the balance on, the window opens without an error.
    await dialog.getByRole("button", { name: "Закрыть", exact: true }).click();
    await expect(dialog).toHaveCount(0);
    await page.getByRole("button", { name: "Подарить", exact: true }).first().click();
    await expect(code).toHaveValue("SAVE20");
    await expect(price).toHaveAttribute("aria-label", "232 ₽");
    await expect(failed).toHaveCount(0);
    // Nothing is left to pay, so nothing is taken from the balance either.
    await dialog.locator(".checkout-promo-clear").click();
    await code.fill("DEMO100");
    await apply.click();
    await expect(code).toHaveAttribute("readonly", "");
    await expect(pay).toBeEnabled();
    await expect(dialog.locator(".balance-discount")).toHaveCount(0);
    await pay.click();
    await expect(page.locator(".gift-ready-title")).toBeVisible();
  });

  test(`a gift is paid from the balance with Stars selected at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`${GIFT_CHECKOUT}balance-recurring-methods&tgWebAppVersion=8.0`);
    const dialog = page.locator(".dialog-card.webapp-payment-dialog");
    const picker = dialog.locator(".payment-method-select-trigger");
    const balance = dialog.locator(".balance-discount");
    const pay = dialog.locator(".payment-submit-button").last();
    await expect(picker).toContainText("Telegram Stars");
    await balance.getByRole("checkbox").click();
    await expect(picker).toBeDisabled();
    await expect(pay).toContainText("290 ₽");
    await expect(pay).not.toContainText("⭐");
    // A code is counted again in the money of the balance.
    await dialog.locator(".checkout-promo-input").fill("SAVE20");
    await dialog.locator(".checkout-promo-action .btn").click();
    await expect(dialog.locator(".checkout-promo-input")).toHaveAttribute("readonly", "");
    await expect(pay).toContainText("232 ₽");
    await expect(pay).toBeEnabled();
    await pay.click();
    await expect(page.locator(".gift-ready-title")).toBeVisible();
  });
}
