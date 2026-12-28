import { test, expect, type FrameLocator, type Page } from "@playwright/test";

// The home screen from blocks (docs/features/theme-contract.md, `screens.cabinet.home`):
// in the theme editor the view of the subscription, the order of the blocks and the
// computer's columns change the real Mini App of the preview.
const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

function preview(page: Page): FrameLocator {
  return page.frameLocator(".theme-preview-frame");
}

async function openHome(page: Page) {
  await page.goto(url);
  await page.locator(".appearance-library [data-theme-create]").click();
  const create = page.locator(".theme-create-dialog");
  await create.locator('.cb-option[data-value="dark"]').click();
  await create.locator("[data-theme-name]").fill("Blocks");
  await create.locator("[data-create]").click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-theme-editor", "blocks");
  await page.locator('.cb-rail-item[data-step="home"]').click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", "home");
}

test.describe("home screen from blocks", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("a view of the subscription comes with its sheet and its code", async ({ page }) => {
    const sheets: string[] = [];
    page.on("request", (request) => {
      if (request.url().includes("/webapp-looks/")) sheets.push(new URL(request.url()).pathname);
    });
    await openHome(page);
    const app = preview(page);
    const shell = app.locator(".app-shell");
    await expect(shell).toBeVisible();
    await expect(app.locator(".home-sub-view")).toHaveCount(0);

    await page.locator('[data-expand="subscription"]').click();
    await page.locator('[data-panel="subscription"] .cb-option[data-value="plate"]').click();
    await expect(app.locator("html")).toHaveAttribute("data-home-view", "plate");
    const view = app.locator('.home-sub-view[data-view="plate"]');
    await expect(view.locator(".home-large-figure b")).toHaveText(/\S/);
    // The block of the traffic stays, and the view does not say it again.
    await expect(app.locator('[data-part="home.traffic"]')).toHaveCount(1);
    await expect(view.locator(".home-meter")).toHaveCount(0);
    // The sheet is drawn: the view's root is a container, as the window's is.
    await expect
      .poll(() => view.evaluate((node) => getComputedStyle(node).containerType))
      .toBe("inline-size");
    expect(sheets).toContain("/webapp-looks/home-plate.css");

    // The card is the core's own drawing: no sheet; only the theme decides, not the shop.
    await page.locator('[data-panel="subscription"] .cb-option[data-value="card"]').click();
    await expect(app.locator("html")).toHaveAttribute("data-home-view", "card");
    await expect(app.locator(".home-sub-view")).toHaveCount(0);
    await expect(app.locator('[data-part="home.traffic"]')).toHaveCount(1);
    // The choice stays when a block is hidden and shown again, and is no difference: the
    // base draws the same.
    const differs = page.locator("[data-differs]");
    const traffic = page.locator('[data-section="home-order"] [data-toggle="traffic"]');
    await expect(differs).toHaveCount(0);
    await traffic.click();
    await expect(differs).toHaveCount(1);
    await expect(app.locator('[data-part="home.traffic"]')).toHaveCount(0);
    await traffic.click();
    await expect(app.locator('[data-part="home.traffic"]')).toHaveCount(1);
    await expect(app.locator("html")).toHaveAttribute("data-home-view", "card");
    await expect(differs).toHaveCount(0);
  });

  test("the order of the blocks and the computer's columns", async ({ page }) => {
    await openHome(page);
    const app = preview(page);
    const order = page.locator('[data-section="home-order"] .cb-blocks-row[data-block]');
    await expect(order.first()).toHaveAttribute("data-block", "logo");
    // The main buttons go first, over the logo too.
    const actions = page.locator(
      '[data-section="home-order"] .cb-blocks-row[data-block="actions"]'
    );
    for (let step = 0; step < 10; step += 1) await actions.locator('[data-move="up"]').click();
    await expect(order.first()).toHaveAttribute("data-block", "actions");
    await expect(app.locator(".home-bottom > .home-cell").first()).toHaveAttribute(
      "data-block",
      "actions"
    );
    // They cannot be hidden: a pin stands in place of the eye.
    await expect(actions.locator("[data-toggle]")).toHaveCount(0);

    const traffic = page.locator(
      '[data-section="home-order"] .cb-blocks-row[data-block="traffic"]'
    );
    await traffic.locator("[data-toggle]").click();
    await expect(traffic.locator("[data-toggle]")).toHaveAttribute("aria-pressed", "true");
    await expect(app.locator('[data-part="home.traffic"]')).toHaveCount(0);

    await page
      .locator('[data-section="home-order"] .cb-row')
      .filter({ hasText: "Отдельно для компьютера" })
      .getByRole("switch")
      .click();
    await expect(page.locator('[data-section="home-order-desktop"]')).toBeVisible();
    await page.locator(".cb-preview-devices button").nth(1).click();
    await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", "desktop");
    // A computer's own arrangement: the home screen is wide, its blocks half a row.
    await expect(app.locator(".home-layout[data-home-wide]")).toHaveCount(1);
    await expect(app.locator('.home-cell[data-block="subscription"]')).toHaveAttribute(
      "data-width",
      "3"
    );
  });

  test("the menu of a phone moves to the top", async ({ page }) => {
    await openHome(page);
    await page.locator('.cb-rail-item[data-step="nav"]').click();
    await page
      .locator('[data-section="nav-look"]')
      .getByRole("button", { name: "Сверху", exact: true })
      .click();
    const app = preview(page);
    await expect(app.locator(".app-shell")).toHaveAttribute("data-nav-place", "top");
    const nav = app.locator(".bottom-nav");
    await expect
      .poll(() => nav.evaluate((node) => node.getBoundingClientRect().top))
      .toBeLessThan(80);
  });
});

test.describe("«Bonuses» and «Settings» from blocks", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("the editor orders the blocks of «Bonuses» and hides the codes in «Settings»", async ({
    page,
  }) => {
    await openHome(page);
    const app = preview(page);

    await page.locator('.cb-rail-item[data-step="bonuses"]').click();
    await expect(page.locator(".theme-preview-frame")).toHaveAttribute("data-screen", "invite");
    const referrals = page.locator(
      '[data-section="screen-order"] .cb-blocks-row[data-block="referrals"]'
    );
    await referrals.locator('[data-move="up"]').click();
    await referrals.locator('[data-move="up"]').click();
    // Nothing of «Bonuses» is hidden: a pin stands in place of the eye; a plugin's block has one.
    const eyes = page.locator('[data-section="screen-order"] [data-toggle]');
    await expect(eyes).toHaveCount(1);
    await expect(eyes).toHaveAttribute("data-toggle", "plugin.demo.entry");
    // «Bonuses» is loaded on demand in the preview.
    await expect(app.locator("#invite-gifts")).toBeVisible({ timeout: 15000 });
    const top = (selector: string) =>
      app.locator(selector).evaluate((node) => node.getBoundingClientRect().top);
    await expect
      .poll(async () => (await top("#invite-referrals")) < (await top("#invite-gifts")))
      .toBe(true);

    await page.locator('.cb-rail-item[data-step="settings"]').click();
    await expect(page.locator(".theme-preview-frame")).toHaveAttribute("data-screen", "settings");
    await expect(app.locator('[data-part="settings.profile"]')).toHaveCount(1);
    const profile = page.locator(
      '[data-section="screen-order"] .cb-blocks-row[data-block="profile"]'
    );
    await profile.locator("[data-toggle]").click();
    await expect(app.locator('[data-part="settings.profile"]')).toHaveCount(0);
    // The general group cannot be hidden.
    const general = page.locator(
      '[data-section="screen-order"] .cb-blocks-row[data-block="general"]'
    );
    await expect(general.locator("[data-toggle]")).toHaveCount(0);

    // «Support» is arranged as the others now: its starting layouts on top.
    await page.locator('.cb-rail-item[data-step="support"]').click();
    await expect(page.locator('[data-section="screen-presets"]')).toBeVisible();
  });
});
