import { expect, test } from "@playwright/test";

// The editor points at a block of the previewed window (`&focus=`): the window opens the
// step with that block and marks it. Without it, as in the Mini App, nothing is marked.

const preview = (scenario: string, focus = "") =>
  `/demo/runtime/app/?checkout_preview=${encodeURIComponent(
    JSON.stringify({ based_on: "steps", flow: "steps", scenarios: {} })
  )}&scenario=${scenario}${focus && `&focus=${focus}`}`;

test("a window by steps opens the step of the block the editor points at", async ({ page }) => {
  for (const [scenario, type, step] of [
    ["first_purchase", "periods", "period"],
    ["first_purchase", "methods", "payment"],
    ["tariff_change", "strategy", "payment"],
  ]) {
    await page.goto(preview(scenario, type));
    const marked = page.locator(".checkout [data-focused]");
    await expect(marked).toHaveAttribute("data-block", type);
    await expect(
      page.locator(`.co-step[data-step="${step}"]`).locator("[data-focused]")
    ).toHaveCount(1);
  }
  // The steps still belong to the owner afterwards.
  await page.locator(".checkout .co-back").click();
  await expect(page.locator(".co-step")).toHaveAttribute("data-step", "tariff");
});

test("a window nobody points at starts with its first step", async ({ page }) => {
  await page.goto(preview("first_purchase"));
  await expect(page.locator(".co-step")).toHaveAttribute("data-step", "tariff");
  await expect(page.locator("[data-focused]")).toHaveCount(0);
});
