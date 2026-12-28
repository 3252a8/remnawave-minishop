import { test, expect } from "@playwright/test";

// The state of the customer and the screen on the shell and on <html> (theme contract,
// shell_states): what themes style by, instead of reading the page's text.
const CASES = [
  { mock: "", sub: "active", traffic: "ok" },
  { mock: "balance-recurring-trial", sub: "trial" },
  { mock: "no-subscription", sub: "none" },
  { mock: "depleted", traffic: "depleted" },
];

for (const { mock, sub, traffic } of CASES) {
  test(`the shell says the state of ${mock || "the demo customer"}`, async ({ page }) => {
    await page.goto(`/demo/runtime/app/${mock ? `?mock=${mock}` : ""}`);
    const shell = page.locator(".app-shell");
    const root = page.locator("html");
    await expect(shell).toHaveAttribute("data-screen", "home");
    for (const node of [shell, root]) {
      if (sub) await expect(node).toHaveAttribute("data-sub", sub);
      if (traffic) await expect(node).toHaveAttribute("data-traffic", traffic);
    }
  });
}

test("the screen follows the menu, on the shell and on <html>", async ({ page }) => {
  await page.goto("/demo/runtime/app/");
  await page.locator('.bottom-nav button[data-part="nav.item"]').nth(2).click();
  const screen = await page.locator(".app-shell").getAttribute("data-screen");
  expect(screen).not.toBe("home");
  await expect(page.locator("html")).toHaveAttribute("data-screen", screen!);
});
