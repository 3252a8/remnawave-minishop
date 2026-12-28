import { expect, test, type Page } from "@playwright/test";

// The shop's logo set in the theme editor: the preview draws it at once, without a new
// frame, and a glass figure of the library may be one.

const url = "/demo/runtime/app/?screen=admin&admin_section=appearance&theme_preview=dark";
const picture =
  '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="40"><path fill="#f00" d="M0 0h80v40H0z"/></svg>';

async function openLogo(page: Page) {
  await page.goto(url);
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  const card = page.locator('[data-section="logo"]');
  if (!(await card.isVisible()))
    await page.locator('[data-block="logo"] [aria-expanded="false"]').last().click();
  await expect(card).toBeVisible();
  return card;
}

const shown = (page: Page) =>
  page.frameLocator(".theme-preview-frame").locator('[data-part="home.logo"] img').first();

test.describe("the logo in the theme editor", () => {
  test.use({ viewport: { width: 1440, height: 900 }, colorScheme: "dark" });

  test("an uploaded logo is drawn in the preview at once", async ({ page }) => {
    const card = await openLogo(page);
    const logo = shown(page);
    await expect(logo).toBeVisible();
    const before = await logo.getAttribute("src");
    await card.locator("[data-logo-upload]").setInputFiles({
      name: "logo.svg",
      mimeType: "image/svg+xml",
      buffer: Buffer.from(picture),
    });
    const own = card.locator(".theme-logo-picture > img").first();
    await expect(own).toHaveAttribute("src", /^data:image\/png/);
    const saved = await own.getAttribute("src");
    expect(saved).not.toBe(before);
    await expect(logo).toHaveAttribute("src", saved!);
    await expect.poll(() => logo.evaluate((node: HTMLImageElement) => node.naturalWidth)).toBe(80);
  });

  test("a glass figure becomes the logo, a drawing says why not", async ({ page }) => {
    const card = await openLogo(page);
    const logo = shown(page);
    const before = await logo.getAttribute("src");
    await card.locator("[data-logo-library]").click();
    const library = page.locator(".media-dialog");
    await library.locator('[data-media-tab="pictures"]').click();
    await expect(library.locator("[data-media-off]")).toContainText("выберите фигуру");
    await library.locator('[data-media-tab="figures"]').click();
    await expect(library.locator("[data-media-off]")).toHaveCount(0);
    await library.locator('[data-picture="builtin:shield"]').click();
    await library.locator("[data-media-choose]").click();
    await expect(library).toHaveCount(0);
    await expect(logo).not.toHaveAttribute("src", before!);
    // The large file, as wide as the demo keeps an upload.
    await expect
      .poll(() => logo.evaluate((node: HTMLImageElement) => node.naturalWidth))
      .toBe(1024);
  });
});
