import { expect, test, type Page } from "@playwright/test";

// Elements of a theme chosen one by one in the editor: raised buttons, brackets at the
// corners, tiles and crisp pixels of a picture, the garland over the background.

const shell = (page: Page) => page.frameLocator(".cb-editor iframe").locator('[data-part="shell"]');
const section = (page: Page, id: string) =>
  page.locator(`.cb-rail-item[data-step="${id}"]`).click();

test.beforeEach(async ({ page }) => {
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  await expect(shell(page)).toBeVisible();
});

test("a raised button keeps its height and sinks under a finger", async ({ page }) => {
  const button = shell(page).locator('[data-part-base="button"].btn-primary').first();
  const height = async () => (await button.boundingBox())!.height;
  const before = await height();
  await section(page, "buttons");
  await page.locator('.cb-option[data-value="raised"]').click();
  await expect(button).toHaveCSS("border-bottom-width", "5px");
  expect(await height()).toBeCloseTo(before, 0);
  await button.hover();
  await page.mouse.down();
  await expect(button).toHaveCSS("border-bottom-width", "2px");
  await expect(button).toHaveCSS("transform", "matrix(1, 0, 0, 1, 0, 2)");
  await page.mouse.move(2, 2);
  await page.mouse.up();
});

test("the corners take the width and the colour of the border", async ({ page }) => {
  await section(page, "shape");
  await page.getByRole("button", { name: "Уголки" }).click();
  await expect(shell(page)).toHaveAttribute("data-border-style", "corners");
  const card = shell(page).locator('[data-part="home.traffic"]').first();
  const bracket = () =>
    card.evaluate((node) => {
      const style = getComputedStyle(node, "::after");
      return [style.borderTopWidth, style.pointerEvents, getComputedStyle(node).borderTopWidth];
    });
  await expect.poll(bracket).toEqual(["2px", "none", "0px"]);
});

test("a picture lies in tiles of an exact width, pixel by pixel", async ({ page }) => {
  await section(page, "backdrop");
  await page.locator('.cb-option[data-value="media"]').click();
  await expect(page.getByText("Ширина плитки")).toHaveCount(0);
  await page.getByRole("button", { name: "Плиткой" }).click();
  await expect(page.getByText("Ширина плитки")).toBeVisible();
  await expect(page.getByText("Положение картинки")).toHaveCount(0);
  await page.getByRole("switch", { name: "Чёткие пиксели" }).click();
  const layer = () =>
    shell(page).evaluate((node) => {
      const style = getComputedStyle(node, "::before");
      return [style.backgroundRepeat, style.imageRendering, style.backgroundSize].join(" · ");
    });
  await expect.poll(layer).toMatch(/^repeat.* · pixelated · 96px/);
});

test("the garland hangs over the screens, takes no clicks and stands without motion", async ({
  page,
}) => {
  await section(page, "backdrop");
  await page.locator("[data-effect-add]").click();
  await page.getByRole("button", { name: "Гирлянда" }).click();
  const garland = shell(page).locator('[data-fall="garland"]');
  const light = () => garland.evaluate((node) => getComputedStyle(node, "::before").animationName);
  await expect(garland).toHaveCSS("pointer-events", "none");
  await expect(garland).toHaveCSS("animation-name", "none");
  await expect.poll(light).toBe("effect-garland");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect.poll(light).toBe("none");
  await expect(garland).toBeVisible();
});
