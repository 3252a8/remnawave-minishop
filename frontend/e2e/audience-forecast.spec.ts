import { expect, test, type Page } from "@playwright/test";

const STATS = "/demo/runtime/admin/stats?theme_preview=dark";
const chart = (page: Page) => page.locator('[data-stats-chart="audience"]');
const toggle = (page: Page) => page.locator("[data-stats-audience-forecast]");

test("the audience chart continues paid users for 30 days", async ({ page }) => {
  await page.goto(STATS);
  const readout = chart(page).locator(".admin-revenue-svg-frame");
  await expect(toggle(page)).toHaveAttribute("aria-pressed", "false");
  await expect(readout).not.toContainText("≈");

  await toggle(page).click();
  await expect(toggle(page)).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator('[data-stats-audience-segment="paid"]')).toHaveAttribute(
    "aria-pressed",
    "true"
  );
  await expect(readout).toContainText(/≈ \d+/);
  await expect(readout).toContainText(/\d+–\d+/);

  await chart(page).getByRole("button", { name: "Как рассчитано" }).click();
  const dialog = page.getByRole("dialog", { name: "Прогноз на 30 дней" });
  await expect(dialog).toContainText("Платных сейчас");
  await expect(dialog).toContainText(/В 9 случаях из 10 не больше\s*\d+%/);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);

  await toggle(page).click();
  await expect(toggle(page)).toHaveAttribute("aria-pressed", "false");
  await expect(readout).not.toContainText("≈");
});

test("the forecast needs a step shorter than a year and leaves with the paid filter", async ({
  page,
}) => {
  await page.goto(STATS);
  await toggle(page).click();
  await page.locator('[data-stats-audience-segment="trial"]').click();
  await expect(toggle(page)).toHaveAttribute("aria-pressed", "false");

  await chart(page).getByRole("tab", { name: "По годам", exact: true }).click();
  await expect(toggle(page)).toBeDisabled();
  await chart(page).getByRole("tab", { name: "По неделям", exact: true }).click();
  await expect(toggle(page)).toBeEnabled();
});

test("the forecast does not move the chart on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto(STATS);
  await expect(chart(page).locator("canvas").first()).toBeVisible();
  const offset = () =>
    chart(page).evaluate(
      (node) =>
        node.querySelector(".admin-revenue-svg-frame")!.getBoundingClientRect().top -
        node.getBoundingClientRect().top
    );
  const before = await offset();
  await toggle(page).click();
  await expect(toggle(page)).toHaveAttribute("aria-pressed", "true");
  expect(await offset()).toBeCloseTo(before, 0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});
