import { expect, test } from "@playwright/test";

// Looks of the theme contract (docs/features/theme-contract.md, «Виды элементов»):
// a theme built from settings puts its choice on the shell and loads only the look
// sheets it uses; a theme without settings gets nothing.
test("a theme built from settings carries its looks on the shell", async ({ page }) => {
  const sheets: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/webapp-looks/")) sheets.push(new URL(request.url()).pathname);
  });
  await page.goto("/demo/runtime/home?theme_preview=windows95");
  const shell = page.locator(".app-shell");
  await expect(shell).toHaveAttribute("data-look-surface", "win95");
  // The core's own step of the spacing: no density of its own on the shell.
  await expect(shell).not.toHaveAttribute("data-density", /compact|relaxed/);
  await expect(page.locator("html")).toHaveAttribute("data-look-surface", "win95");
  await expect(page.locator('link[data-look-css="win95"]')).toHaveCount(1);
  // The look draws the Windows 95 desktop: the teal page of the theme's tokens.
  await expect
    .poll(() => shell.evaluate((el) => getComputedStyle(el).getPropertyValue("--bg").trim()))
    .toBe("#008080");
  expect(sheets).toEqual(["/webapp-looks/win95.css"]);

  await page.goto("/demo/runtime/home?theme_preview=dark");
  await expect(page.locator(".app-shell")).not.toHaveAttribute("data-look-surface");
  await expect(page.locator("html")).not.toHaveAttribute("data-look-surface");
  await expect(page.locator("link[data-look-css]")).toHaveCount(0);
});

test("a card block names its primitive", async ({ page }) => {
  await page.goto("/demo/runtime/home");
  const subscription = page.locator('[data-part="home.subscription"]');
  await expect(subscription).toHaveAttribute("data-part-base", "card");
  expect(await page.locator('[data-part-base="card"]').count()).toBeGreaterThan(
    await page.locator('[data-part="card"]').count()
  );
});

test("a look of core.looks wins over the inherited Windows 95 look where they meet", async ({
  page,
}) => {
  // win95 and ascii are inherited looks: their sheets lie in core.base, after the core's
  // own styles. A look drawn in core.looks (a later layer) wins over them whatever the
  // specificity, so a theme mixing both gets the newer look on the elements they share.
  await page.goto("/demo/runtime/home?theme_preview=windows95");
  const card = page.locator('[data-part="home.subscription"]');
  const border = () => card.evaluate((el) => getComputedStyle(el).borderTopColor);
  await expect.poll(border).toBe("rgb(255, 255, 255)");
  await page.addStyleTag({
    content:
      '@layer core.looks { [data-look-surface="win95"] [data-part-base="card"] { border-top-color: rgb(1, 2, 3) } }',
  });
  await expect.poll(border).toBe("rgb(1, 2, 3)");
});

for (const base of ["dark", "windows95", "ascii"])
  test(`the key that removes a device stands inside its card: ${base}`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(`/demo/runtime/devices?mock=devices&theme_preview=${base}`);
    const cards = page.locator(".device-card:has(.device-disconnect-button)");
    await expect(cards.first()).toBeVisible();
    await expect(page.locator("html[data-look-pending]")).toHaveCount(0);
    const places = await cards.evaluateAll((nodes) =>
      nodes.map((card) => {
        const edge = card.getBoundingClientRect();
        const key = card.querySelector(".device-disconnect-button")!.getBoundingClientRect();
        const rename = card.querySelector(".device-name-row .btn")?.getBoundingClientRect();
        const middle = (rect: DOMRect) => (rect.top + rect.bottom) / 2;
        return {
          inside: key.bottom <= edge.bottom && key.top >= edge.top && key.right <= edge.right,
          level: rename ? Math.abs(middle(key) - middle(rename)) : 0,
        };
      })
    );
    expect(places.length).toBeGreaterThan(0);
    expect(places.every((place) => place.inside)).toBe(true);
    // ASCII has the key in the flow of the card, the others in the corner beside «Rename».
    if (base !== "ascii")
      expect(Math.max(...places.map((place) => place.level))).toBeLessThanOrEqual(2);
  });
