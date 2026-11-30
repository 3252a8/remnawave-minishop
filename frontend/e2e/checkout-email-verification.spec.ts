import { expect, test } from "@playwright/test";

for (const width of [390, 1440]) {
  test(`checkout keeps the order through email verification at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/checkout?plan=standard&months=3&mock=checkout-email");
    const pay = page.getByRole("button", { name: "Оплатить", exact: true });
    await pay.click();
    const address = page.locator(".webapp-link-email-dialog");
    await expect(address).toBeVisible();
    await address.locator("input").fill("customer@example.test");
    await address.getByRole("button", { name: /Отправить код/ }).click();
    const code = page.locator(".webapp-link-email-code-dialog");
    await expect(code).toBeVisible();
    await code.locator('input[autocomplete="one-time-code"]').fill("123456");
    await expect(code).toBeHidden();
    await expect(address).toBeHidden();
    await expect(page.getByRole("combobox", { name: "Способ оплаты" })).toContainText(
      "CloudPayments"
    );
    await expect(page.getByRole("button", { name: /^Оплатить.*550/ })).toBeVisible();
  });
}
