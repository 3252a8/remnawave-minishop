import { expect, test, type Page } from "@playwright/test";

// Glass surfaces over the figures of the background, in the editor's preview: the menu from
// edge to edge stays in the round corners of the phone, and a section that comes in keeps
// its glass, so the figures never show through it.

const url = "/demo/runtime/app/?screen=admin&admin_section=appearance&theme_preview=dark";

async function openGlass(page: Page) {
  await page.goto(url);
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  const step = (name: string) => page.locator(`.cb-rail-item[data-step="${name}"]`).click();
  await step("surface");
  await page.locator('[data-kind="material"] [data-value="crystal"]').click();
  await step("nav");
  await page.locator('[data-kind="nav-format"] [data-value="bar"]').click();
  const app = page.frameLocator(".theme-preview-frame");
  await expect(app.locator('[data-material="crystal"]').first()).toBeAttached();
  return app;
}

test.describe("glass in the preview", () => {
  test.use({ viewport: { width: 1600, height: 1000 }, colorScheme: "dark" });

  test("the round corners of the phone cut the glass of the menu", async ({ page }) => {
    await openGlass(page);
    const box = (await page.locator(".cb-preview-screen").boundingBox())!;
    // The very corner of the screen's box is the body of the phone, as the middle of its side.
    const at = async (x: number, y: number) => {
      const shot = await page.screenshot({ clip: { x, y, width: 2, height: 2 } });
      return page.evaluate(async (data) => {
        const image = new Image();
        image.src = `data:image/png;base64,${data}`;
        await image.decode();
        const canvas = document.createElement("canvas");
        const context = canvas.getContext("2d")!;
        context.drawImage(image, 0, 0);
        return [...context.getImageData(0, 0, 1, 1).data].join();
      }, shot.toString("base64"));
    };
    const bottom = Math.floor(box.y + box.height) - 4;
    const body = await at(Math.round(box.x) - 5, Math.round(box.y + box.height / 2));
    await expect.poll(() => at(Math.ceil(box.x) + 3, bottom)).toBe(body);
    await expect.poll(() => at(Math.floor(box.x + box.width) - 5, bottom)).toBe(body);
  });

  test("a section comes in with its glass whole", async ({ page }) => {
    const app = await openGlass(page);
    await expect(app.locator(".home-layout")).toBeVisible();
    const least = app.locator("body").evaluate(
      (body) =>
        new Promise<number>((resolve) => {
          let opacity = 1;
          const from = performance.now();
          const look = () => {
            for (const screen of body.querySelectorAll(".content"))
              opacity = Math.min(opacity, Number(getComputedStyle(screen).opacity));
            if (performance.now() - from < 1500) requestAnimationFrame(look);
            else resolve(opacity);
          };
          look();
        })
    );
    await app.locator("nav").getByText("Бонусы").first().click();
    await expect(app.locator(".content").first()).toBeVisible();
    expect(await least).toBe(1);
  });
});
