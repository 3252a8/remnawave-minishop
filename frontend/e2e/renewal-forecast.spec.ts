import { expect, test } from "@playwright/test";

test("the renewal forecast compares past months with what they brought", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto("/demo/runtime/admin/stats?theme_preview=dark");
  await page.locator(".forecast-details").click();
  const table = page
    .getByRole("dialog", { name: "Чистый доход с продлений" })
    .getByRole("table", { name: "Прошлые месяцы" });
  await expect(table.getByRole("columnheader")).toHaveText(["Месяц", "Ожидалось", "Получено"]);
  const rows = table.locator("tbody tr");
  await expect(rows).toHaveCount(3);
  await expect(rows.first().locator("td")).toHaveText([/24.600/, /29.150/]);
  const fits = await table.evaluate((node) => node.scrollWidth <= node.parentElement!.clientWidth);
  expect(fits).toBe(true);
});
