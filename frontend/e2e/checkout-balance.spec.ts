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
