import { expect, test, type FrameLocator, type Locator, type Page } from "@playwright/test";

// The composition of the home screen (docs/features/theme-contract.md, `screens.cabinet.home`):
// in the theme editor the order, the widths on the grid of six columns and the layout of
// the buttons change the real Mini App of the preview; in the cabinet a theme's
// arrangement — and an older one — lays the blocks out.

const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";
const PHONE = { width: 390, height: 844 };

function preview(page: Page): FrameLocator {
  return page.frameLocator(".theme-preview-frame");
}

async function openHome(page: Page, query = "") {
  await page.goto(url + query);
  await page.locator(".appearance-library [data-theme-create]").click();
  const create = page.locator(".theme-create-dialog");
  await create.locator('.cb-option[data-value="dark"]').click();
  await create.locator("[data-theme-name]").fill("Grid");
  await create.locator("[data-create]").click();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", "home");
  await expect(preview(page).locator(".app-shell")).toBeVisible();
}

const box = async (locator: Locator) => (await locator.boundingBox())!;
/** 0 while the preview draws another device anew. */
const widthOf = async (locator: Locator) => (await locator.boundingBox())?.width ?? 0;
const row = (page: Page, block: string) =>
  page.locator(`[data-section="home-order"] .cb-blocks-row[data-block="${block}"]`);
const cells = (page: Page) =>
  preview(page)
    .locator(".home-bottom > .home-cell")
    .evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-block")));

type Device = "phone" | "desktop";
const widthCards = (page: Page, block: string, device: Device) =>
  page.locator(
    `[data-panel="${block}"] [data-kind="${device === "phone" ? "phone-width" : "width"}"] .cb-option`
  );

async function width(page: Page, block: string, value: string, device: Device = "phone") {
  await row(page, block).locator("[data-expand]").click();
  await widthCards(page, block, device)
    .and(page.locator(`[data-value="${value}"]`))
    .click();
  // The choice shows itself: the preview is of the device it is for.
  await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", device);
  await row(page, block).locator("[data-expand]").click();
}

test.describe("the composition of the home screen in the editor", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("moves the blocks by the arrows and by the handle", async ({ page }) => {
    await openHome(page);
    // The arrows: the subscription over the banners.
    await row(page, "subscription").locator('[data-move="up"]').click();
    await row(page, "subscription").locator('[data-move="up"]').click();
    await expect
      .poll(async () => {
        const order = await cells(page);
        return order.indexOf("subscription") < order.indexOf("banners");
      })
      .toBe(true);
    // The handle: the buttons dragged over the traffic.
    const handle = page
      .locator('[data-section="home-order"] .cb-blocks-item')
      .filter({ has: page.locator('.cb-blocks-row[data-block="actions"]') })
      .locator(".ui-sortable-handle");
    await handle.dragTo(row(page, "traffic"), { targetPosition: { x: 40, y: 4 } });
    await expect
      .poll(async () => {
        const order = await cells(page);
        return order.indexOf("actions") < order.indexOf("traffic");
      })
      .toBe(true);
  });

  test("puts two blocks of half a row side by side, and two buttons in a row", async ({ page }) => {
    await openHome(page);
    const app = preview(page);
    await row(page, "devices").locator("[data-toggle]").click();
    // The devices right after the traffic, both half a row.
    // Over the trial, the server status, the buttons and the premium traffic.
    for (let step = 0; step < 4; step += 1)
      await row(page, "devices").locator('[data-move="up"]').click();
    await width(page, "traffic", "3");
    await width(page, "devices", "3");
    const traffic = app.locator('.home-cell[data-block="traffic"]');
    const devices = app.locator('.home-cell[data-block="devices"]');
    await expect(traffic).toHaveAttribute("data-phone-width", "3");
    await expect(devices.locator('[data-part="home.devices"]')).toBeVisible();
    await expect
      .poll(async () => {
        const [a, b] = [await box(traffic), await box(devices)];
        return Math.abs(a.y - b.y) < 2 && b.x > a.x + a.width - 2;
      })
      .toBe(true);
    // A third is a computer's: the preview turns to it, and the phone keeps its half.
    await width(page, "devices", "2", "desktop");
    await expect(devices).toHaveAttribute("data-width", "2");
    await page.locator(".cb-preview-devices button").first().click();
    await expect(devices).toHaveAttribute("data-phone-width", "3");
    await expect
      .poll(async () => {
        const [a, b] = [await widthOf(devices), await widthOf(traffic)];
        return a > 0 && b > 0 && Math.abs(a - b) < 2;
      })
      .toBe(true);

    // «Two in a row»: the first two buttons on one line.
    await page.locator('[data-home-tab="buttons"]').click();
    await page
      .locator('[data-section="home-buttons-layout"] .cb-option[data-value="pair"]')
      .click();
    const buttons = app.locator('[data-part="home.actions"] > .btn');
    await expect(app.locator('[data-part="home.actions"]')).toHaveAttribute("data-layout", "pair");
    await expect
      .poll(async () => {
        const [a, b] = [await box(buttons.nth(0)), await box(buttons.nth(1))];
        return Math.abs(a.y - b.y) < 2 && b.x > a.x;
      })
      .toBe(true);
    // The tab shows every button of the group, also those the demo's customer has none of,
    // each marked «example»; the customer's own are not.
    // The demo's customer can always buy regular traffic, and premium only near its limit.
    const topup = app.locator(
      '[data-part="home.actions"] > [data-webapp-action="open-premium-topup"]'
    );
    await expect(topup).toBeVisible();
    await expect(topup.locator("[data-preview-example]")).toHaveText("пример");
    await expect(buttons.first().locator("[data-preview-example]")).toHaveCount(0);
    // The support button, shown and moved first after the main one.
    await page.locator('[data-section="home-buttons"] [data-toggle="support"]').click();
    await expect(buttons.filter({ hasText: "Поддержка" })).toHaveCount(1);
    // «Main and two» shows with three buttons or more, which the tab always has.
    await page
      .locator('[data-section="home-buttons-layout"] .cb-option[data-value="main_pair"]')
      .click();
    await expect
      .poll(async () => {
        const [a, b, c] = [
          await box(buttons.nth(0)),
          await box(buttons.nth(1)),
          await box(buttons.nth(2)),
        ];
        return a.width > b.width * 1.5 && Math.abs(b.y - c.y) < 2;
      })
      .toBe(true);
    // Another tab: the group of the demo's customer again.
    await page.locator('[data-home-tab="screen"]').click();
    await expect(topup).toHaveCount(0);
    await page.locator('[data-home-tab="buttons"]').click();

    // «Screen»: the blocks at the top, more air between them.
    await page.locator('[data-home-tab="screen"]').click();
    await page.locator('[data-section="home-align"] .cb-option[data-value="start"]').click();
    await expect(app.locator(".home-layout")).toHaveAttribute("data-align", "start");
    const gap = () => app.locator(".home-bottom").evaluate((node) => getComputedStyle(node).rowGap);
    const before = await gap();
    // The common spacing until «Own spacing» is on; then the screen's sliders.
    const spacing = page.locator('[data-section="home-spacing"]');
    await expect(spacing.locator(".cb-steps")).toHaveCount(0);
    await spacing.getByRole("switch").click();
    await page
      .locator('[data-section="home-spacing"] .cb-steps-labels button')
      .filter({ hasText: "40 px" })
      .first()
      .click();
    await expect.poll(gap).not.toBe(before);
    await expect.poll(gap).toBe("40px");
  });
});

test.describe("the shop's own choice and the theme's order of the buttons", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  // Stage G: «Compact home» of the shop moved into the themes as their view.
  test("a theme without a view of its own starts from the core's card", async ({ page }) => {
    await openHome(page);
    await expect(row(page, "subscription")).toContainText("Карточка");
    // Another change writes no view, the one chosen by name is written.
    const html = preview(page).locator("html");
    await row(page, "offers").locator("[data-toggle]").click();
    await expect(page.locator("[data-differs]")).toHaveCount(1);
    await expect(html).toHaveClass(/theme-key-grid/);
    await expect(html).not.toHaveAttribute("data-home-view", /./);
    await page.locator('[data-expand="subscription"]').click();
    await page.locator('[data-panel="subscription"] .cb-option[data-value="compact"]').click();
    await expect(html).toHaveAttribute("data-home-view", "compact");
    await page.locator('[data-panel="subscription"] .cb-option[data-value="card"]').click();
    await expect(html).toHaveAttribute("data-home-view", "card");
  });

  test("the theme's order of the buttons stands; the main one keeps its fill", async ({ page }) => {
    await openHome(page);
    const app = preview(page);
    await page.locator('[data-home-tab="buttons"]').click();
    await page
      .locator('[data-section="home-buttons-layout"] .cb-option[data-value="pair"]')
      .click();
    // Pay over the install button: the first in the preview, the install still the filled one.
    await page
      .locator('[data-section="home-buttons"] .cb-blocks-row[data-block="pay"] [data-move="up"]')
      .click();
    const buttons = app.locator('[data-part="home.actions"] > .btn');
    await expect(buttons.first()).toHaveAttribute("data-webapp-action", "open-payment");
    await expect(buttons.nth(1)).toHaveClass(/btn-primary/);
    // «Main and two»: the main one first, across the row.
    await page
      .locator('[data-section="home-buttons-layout"] .cb-option[data-value="main_pair"]')
      .click();
    await expect(buttons.first()).toHaveClass(/btn-primary/);
    await expect(buttons.first()).not.toHaveAttribute("data-webapp-action", "open-payment");
  });
});

test.describe("the order of the buttons and the traffic of two blocks", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("«In a column»: a button dragged to the top stands on top, the main one keeps the fill", async ({
    page,
  }) => {
    await openHome(page);
    const app = preview(page);
    await page.locator('[data-home-tab="buttons"]').click();
    const list = page.locator('[data-section="home-buttons"]');
    const handle = list
      .locator(".cb-blocks-item")
      .filter({ has: page.locator('.cb-blocks-row[data-block="pay"]') })
      .locator(".ui-sortable-handle");
    await handle.dragTo(list.locator('.cb-blocks-row[data-block="install"]'), {
      targetPosition: { x: 40, y: 4 },
    });
    await expect(list.locator(".cb-blocks-row[data-block]").first()).toHaveAttribute(
      "data-block",
      "pay"
    );
    // The subscription runs: «install» is the main one, filled, and stands second.
    const buttons = app.locator('[data-part="home.actions"] > .btn');
    await expect(app.locator('[data-part="home.actions"]')).not.toHaveAttribute("data-layout", /./);
    await expect(buttons.first()).toHaveAttribute("data-webapp-action", "open-payment");
    await expect(buttons.nth(1)).toHaveClass(/btn-primary/);
  });

  test("the regular and the premium traffic stand side by side, half a row each", async ({
    page,
  }) => {
    await openHome(page);
    const app = preview(page);
    await width(page, "traffic", "3");
    await width(page, "premium_traffic", "3");
    await row(page, "premium_traffic").locator("[data-expand]").click();
    await page.locator('[data-panel="premium_traffic"] .cb-option[data-value="ring"]').click();
    const regular = app.locator('.home-cell[data-block="traffic"]');
    const premium = app.locator('.home-cell[data-block="premium_traffic"]');
    await expect(premium.locator('[data-part="home.premium-traffic"]')).toHaveAttribute(
      "data-traffic-view",
      "ring"
    );
    await expect
      .poll(async () => {
        const [a, b] = [await box(regular), await box(premium)];
        return Math.abs(a.y - b.y) < 2 && b.x > a.x + a.width - 2;
      })
      .toBe(true);
    // The premium traffic is no longer a part of the regular one's cell.
    await expect(regular.locator('[data-part="home.premium-traffic"]')).toHaveCount(0);
  });

  test("«Two in a row» on a phone: a label takes two lines at most", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 780 });
    await page.addInitScript(() => {
      localStorage.setItem(
        "rw_webapp_theme_preview_v1",
        JSON.stringify({
          preview_key: "pair",
          expires_at: Date.now() + 3_600_000,
          catalog: {
            default_theme: "pair",
            themes: [
              {
                key: "pair",
                names: { ru: "pair" },
                enabled: true,
                tokens: {},
                looks: {},
                layout: { home: { buttons: { layout: "pair" } } },
              },
            ],
          },
        })
      );
    });
    await page.goto("/demo/runtime/home?theme_preview=pair");
    const buttons = page.locator('[data-part="home.actions"] > .btn');
    await expect(buttons.first()).toBeVisible();
    const lines = await buttons.evaluateAll((nodes) =>
      nodes.map((node) => {
        const range = document.createRange();
        const tops = new Set<number>();
        for (const child of node.childNodes)
          if (child.nodeType === Node.TEXT_NODE && child.textContent?.trim()) {
            range.selectNodeContents(child);
            for (const rect of range.getClientRects()) tops.add(Math.round(rect.top));
          }
        return tops.size;
      })
    );
    expect(Math.max(...lines)).toBeLessThanOrEqual(2);
  });
});

/** The cabinet in a theme whose entry the test gives, kept as a stored preview draft. */
async function cabinet(page: Page, entry: Record<string, unknown>) {
  await page.setViewportSize(PHONE);
  await page.addInitScript((own) => {
    localStorage.setItem(
      "rw_webapp_theme_preview_v1",
      JSON.stringify({
        preview_key: "grid",
        expires_at: Date.now() + 3_600_000,
        catalog: {
          default_theme: "grid",
          themes: [
            { key: "grid", names: { ru: "Grid" }, enabled: true, tokens: {}, looks: {}, ...own },
          ],
        },
      })
    );
  }, entry);
  await page.goto("/demo/runtime/home?theme_preview=grid");
  await expect(page.locator(".home-bottom")).toBeVisible();
}

test.describe("the width of a block for each device in the editor", () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  const pressed = (page: Page, block: string, device: Device) =>
    widthCards(page, block, device).and(page.locator('[aria-pressed="true"]'));

  test("what is pressed is what is drawn, and back leaves no difference", async ({ page }) => {
    await openHome(page);
    const app = preview(page);
    const differs = page.locator("[data-differs]");
    const cell = app.locator('.home-cell[data-block="banners"]');
    const share = async () => {
      const grid = await widthOf(app.locator(".home-bottom"));
      return ((await widthOf(cell)) / (grid || 1)).toFixed(1);
    };
    await row(page, "banners").locator("[data-expand]").click();
    const choose = (device: Device, value: string) =>
      widthCards(page, "banners", device)
        .and(page.locator(`[data-value="${value}"]`))
        .click();
    await expect(pressed(page, "banners", "phone")).toHaveAttribute("data-value", "6");
    await expect(pressed(page, "banners", "desktop")).toHaveAttribute("data-value", "6");
    // The pressed one again is no change.
    await choose("phone", "6");
    await expect(differs).toHaveCount(0);
    await choose("phone", "3");
    await expect.poll(share).toBe("0.5");
    await expect(row(page, "banners")).toContainText("телефон — половина, компьютер — весь ряд");
    await choose("desktop", "3");
    await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", "desktop");
    await expect.poll(share).toBe("0.5");
    await choose("phone", "6");
    await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", "phone");
    await expect.poll(share).toBe("1.0");
    await choose("desktop", "6");
    await expect(differs).toHaveCount(0);

    // A number half a computer's row stays as it was on the phone, and is shown so.
    await row(page, "traffic").locator("[data-expand]").click();
    await widthCards(page, "traffic", "desktop").nth(2).click();
    await expect(pressed(page, "traffic", "desktop")).toHaveAttribute("data-value", "3");
    await expect(pressed(page, "traffic", "phone")).toHaveAttribute("data-value", "6");
    await page.locator("[data-restore]").click();
    await expect(differs).toHaveCount(0);
    await expect(pressed(page, "traffic", "desktop")).toHaveAttribute("data-value", "6");
  });

  test("a saved width is the one the theme opens with", async ({ page }) => {
    await openHome(page);
    await width(page, "banners", "3");
    await width(page, "traffic", "2", "desktop");
    await page.locator("[data-save]").click();
    await expect(page.locator("[data-save]")).toBeDisabled();
    await page.locator("[data-editor-back]").click();
    await page.getByRole("button", { name: "Настроить «Grid»" }).click();
    await page.locator('.cb-rail-item[data-step="home"]').click();
    for (const [block, phone, desktop] of [
      ["banners", "3", "6"],
      ["traffic", "6", "2"],
    ]) {
      await row(page, block).locator("[data-expand]").click();
      await expect(pressed(page, block, "phone")).toHaveAttribute("data-value", phone);
      await expect(pressed(page, block, "desktop")).toHaveAttribute("data-value", desktop);
    }
    await expect(preview(page).locator('.home-cell[data-block="banners"]')).toHaveAttribute(
      "data-phone-width",
      "3"
    );
  });

  test("each list has its own line; a wide block says why it has none", async ({ page }) => {
    await openHome(page);
    await row(page, "logo").locator("[data-expand]").click();
    const logo = page.locator('[data-panel="logo"]');
    await expect(logo.locator("[data-width-note]")).toContainText("над блоками");
    await expect(logo.locator('[data-kind$="width"]')).toHaveCount(0);
    await row(page, "banners").locator("[data-expand]").click();
    await width(page, "traffic", "3");
    await page
      .locator('[data-section="home-order"] .cb-row')
      .filter({ hasText: "Отдельно для компьютера" })
      .getByRole("switch")
      .click();
    // Two lists now: the phone's stands first.
    await row(page, "banners").first().locator("[data-expand]").click();
    await expect(widthCards(page, "banners", "phone")).toHaveCount(2);
    await expect(widthCards(page, "banners", "desktop")).toHaveCount(0);
    await expect(row(page, "traffic").first()).toContainText("половина");
    const own = page.locator('[data-section="home-order-desktop"]');
    await own.locator('.cb-blocks-row[data-block="banners"] [data-expand]').click();
    const panel = own.locator('[data-panel="banners"]');
    await expect(panel.locator('[data-kind="phone-width"]')).toHaveCount(0);
    await panel.locator('[data-kind="width"] [data-value="4"]').click();
    await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", "desktop");
    await expect(preview(page).locator('.home-cell[data-block="banners"]')).toHaveAttribute(
      "data-width",
      "4"
    );
  });
});

test.describe("the composition of the home screen in the cabinet", () => {
  test("an arrangement of widths, a place and spacing", async ({ page }) => {
    await cabinet(page, {
      layout: {
        home: {
          order: ["logo", "subscription", "traffic", "actions"],
          // The premium traffic would stand under the traffic, between the two.
          hidden: ["premium_traffic"],
          width: { traffic: 3, actions: 3 },
          align: "start",
          spacing: { gap: 24 },
        },
      },
    });
    const traffic = page.locator('.home-cell[data-block="traffic"]');
    const actions = page.locator('.home-cell[data-block="actions"]');
    await expect(traffic.locator('[data-part="home.traffic"]')).toBeVisible();
    await expect(actions.locator('[data-part="home.actions"]')).toBeVisible();
    const [a, b] = [await box(traffic), await box(actions)];
    // On a phone the buttons, not a block of a number, take the whole row under the
    // traffic; the traffic, half a row beside them on a computer, fills its own then.
    const row = await box(page.locator(".home-bottom"));
    expect(Math.abs(a.width - row.width)).toBeLessThan(2);
    expect(b.y).toBeGreaterThan(a.y + a.height - 2);
    expect(Math.abs(b.width - row.width)).toBeLessThan(2);
    expect(
      await page.locator(".home-bottom").evaluate((node) => getComputedStyle(node).rowGap)
    ).toBe("24px");
    // At the top: the logo stands over the blocks right under it, no free space between.
    const logo = await box(page.locator('[data-part="home.logo"]'));
    // The first cell with something to show (the sections stand for a menu of tiles only).
    const first = await box(page.locator(".home-bottom > .home-cell:visible").first());
    expect(first.y - (logo.y + logo.height)).toBeLessThan(40);
  });

  test("an older arrangement is drawn as the same", async ({ page }) => {
    await cabinet(page, {
      layout: {
        home: { order: ["subscription", "actions"], hidden: ["offers"], logo_hidden: true },
      },
    });
    await expect(page.locator('[data-part="home.logo"]')).toHaveCount(0);
    const order = await page
      .locator(".home-bottom > .home-cell")
      .evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-block")));
    expect(order.indexOf("subscription")).toBeLessThan(order.indexOf("actions"));
    expect(order).not.toContain("offers");
    expect(order).not.toContain("devices");
  });

  test("a pair of buttons too narrow for two is a column", async ({ page }) => {
    await cabinet(page, { layout: { home: { buttons: { layout: "pair" } } } });
    const buttons = page.locator('[data-part="home.actions"] > .btn');
    const side = async () => {
      const [a, b] = [await box(buttons.nth(0)), await box(buttons.nth(1))];
      return Math.abs(a.y - b.y) < 2;
    };
    await expect.poll(side).toBe(true);
    // A phone of 360 px: the two would be squares of two-line labels.
    await page.setViewportSize({ width: 360, height: 780 });
    await expect.poll(side).toBe(false);
  });

  test("a phone has the widths of the theme: halves, a lone half, an empty neighbour", async ({
    page,
  }) => {
    const type = (name: string) => page.locator(`.home-cell[data-block="${name}"]`);
    const order = ["subscription", "banners", "trial", "traffic", "premium_traffic", "actions"];
    await cabinet(page, {
      layout: {
        home: {
          order,
          width: { traffic: 3, premium_traffic: 3 },
          phone_width: { subscription: 3, trial: 3, traffic: 3, premium_traffic: 6 },
        },
      },
    });
    await expect(type("traffic").locator('[data-part="home.traffic"]')).toBeVisible();
    const part = async (name: string) =>
      ((await widthOf(type(name))) / (await widthOf(page.locator(".home-bottom")))).toFixed(1);
    // Alone in its row by the theme's own choice, it keeps its half.
    await expect.poll(() => part("subscription")).toBe("0.5");
    // The customer has no trial to offer: the traffic beside it takes the row.
    await expect(type("trial")).toBeHidden();
    await expect.poll(() => part("traffic")).toBe("1.0");
    await expect.poll(() => part("premium_traffic")).toBe("1.0");
    // A computer has its own: two halves in a row.
    await page.setViewportSize({ width: 1280, height: 900 });
    await expect.poll(() => part("subscription")).toBe("1.0");
    await expect.poll(() => part("premium_traffic")).toBe("0.5");
  });

  test("a phone gives a narrow block the whole row, a block of a number half", async ({ page }) => {
    await cabinet(page, {
      layout: {
        home: {
          order: ["banners", "subscription", "traffic", "premium_traffic", "actions"],
          width: { banners: 2, subscription: 4, traffic: 2, premium_traffic: 2 },
        },
      },
    });
    const row = (await box(page.locator(".home-bottom"))).width;
    const cell = (type: string) => box(page.locator(`.home-cell[data-block="${type}"]`));
    expect(Math.abs((await cell("subscription")).width - row)).toBeLessThan(2);
    for (const type of ["traffic", "premium_traffic"])
      expect(Math.abs((await cell(type)).width - row / 2)).toBeLessThan(20);
  });

  test("the core's own home keeps its markup", async ({ page }) => {
    await page.setViewportSize(PHONE);
    await page.goto("/demo/runtime/home");
    await expect(page.locator(".home-bottom")).toBeVisible();
    await expect(page.locator(".home-cell")).toHaveCount(0);
    await expect(page.locator(".home-bottom[data-composed]")).toHaveCount(0);
  });
});
