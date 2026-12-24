import { expect, test } from "@playwright/test";
import { expectSubscriptionAlignment } from "./fixtures/home-announcement";

test("maintenance uses the appearance saved in server status settings", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2030-01-03T12:00:00Z"));
  await page.goto("/demo/runtime/admin/settings/system/server_status");
  const provider = page.locator('[data-settings-anchor="settings-field:SERVER_STATUS_PROVIDER"]');
  await provider.getByRole("combobox").click();
  await page.getByRole("option", { name: /Uptime Kuma/i }).click();
  const url = page.locator('[data-settings-anchor$="SERVER_STATUS_KUMA_URL"]').getByRole("textbox");
  await page.setViewportSize({ width: 320, height: 700 });
  await url.fill("https://status.example.test/\nstatus/network");
  await expect(url).toHaveValue("https://status.example.test/status/network");
  expect(await url.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
  const field = page.locator(
    '[data-settings-anchor="settings-field:SERVER_STATUS_MAINTENANCE_APPEARANCE_JSON"]'
  );
  await field.getByRole("combobox").click();
  await page.getByRole("option", { name: "Успех", exact: true }).click();
  await page
    .getByRole("button", { name: /Сохранить/ })
    .last()
    .click();
  await expect(page.locator(".admin-header-actions").getByText(/Изменений:/)).toBeHidden();
  const banner = page
    .locator("article.announcement")
    .filter({ hasText: "Infrastructure maintenance" });
  for (const theme of ["light", "dark"]) {
    await page.goto(`/demo/runtime/home?mock=server-status&theme_preview=${theme}`);
    await expect(banner).toHaveAttribute("data-tone", "success");
    // One date with a time range and a short zone name, not two full timestamps and an IANA id.
    await expect(banner.locator(".copy small")).toHaveText(
      /^\d{1,2}\s\S+\s\d{2}:\d{2}\s?[–-]\s?\d{2}:\d{2}\s\S+$/
    );
    for (const width of [390, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await expectSubscriptionAlignment(banner);
    }
  }
});
