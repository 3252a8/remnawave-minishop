import { expect, test, type Page } from "@playwright/test";

// «Compact» says all in one card. Chosen in the editor it hides the blocks that would say the
// same beside it — in the same change, seen in the list — and another view gives them back.

const ADMIN = "/demo/runtime/app/?screen=admin&admin_section=appearance";
const SAID = ["traffic", "premium_traffic"];

async function open(page: Page) {
  await page.setViewportSize({ width: 1700, height: 1000 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(ADMIN);
  await page.locator(".appearance-library [data-theme-create]").click();
  const create = page.locator(".theme-create-dialog");
  await create.locator('.cb-option[data-value="dark"]').click();
  await create.locator("[data-theme-name]").fill("Compact");
  await create.locator("[data-create]").click();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  await page.locator('[data-expand="subscription"]').click();
}

const view = (page: Page, value: string) =>
  page.locator(`[data-panel="subscription"] [data-kind="variant"] [data-value="${value}"]`).click();
const eye = (page: Page, type: string) => page.locator(`[data-toggle="${type}"]`).first();
/** Which of the blocks the list shows as visible. */
const seen = (page: Page, types = [...SAID, "devices", "balance"]) =>
  page.locator('[data-section="home-order"]').evaluate(
    (list, wanted) =>
      wanted.filter((type) => {
        const row = list.querySelector(`.cb-blocks-row[data-block="${type}"]`)!;
        return !row.matches(".is-hidden") && !row.querySelector(".is-hidden");
      }),
    types
  );

test("the compact card hides what it says itself, another view brings it back", async ({
  page,
}) => {
  await open(page);
  const note = page.locator("[data-compact-note]");
  const app = page.frameLocator(".theme-preview-frame");
  const before = await seen(page);
  expect(before).toEqual(expect.arrayContaining(SAID));
  await expect(note).toHaveCount(0);

  await view(page, "compact");
  await expect.poll(() => seen(page)).toEqual([]);
  await expect(note).toHaveText(/\S{4,}/);
  await expect(app.locator('.home-sub-view[data-view="compact"]')).toBeVisible();
  await expect(app.locator('[data-part="home.traffic"]')).toHaveCount(0);
  await expect(app.locator(".home-sub-card .home-meter").first()).toBeVisible();

  // One «undo» takes both back.
  await page.locator("[data-section-undo] button").click();
  await expect.poll(() => seen(page)).toEqual(before);
  await expect(note).toHaveCount(0);

  // Walking through the views: what the compact card hid comes back.
  await view(page, "compact");
  await expect.poll(() => seen(page)).toEqual([]);
  await view(page, "ring");
  await expect.poll(() => seen(page)).toEqual(before);

  // What the owner hid stays hidden, what the owner showed beside the card stays shown.
  await eye(page, "traffic").click();
  await view(page, "compact");
  await eye(page, "premium_traffic").click();
  await expect.poll(() => seen(page)).toEqual(["premium_traffic"]);
  await expect(note).toHaveCount(0);
  await view(page, "ring");
  await expect.poll(() => seen(page)).toEqual(before.filter((type) => type !== "traffic"));
});
