import { expect, test, type FrameLocator, type Locator, type Page } from "@playwright/test";

// The cabinet's other screens a theme arranges (docs/features/theme-contract.md,
// `screens.cabinet.devices|bonuses|settings|support|dialogs`): the views and widths stand
// where the theme says — checked by their places on the screen — and the theme editor
// puts a starting layout in one step the owner can undo.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1440, height: 900 };
/**
 * Where an element stands once its screen has come in: two blocks measured on the way
 * differ. Only what carries the element is waited for: a notice has a timer of its own.
 */
async function box(locator: Locator) {
  await locator.evaluate(async (node) => {
    const screen = node.closest(".app-shell") ?? node.ownerDocument.body;
    const moving = () =>
      screen
        .getAnimations({ subtree: true })
        .filter(
          (item) =>
            item.playState === "running" &&
            item.effect instanceof KeyframeEffect &&
            item.effect.target?.contains(node) &&
            Number.isFinite(Number(item.effect.getComputedTiming().endTime))
        );
    for (let left = moving(); left.length; left = moving()) {
      await Promise.allSettled(left.map((item) => item.finished));
    }
  });
  return (await locator.boundingBox())!;
}

/** The cabinet in a theme whose entry the test gives, kept as a stored preview draft. */
async function cabinet(
  page: Page,
  screen: string,
  entry: Record<string, unknown>,
  { mock = "", size = PHONE }: { mock?: string; size?: typeof PHONE } = {}
) {
  await page.setViewportSize(size);
  await page.addInitScript((own) => {
    localStorage.setItem(
      "rw_webapp_theme_preview_v1",
      JSON.stringify({
        preview_key: "screens",
        expires_at: Date.now() + 3_600_000,
        catalog: {
          default_theme: "screens",
          themes: [
            {
              key: "screens",
              names: { ru: "Screens" },
              enabled: true,
              tokens: {},
              looks: {},
              ...own,
            },
          ],
        },
      })
    );
  }, entry);
  await page.goto(`/demo/runtime/${screen}?theme_preview=screens${mock ? `&mock=${mock}` : ""}`);
  await expect(page.locator(".app-shell")).toBeVisible();
}

test("on a computer «Buy devices» stands in the heading of the places", async ({ page }) => {
  const button = page.locator('[data-webapp-action="open-device-topup"]');
  const heading = page.locator('[data-part="devices.summary"] .screen-heading');
  const inHeading = heading.locator('[data-webapp-action="open-device-topup"]');
  await cabinet(page, "devices", {}, { mock: "devices", size: DESKTOP });
  await expect(inHeading).toBeVisible();
  await expect(button).toHaveCount(1);
  await page.setViewportSize(PHONE);
  await expect(inHeading).toHaveCount(0);
  await expect(button).toHaveCount(1);
});

test("on a computer the block of «Buy devices» a theme moved stays where it put it", async ({
  page,
}) => {
  const blocks = [{ type: "topup" }, { type: "summary" }, { type: "list" }];
  const order = blocks.map(({ type }) => type);
  await cabinet(
    page,
    "devices",
    { layout: { devices: { blocks, order } } },
    { mock: "devices", size: DESKTOP }
  );
  const button = page.locator('[data-webapp-action="open-device-topup"]');
  await expect(button).toHaveCount(1);
  await expect(page.locator('[data-block="topup"]').locator(button)).toBeVisible();
});

test.describe("«Devices» a theme arranges", () => {
  const shelf = (list: Record<string, unknown> = {}, more: Record<string, unknown> = {}) => ({
    layout: {
      devices: { variant: { list: "shelf", summary: "number" }, params: { list }, ...more },
    },
  });

  test("the shelf: a tile for every device and one for the free places, no hole", async ({
    page,
  }) => {
    await cabinet(page, "devices", shelf());
    const places = page.locator(".devices-shelf > *");
    await expect(places).toHaveCount(4);
    const free = page.locator("[data-free-place]");
    await expect(free).toHaveCount(1);
    await expect(free).toContainText("2");
    const [first, second, third] = [
      await box(places.nth(0)),
      await box(places.nth(1)),
      await box(places.nth(2)),
    ];
    expect(Math.abs(first.y - second.y)).toBeLessThan(2);
    expect(second.x).toBeGreaterThan(first.x + first.width - 2);
    expect(third.y).toBeGreaterThan(first.y + first.height - 2);
    await expect(page.locator(".devices-places-huge")).toHaveText("2");
    // A device without the data of its activity says its platform, not «no data».
    await expect(places.nth(2)).toContainText("Android 15");
    await expect(places.nth(0)).not.toContainText("Android");
    // The free place opens the way to connect a device.
    await free.click();
    await expect(page.locator('.app-shell[data-screen="install"]')).toBeVisible();
  });

  test("the last tile alone in its row takes the whole of it", async ({ page }) => {
    for (const [free, count] of [
      ["none", 3],
      ["each", 5],
    ] as const) {
      await cabinet(page, "devices", shelf({ free }));
      const places = page.locator(".devices-shelf > *");
      await expect(places).toHaveCount(count);
      const [row, last] = [
        await box(page.locator(".devices-shelf")),
        await box(places.nth(count - 1)),
      ];
      expect(Math.abs(row.width - last.width)).toBeLessThan(2);
    }
  });

  test("many free places are one tile, and one without a limit", async ({ page }) => {
    await cabinet(page, "devices", shelf({ free: "each" }), { mock: "devices-many" });
    await expect(page.locator("[data-free-place]")).toHaveCount(1);
    await expect(page.locator("[data-free-place]")).toContainText("27");
    // Without a limit there is a place for one more, not a number of them.
    await cabinet(page, "devices", shelf(), { mock: "devices-unlimited" });
    await expect(page.locator(".devices-shelf > *")).toHaveCount(4);
    await expect(page.locator("[data-free-place]")).toHaveCount(1);
    await expect(page.locator("[data-free-place]")).not.toContainText(/\d/);
  });

  test("a card without its actions opens the device's window with them", async ({ page }) => {
    await cabinet(page, "devices", {
      layout: { devices: { params: { list: { fields: ["type"], actions: [] } } } },
    });
    const card = page.locator(".device-card").first();
    await expect(card.locator("small")).toHaveText("Телефон");
    await expect(card.locator(".device-meta")).toHaveCount(0);
    await card.locator('[data-webapp-action="open-device"]').click();
    const window = page.locator(".webapp-device-window");
    await expect(window.locator('[data-webapp-action="open-device-rename"]')).toBeVisible();
    await window.locator('[data-webapp-action="open-device-disconnect"]').click();
    await expect(page.getByRole("dialog")).toContainText("iPhone 15 Pro");
  });

  test("the status at the limit, by the heading and under the number", async ({ page }) => {
    const status = (place: string, summary: string) => ({
      layout: {
        devices: {
          variant: { summary },
          params: { summary: { status: { form: "badge", place } } },
        },
      },
    });
    await cabinet(page, "devices", status("heading", "bar"), { mock: "devices-full" });
    const badge = page.locator('.devices-status[data-status-form="badge"]');
    await expect(badge).toHaveAttribute("data-state", "reached");
    await expect(page.locator(".screen-heading .devices-status")).toHaveCount(1);
    await expect(page.locator("[data-status-hint]")).toBeVisible();
    await cabinet(page, "devices", status("below", "number"));
    // Side by side with the number: no hollow half of the card.
    const [number, side] = [await box(page.locator(".devices-places-huge")), await box(badge)];
    expect(side.x).toBeGreaterThan(number.x + number.width);
    expect(side.y).toBeLessThan(number.y + number.height);
  });

  test("the latest device first, one without the data last, in every view of a theme", async ({
    page,
  }) => {
    const names = ["iPhone 15 Pro", "MacBook Air", "Android Phone"];
    for (const [list, name] of [
      ["list", ".devices-row-name"],
      ["shelf", ".devices-tile:not(.is-free) .devices-open"],
      ["focus", ".devices-reel-item:not(.is-free) strong"],
    ]) {
      await cabinet(page, "devices", { layout: { devices: { variant: { list } } } });
      await expect(page.locator(name)).toHaveText(names);
    }
  });

  test("the summary half a row beside the list on a computer, the window as a sheet", async ({
    page,
  }) => {
    await cabinet(
      page,
      "devices",
      {
        looks: { dialog_place: "sheet" },
        layout: {
          devices: {
            variant: { list: "list" },
            // A computer's own arrangement has its own views.
            desktop: {
              order: ["summary", "list"],
              width: { summary: 2, list: 4 },
              variant: { list: "list" },
            },
          },
        },
      },
      { size: DESKTOP }
    );
    const summary = await box(page.locator('.screen-cell[data-block="summary"]'));
    const list = await box(page.locator('.screen-cell[data-block="list"]'));
    expect(Math.abs(summary.y - list.y)).toBeLessThan(2);
    expect(list.x).toBeGreaterThan(summary.x + summary.width - 2);
    expect(list.width).toBeGreaterThan(summary.width * 1.6);
    // The window of a device rises from the bottom edge.
    await page.locator(".devices-row").first().click();
    const card = page.locator(".dialog--sheet .dialog-card");
    await expect(card).toBeVisible();
    await expect
      .poll(async () => Math.round((await box(card)).y + (await box(card)).height))
      .toBeGreaterThanOrEqual(DESKTOP.height - 2);
  });
});

test.describe("«Bonuses» and «Settings» a theme arranges", () => {
  test("the road of friends and the invitation with its QR code", async ({ page }) => {
    await cabinet(page, "invite", {
      layout: {
        bonuses: { order: ["referrals", "gifts", "codes"], variant: { referrals: "road" } },
      },
    });
    const road = page.locator(".referral-road");
    await expect(road).toBeVisible();
    await expect(page.locator(".referral-road-stop")).toHaveCount(3);
    // The road stands first, the gifts under it.
    expect((await box(road)).y).toBeLessThan((await box(page.locator("#invite-gifts"))).y);
    await cabinet(page, "invite", { layout: { bonuses: { variant: { referrals: "invite" } } } });
    await expect(page.locator(".referral-invite-qr img")).toBeVisible();
  });

  test("the account of settings as tiles over the profile", async ({ page }) => {
    await cabinet(page, "settings", {
      layout: { settings: { order: ["account", "profile"], variant: { account: "panel" } } },
    });
    const [notify, plan] = [
      await box(page.locator(".settings-tile--notify")),
      await box(page.locator(".settings-tile--plan")),
    ];
    expect(Math.abs(notify.y - plan.y)).toBeLessThan(2);
    expect(plan.x).toBeGreaterThan(notify.x + notify.width - 2);
    // The account stands over the profile.
    expect(notify.y).toBeLessThan((await box(page.locator(".settings-profile"))).y);
  });
});

test.describe("«Support» a theme arranges", () => {
  test("the list on the left and the conversation on the right on a computer", async ({ page }) => {
    await cabinet(
      page,
      "support",
      {
        layout: {
          support: {
            order: ["chat", "start", "list"],
            desktop: { order: ["start", "list", "chat"], width: { list: 2, chat: 4 } },
          },
        },
      },
      { size: DESKTOP }
    );
    // The latest request opens by itself once the screen is drawn.
    const chat = page.locator('.screen-cell[data-block="chat"] .support-chat');
    await expect(chat).toBeVisible();
    const list = await box(page.locator('.screen-cell[data-block="list"]'));
    const conversation = await box(chat);
    expect(Math.abs(list.y - conversation.y)).toBeLessThan(2);
    expect(conversation.x).toBeGreaterThan(list.x + list.width - 2);
    // Another request from the list opens in the same block, the list stays.
    await page.locator(".ticket-card").nth(1).click();
    await expect(chat.locator("h2")).toContainText("продлению");
    await expect(page.locator(".ticket-card").first()).toBeVisible();
  });

  test("a picture put to a request stays with it when another one is opened", async ({ page }) => {
    await cabinet(
      page,
      "support",
      { layout: { support: { order: ["start", "list", "chat"] } } },
      { size: DESKTOP }
    );
    const chat = page.locator(".support-chat");
    const title = chat.locator("h2");
    await expect(title).toBeVisible();
    const first = await title.innerText();
    await chat.locator('input[type="file"]').setInputFiles({
      name: "screen.png",
      mimeType: "image/png",
      buffer: Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
        "base64"
      ),
    });
    const pictures = chat.locator(".message-image-preview");
    await expect(pictures).toHaveCount(1);
    await page.locator(".ticket-card").filter({ hasNotText: first }).first().click();
    await expect(title).not.toHaveText(first);
    await expect(chat.locator('input[type="file"]')).toBeAttached();
    await expect(pictures).toHaveCount(0);
    await page.locator(".ticket-card").filter({ hasText: first }).first().click();
    await expect(title).toHaveText(first);
    await expect(pictures).toHaveCount(1);
  });

  test("the requests in columns by their state", async ({ page }) => {
    await cabinet(
      page,
      "support",
      { layout: { support: { variant: { list: "statuses" } } } },
      {
        size: DESKTOP,
      }
    );
    const columns = page.locator(".support-column");
    await expect(columns).toHaveCount(3);
    const [waiting, answered] = [await box(columns.nth(0)), await box(columns.nth(1))];
    expect(Math.abs(waiting.y - answered.y)).toBeLessThan(2);
    await expect(page.locator('.support-column[data-column="answered"] .ticket-card')).toHaveCount(
      2
    );
  });
});

test.describe("the windows and notices of the cabinet in the editor", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  function preview(page: Page): FrameLocator {
    return page.frameLocator(".theme-preview-frame");
  }

  async function editor(page: Page, step: string) {
    await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
    await page.locator(".appearance-library [data-theme-create]").click();
    const create = page.locator(".theme-create-dialog");
    await create.locator('.cb-option[data-value="dark"]').click();
    await create.locator("[data-theme-name]").fill("Screens");
    await create.locator("[data-create]").click();
    await page.locator(`.cb-rail-item[data-step="${step}"]`).click();
    await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", step);
    await expect(preview(page).locator(".app-shell")).toBeVisible();
  }

  test("a starting layout is one step the owner can undo", async ({ page }) => {
    await editor(page, "support");
    const app = preview(page);
    await page.locator('[data-section="screen-presets"] .cb-option[data-value="chat"]').click();
    await expect(app.locator('.screen-cell[data-block="chat"] .support-chat')).toBeVisible();
    await expect(page.locator("[data-preset-applied]")).toHaveAttribute(
      "data-preset-applied",
      "chat"
    );
    await page.locator("[data-preset-undo]").click();
    await expect(app.locator(".screen-cell")).toHaveCount(0);
    await expect(page.locator('.cb-rail-item[data-step="support"] .is-changed')).toHaveCount(0);
  });

  test("the preview is a phone of its own width: the shelf stands two in a row", async ({
    page,
  }) => {
    await editor(page, "devices");
    const app = preview(page);
    // The column is narrower than a phone: the frame draws 390 px and is scaled down.
    expect(await app.locator("html").evaluate(() => window.innerWidth)).toBe(390);
    await page.locator('[data-section="screen-presets"] .cb-option[data-value="stage"]').click();
    const places = app.locator(".devices-shelf > *");
    await expect(places.nth(1)).toBeVisible();
    const [first, second] = [await box(places.nth(0)), await box(places.nth(1))];
    expect(Math.abs(first.y - second.y)).toBeLessThan(2);
    expect(second.x).toBeGreaterThan(first.x + first.width - 2);
  });

  test("what a device shows and the status are set in the editor and seen at once", async ({
    page,
  }) => {
    await editor(page, "devices");
    const app = preview(page);
    await page.locator('[data-section="screen-presets"] .cb-option[data-value="stage"]').click();
    const row = (block: string) =>
      page.locator(`[data-section="screen-order"] .cb-blocks-row[data-block="${block}"]`).first();
    await expect(app.locator(".devices-status")).toHaveAttribute("data-status-form", "text");

    // «Places»: every state of the status is drawn when it is chosen.
    await row("summary").locator("[aria-expanded]").click();
    const forms = page.locator('.cb-options[data-kind="status-form"]').first();
    await forms.locator('[data-value="strip"]').click();
    await expect(app.locator(".devices-status")).toHaveAttribute("data-status-form", "strip");
    const states = page.locator(".theme-status").first().locator(".cb-segment");
    await states.nth(1).click();
    await expect(app.locator(".devices-status")).toHaveAttribute("data-state", "reached");
    const text = page.locator("[data-status-text]").first();
    await text.fill("Занято {used} из {limit}");
    await expect(app.locator(".devices-status")).toHaveText("Занято 3 из 3");
    // The button for more places is the way out; without it the card says what to do.
    await expect(app.locator("[data-status-hint]")).toHaveCount(0);
    await row("topup").locator("[data-toggle]").click();
    await expect(app.locator("[data-status-hint]")).toBeVisible();
    await row("topup").locator("[data-toggle]").click();
    // Markup is not taken: the last good text stays.
    await text.fill("<b>x</b>");
    await expect(text).toHaveAttribute("aria-invalid", "true");
    await expect(app.locator(".devices-status")).toHaveText("Занято 3 из 3");
    await page.locator("[data-status-icon]").first().click();
    await page
      .locator(".admin-icon-picker-option")
      .filter({ hasText: /^\s*Zap\s*$/ })
      .click();
    await expect(app.locator(".devices-status .lucide-zap")).toBeVisible();
    await states.nth(2).click();
    await expect(app.locator(".devices-status")).toHaveAttribute("data-state", "unlimited");

    // «Devices»: the preview is the demo's own again; a field is shown, moved, and the
    // drawing and the free places leave.
    await row("list").locator("[aria-expanded]").click();
    await expect(app.locator(".devices-status")).toHaveAttribute("data-state", "available");
    const fields = page.locator("[data-device-fields]").first();
    const notes = app.locator(".devices-tile").first().locator(".fact-list li");
    await expect(notes).toHaveCount(1);
    await fields.locator('[data-toggle="platform"]').click();
    await expect(notes).toHaveText([/назад/, /iOS 18\.4/]);
    await fields.locator('[data-block="platform"] [data-move="up"]').click();
    await expect(notes).toHaveText([/iOS 18\.4/, /назад/]);
    await expect(app.locator("[data-free-place]")).toHaveCount(1);
    await page.getByRole("group", { name: "Свободные места" }).first().getByText("Скрыть").click();
    await expect(app.locator("[data-free-place]")).toHaveCount(0);
    await page.getByRole("switch", { name: "Рисунок устройства" }).first().click();
    await expect(app.locator(".devices-tile .device-drawing")).toHaveCount(0);
  });

  test("the sample window opens as a sheet and closes in the preview", async ({ page }) => {
    await editor(page, "dialogs");
    const app = preview(page);
    await page.locator('[data-section="dialogs-place"] .cb-option[data-value="sheet"]').click();
    // The choice of the place opens the sample itself: it shows on nothing else.
    await expect(app.locator(".dialog--sheet .dialog-card")).toBeVisible();
    const sample = page.locator("[data-dialog-sample]");
    await expect(sample).toHaveAttribute("aria-pressed", "true");
    await app.locator("[data-preview-dialog-ok]").click();
    await expect(app.locator(".dialog-card")).toHaveCount(0);
    await expect(sample).toHaveAttribute("aria-pressed", "false");
  });

  test("a notice shows in the preview wherever it is put, clear of the menu", async ({ page }) => {
    await editor(page, "dialogs");
    const app = preview(page);
    const card = page.locator('[data-section="dialogs-toasts"]');
    const toast = app.locator('[data-sonner-toast][data-front="true"]:not([data-removed="true"])');
    // An open sample window gives its place to the notice.
    await page.locator("[data-dialog-sample]").click();
    await expect(app.locator(".dialog-card")).toBeVisible();
    // The core's own place, chosen: the island stays in sight.
    await card.getByRole("group", { name: "Край" }).getByRole("button", { name: "Снизу" }).click();
    await expect(toast).toBeVisible();
    await expect(app.locator(".dialog-card")).toHaveCount(0);
    await expect(app.locator("html")).toHaveAttribute("data-toast-place", "bottom-right");
    const menu = await box(app.locator(".bottom-nav"));
    await expect
      .poll(async () => {
        const { y, height } = await box(toast);
        return y + height <= menu.y;
      })
      .toBe(true);
    // The phone of the picture has only the edges.
    await card.locator('.is-phone [data-edge="top"]').click();
    await expect(app.locator("html")).toHaveAttribute("data-toast-place", "top-right");
    const top = () => toast.evaluate((node) => node.getBoundingClientRect().top);
    await expect.poll(top).toBeLessThan(40);

    // The side is a computer's: the preview turns to one.
    const inside = () =>
      toast.evaluate((node) => {
        const { left, right, top, bottom } = node.getBoundingClientRect();
        const { clientWidth, clientHeight } = document.documentElement;
        const rail = document.querySelector(".bottom-nav")!.getBoundingClientRect().right;
        return {
          x:
            left - rail < 40
              ? "left"
              : clientWidth - right < 40
                ? "right"
                : Math.abs(left + right - rail - clientWidth) < 4
                  ? "center"
                  : "",
          y: top < 40 ? "top" : clientHeight - bottom < 40 ? "bottom" : "",
          clear: left >= rail,
        };
      });
    for (const edge of ["top", "bottom"])
      for (const side of ["left", "center", "right"]) {
        const slot = card.locator(`.is-desktop [data-edge="${edge}"][data-side="${side}"]`);
        await slot.click();
        await expect(slot).toHaveAttribute("aria-pressed", "true");
        await expect(app.locator("html")).toHaveAttribute("data-toast-place", `${edge}-${side}`);
        await expect(toast).toBeVisible();
        await expect.poll(inside, `${edge} ${side}`).toEqual({ x: side, y: edge, clear: true });
      }
    await expect(card.locator('.toast-slot[aria-pressed="true"]')).toHaveCount(2);

    // Shown once more by the button, and gone with the section.
    await expect(toast).toHaveCount(0, { timeout: 9000 });
    await page.locator("[data-toast-sample]").click();
    await expect(toast).toBeVisible();
    // A window opened after it is not covered by it.
    await page.locator('[data-section="dialogs-place"] .cb-option[data-value="sheet"]').click();
    await expect(app.locator(".dialog-card")).toBeVisible();
    await expect(toast).toHaveCount(0, { timeout: 2000 });
    await page.locator("[data-toast-sample]").click();
    await expect(toast).toBeVisible();
    await page.locator('.cb-rail-item[data-step="home"]').click();
    await expect(toast).toHaveCount(0, { timeout: 2000 });
  });
});
