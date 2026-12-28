import { expect, test, type FrameLocator, type Locator, type Page } from "@playwright/test";

// No setting of «Order» is silent: on every screen, for a phone and for a computer, each
// row of the theme editor is opened and each of its widths and views is chosen. The block is
// seen in the preview — by an example when the demo's customer has nothing for it — in the
// width chosen, and its picture changes. A row that offers no such setting says why.

const ADMIN = "/demo/runtime/app/?screen=admin&admin_section=appearance";
type Device = "phone" | "desktop";

async function open(page: Page, screen: string, device: Device): Promise<FrameLocator> {
  page.setDefaultTimeout(15_000);
  await page.setViewportSize({ width: 1700, height: 1000 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(ADMIN);
  await page.locator(".appearance-library [data-theme-create]").click();
  const create = page.locator(".theme-create-dialog");
  await create.locator('.cb-option[data-value="dark"]').click();
  await create.locator("[data-theme-name]").fill("Order");
  await create.locator("[data-create]").click();
  await page.locator(`.cb-rail-item[data-step="${screen}"]`).click();
  await turn(page, device);
  const app = page.frameLocator(".theme-preview-frame");
  await expect(app.locator(".app-shell")).toBeVisible();
  return app;
}

async function turn(page: Page, device: Device) {
  await page
    .locator(".cb-preview-devices button")
    .nth(device === "phone" ? 0 : 1)
    .click();
  await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", device);
}

/** The picture of a block once it stands still; the demo's logo turns, its place does not. */
async function picture(cell: Locator): Promise<string> {
  let before = "";
  await expect
    .poll(
      async () => {
        const shot = await cell.screenshot({
          animations: "disabled",
          timeout: 3000,
          mask: [cell.locator(".home-logo-slot")],
        });
        const now = shot.toString("base64");
        const same = now === before;
        before = now;
        return same;
      },
      { intervals: [60, 120, 200, 300], timeout: 20_000 }
    )
    .toBe(true);
  return before;
}

/** The share of the row a block is drawn in, in sixths of the grid. */
const share = (cell: Locator) =>
  cell.evaluate((node) => {
    const [own, grid] = [node.getBoundingClientRect(), node.parentElement!.getBoundingClientRect()];
    const gap = parseFloat(getComputedStyle(node.parentElement!).columnGap) || 0;
    return own.height > 2 ? Math.round(((own.width + gap) / (grid.width + gap)) * 60) / 10 : 0;
  });

for (const device of ["phone", "desktop"] as const)
  for (const screen of ["home", "devices", "bonuses", "settings", "support"])
    test(`${screen}, ${device}: every width and view of a row shows`, async ({ page }) => {
      test.setTimeout(420_000);
      const app = await open(page, screen, device);
      // A place of its own for the blocks: the preview draws them in cells from the start.
      await page.locator('[data-home-tab="screen"]').click();
      await page.locator('[data-kind="align"] .cb-option[data-value="center"]').click();
      await page.locator('[data-home-tab="order"]').click();
      const list = page.locator('[data-section="home-order"], [data-section="screen-order"]');
      const types = await list
        .locator(".cb-blocks-row[data-block]")
        .evaluateAll((rows) => rows.map((row) => (row as HTMLElement).dataset.block!));
      expect(types.length).toBeGreaterThan(2);
      const silent: string[] = [];
      for (const type of types) {
        const expand = list.locator(`[data-expand="${type}"]`);
        // The menu is a row of «Navigation»; the group of buttons has a tab of its own.
        if (type === "menu" || type === "actions") continue;
        await expand.click();
        const panel = page.locator(`[data-panel="${type}"]`);
        if (await panel.locator("[data-block-show]").count())
          await panel.locator("[data-block-show]").click();
        if (await panel.locator("[data-block-off]").count()) {
          await expect(panel.locator("[data-block-off]")).toHaveText(/\S{4,}/);
          await expand.click();
          continue;
        }
        const cell = app.locator(`:is(.home-cell, .screen-cell)[data-block="${type}"]`);
        const kind = device === "phone" ? "phone-width" : "width";
        const widths = panel.locator(`[data-kind="${kind}"] .cb-option`);
        if (!(await widths.count()))
          await expect(panel.locator("[data-width-note]"), type).toHaveText(/\S{4,}/);
        const values = await widths.evaluateAll((cards) =>
          cards.map((card) => (card as HTMLElement).dataset.value!)
        );
        for (const value of [...values.slice(1), ...values.slice(0, 1)]) {
          await widths.and(page.locator(`[data-value="${value}"]`)).click();
          // In a whole row the button for more places is a part of the card of the places.
          const inCard = app.locator('[data-block="summary"] [data-preview-block="topup"]');
          await expect
            .poll(
              async () =>
                type === "topup" && value === "6" && (await inCard.isVisible()) ? 6 : share(cell),
              { timeout: 4000 }
            )
            .toBe(Number(value))
            .catch(async () => {
              const drawn = await share(cell).catch(() => "none");
              silent.push(`${type}: width ${value} is drawn as ${drawn}`);
            });
        }
        const views = panel.locator(
          ':is([data-kind="variant"], [data-kind="hero"], [data-kind="status-form"]) .cb-option'
        );
        // A logo standing first is drawn over the blocks.
        const shot = type === "logo" ? app.locator('[data-part="home.logo"]') : cell;
        for (const view of await views.all()) {
          if ((await view.getAttribute("aria-pressed")) === "true") continue;
          const name = await view.getAttribute("data-value");
          const before = await picture(shot).catch(() => "");
          if (!before) silent.push(`${type}: nothing is drawn before ${name}`);
          await view.click();
          await expect
            .poll(() => picture(shot).catch(() => before), { timeout: 25_000 })
            .not.toBe(before)
            .catch(() => silent.push(`${type}: ${name} changes nothing`));
        }
        await expand.click();
      }
      expect(silent).toEqual([]);
    });

const rowOf = (page: Page, type: string) => page.locator(`.cb-blocks-row[data-block="${type}"]`);
const panelOf = (page: Page, type: string) => page.locator(`[data-panel="${type}"]`);
const expand = (page: Page, type: string) =>
  page.locator(`[data-expand="${type}"]`).first().click();
const width = (page: Page, type: string, kind: "phone-width" | "width", value: string) =>
  panelOf(page, type).locator(`[data-kind="${kind}"] [data-value="${value}"]`).click();

test("an example stands only while the row is open, and is marked", async ({ page }) => {
  const app = await open(page, "home", "phone");
  // The tiles over it push the trial under the edge of the screen.
  await page.locator('[data-toggle="sections"]').click();
  const trial = app.locator('[data-part="home.trial"]');
  await expect(trial).toHaveCount(0);
  await expand(page, "trial");
  // Whole over the menu: the home screen of a phone scrolls inside a box of its own.
  const menuTop = async () =>
    (await app.locator('[data-part="nav"]:not(.home-sections)').boundingBox())!.y;
  const bottom = async () => {
    const box = await trial.boundingBox();
    return box ? box.y + box.height : Infinity;
  };
  await expect.poll(async () => (await bottom()) <= (await menuTop()) + 1).toBe(true);
  await expect(trial).toContainText("пример");
  await expand(page, "trial");
  await expect(trial).toHaveCount(0);
  // The customer's own card is not doubled by an example.
  await expand(page, "traffic");
  await expect(app.locator('[data-part="home.traffic"]').first()).toBeInViewport();
  await expect(app.locator('[data-part="home.traffic"]:visible')).toHaveCount(1);
});

test("«Buy devices» is there as in the demo, at the limit, as a block and in a view of a theme", async ({
  page,
}) => {
  const app = await open(page, "devices", "phone");
  const button = app.locator('.btn[data-webapp-action="open-device-topup"]');
  await expect(button).toBeVisible();
  await expect(button).toContainText("пример");
  await page.locator("[data-preview-state] button").first().click();
  await page.getByRole("option", { name: "Лимит устройств" }).click();
  await expect(button).toBeVisible();
  // At the limit the button is the way out, not «disconnect one».
  await expect(app.locator('[data-block="summary"], .devices-summary-card')).toContainText(
    "Увеличьте лимит"
  );
  await turn(page, "desktop");
  await expect(button).toBeVisible();
  // Half a row: a block of its own; the card of the places comes beside it in one press.
  await expand(page, "topup");
  await width(page, "topup", "phone-width", "3");
  const cell = app.locator('.screen-cell[data-block="topup"]');
  await expect.poll(() => share(cell)).toBe(3);
  await panelOf(page, "topup").locator('[data-row-partner="phone"] button').click();
  const summary = app.locator('.screen-cell[data-block="summary"]');
  await expect.poll(() => share(summary)).toBe(3);
  await expect
    .poll(async () => (await summary.boundingBox())!.y - (await cell.boundingBox())!.y)
    .toBeLessThan(2);
  await expect(panelOf(page, "topup").locator("[data-row-partner]")).toHaveCount(0);
  // A starting layout puts the button back into the card of the places; its eye takes it away.
  await page.locator('[data-section="screen-presets"] [data-value="stage"]').click();
  const inCard = app.locator(
    '.devices-places-card .btn[data-webapp-action="open-device-topup"][data-preview-block="topup"]'
  );
  await expect(inCard).toBeVisible();
  await expect(button).toHaveCount(1);
  await page.locator('[data-toggle="topup"]').first().click();
  await expect(button).toHaveCount(0);
});

test("the sections as tiles: with any menu when shown, always without one", async ({ page }) => {
  const app = await open(page, "home", "phone");
  const tiles = app.locator(".home-sections");
  await expect(page.locator('[data-toggle="sections"]')).toHaveAttribute("aria-pressed", "true");
  await expect(tiles).toHaveCount(0);
  await page.locator('[data-toggle="sections"]').click();
  await expect(tiles).toBeVisible();
  await expect(app.locator('.bottom-nav, [data-part="nav"]').first()).toBeVisible();
  await turn(page, "desktop");
  await expect(tiles).toBeVisible();
  await page.locator('[data-toggle="sections"]').click();
  await expect(tiles).toHaveCount(0);
  // Without a menu on a phone they stand there and cannot be hidden; a computer has its own.
  await page.locator('.cb-rail-item[data-step="nav"]').click();
  await page.locator('[data-section="nav-format"] [data-value="launcher"]').click();
  await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", "phone");
  await expect(tiles).toBeVisible();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  await expect(page.locator('[data-toggle="sections"]')).toHaveCount(0);
  await expect(rowOf(page, "sections")).toContainText("вместо меню");
  await expand(page, "sections");
  const panel = panelOf(page, "sections");
  await expect(panel.locator('[data-kind="width"]')).toHaveCount(0);
  await panel.getByRole("switch").click();
  await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", "desktop");
  await expect(tiles).toBeVisible();
  await width(page, "sections", "width", "3");
  await expect.poll(() => share(app.locator('.home-cell[data-block="sections"]'))).toBe(3);
});

test("a hidden block and one said elsewhere give a reason instead of settings", async ({
  page,
}) => {
  const app = await open(page, "home", "phone");
  await expand(page, "balance");
  await expect(panelOf(page, "balance").locator("[data-widths]")).toHaveCount(0);
  await panelOf(page, "balance").locator("[data-block-show]").click();
  await expect(app.locator('[data-part="home.balance"]')).toBeInViewport();
  await expect(panelOf(page, "balance").locator("[data-widths]")).toBeVisible();
  await expand(page, "subscription");
  // The part of the traffic switched off takes its block too.
  await page
    .locator('[data-section="subscription-parts"] .cb-row')
    .filter({ hasText: "Обычный трафик" })
    .getByRole("button", { name: "Скрыть" })
    .click();
  await expect(rowOf(page, "traffic")).toContainText("Выключен ниже");
  await expand(page, "traffic");
  await expect(panelOf(page, "traffic").locator("[data-block-off]")).toBeVisible();
  await expect(panelOf(page, "traffic").locator("[data-widths]")).toHaveCount(0);
});

test("a setting of one device turns the preview to it", async ({ page }) => {
  await open(page, "home", "phone");
  const device = page.locator(".cb-preview");
  await page.locator('[data-section="home-order"]').getByRole("switch").first().click();
  await expect(device).toHaveAttribute("data-device", "desktop");
  // The phone's list is the first.
  await expand(page, "traffic");
  await expect(device).toHaveAttribute("data-device", "phone");
  await page.locator('[data-section="home-order-desktop"] [data-expand="traffic"]').click();
  await expect(device).toHaveAttribute("data-device", "desktop");
  await page.locator('.cb-rail-item[data-step="nav"]').click();
  await page.locator('[data-section="nav-format"] [data-value="bar"]').click();
  await expect(device).toHaveAttribute("data-device", "phone");
});

test("«Position» says when the blocks leave it no room", async ({ page }) => {
  await open(page, "home", "desktop");
  await page.locator('[data-home-tab="screen"]').click();
  await page.locator('[data-kind="align"] [data-value="start"]').click();
  await expect(page.locator("[data-align-full]")).toHaveText(/\S{4,}/);
  await page.locator('.cb-rail-item[data-step="devices"]').click();
  await page.locator('[data-home-tab="screen"]').click();
  await page.locator('[data-kind="align"] [data-value="center"]').click();
  await expect(page.locator("[data-align-full]")).toHaveCount(0);
});
