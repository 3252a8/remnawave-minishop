import { expect, test, type Page } from "@playwright/test";
import { openAdminSection } from "./adminNav";
import { cabinet, open, PLUGIN_ITEM, type Looks } from "./theme-nav-cabinet";

// The menu of the cabinet as a theme sets it (docs/features/theme-contract.md,
// `screens.cabinet.nav`): every format on a phone and on a computer draws the same
// items, marks the open one, keeps the page of a plugin, opens and closes from the
// keyboard and leaves room for the safe areas of the screen.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1440, height: 900 };

const items = (page: Page, scope: string) =>
  page
    .locator(`${scope} [data-nav-item]`)
    .evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-nav-item")));

test.describe("the menu on a phone", () => {
  test.use({ viewport: PHONE });

  // Glass over the row of a menu that opens would hold its fixed panel inside the row.
  test("the sheet lies at the bottom edge of the screen on glass", async ({ page }) => {
    await cabinet(page, { looks: { nav: "sheet", material: "glass" } });
    await open(page);
    await page.locator(".nav-sheet-toggle").click();
    const sheet = page.locator(".nav-sheet");
    await expect(sheet).toHaveCSS("backdrop-filter", /blur/);
    await expect
      .poll(async () => {
        const box = (await sheet.boundingBox())!;
        return [Math.round(box.x), Math.round(box.width), Math.round(box.y + box.height)];
      })
      .toEqual([0, PHONE.width, PHONE.height]);
    const scrim = (await page.locator(".nav-scrim").boundingBox())!;
    expect([scrim.width, scrim.height]).toEqual([PHONE.width, PHONE.height]);
  });

  for (const [looks, wire] of [
    [{ nav: "bar", nav_place: "top" }, 64],
    [{ nav: "seg", nav_place: "bottom" }, 0],
    [{ nav: "fab" }, 0],
  ] as [Looks, number][]) {
    test(`the garland with ${Object.values(looks).join(" at the ")}: under the menu, over the screen`, async ({
      page,
    }) => {
      await cabinet(page, {
        looks,
        effects: [{ id: "fall", when: "always", shape: "garland", amount: "few" }],
      });
      await open(page, "devices");
      const garland = page.locator('[data-fall="garland"]');
      await expect.poll(async () => (await garland.boundingBox())?.y).toBeGreaterThanOrEqual(wire);
      const { y } = (await garland.boundingBox())!;
      expect(y).toBeLessThan(wire + 12);
      await expect
        .poll(async () => (await page.locator(".app-header").boundingBox())!.y)
        .toBe(y + 48);
    });
  }

  for (const [format, place] of [
    ["bar", "bottom"],
    ["bar", "top"],
    ["island", "bottom"],
    ["island", "top"],
    ["seg", "bottom"],
    ["seg", "top"],
  ]) {
    test(`${format} at the ${place}: the items, the plugin's page, nothing covered`, async ({
      page,
    }) => {
      const errors = await cabinet(page, { looks: { nav: format, nav_place: place } });
      await open(page);
      await expect(page.locator("html")).toHaveAttribute("data-nav", format);
      const nav = page.locator(format === "seg" ? ".nav-seg" : ".bottom-nav");
      await expect(nav).toBeVisible();
      await expect(nav.locator(`[data-nav-item="${PLUGIN_ITEM}"]`)).toBeVisible();
      await expect(nav.locator('[data-nav-item="home"]')).toHaveAttribute("aria-current", "page");
      const box = await nav.boundingBox();
      expect(box).not.toBeNull();
      const below = PHONE.height - box!.y - box!.height;
      expect(place === "top" ? box!.y : below).toBeLessThan(20);
      if (format === "bar") {
        expect(box!.width).toBe(PHONE.width);
        expect(place === "top" ? box!.y : below).toBe(0);
      }
      // The screen leaves the room of the menu where it stands.
      const logo = (await page.locator('[data-part="home.logo"]').boundingBox())!;
      if (place === "top") expect(logo.y).toBeGreaterThanOrEqual(box!.y + box!.height);
      await page.locator(".home-bottom").evaluate((node) => {
        // The home screen scrolls inside itself.
        for (let it: Element | null = node; it; it = it.parentElement)
          it.scrollTop = it.scrollHeight;
      });
      const last = await page
        .locator(".home-bottom")
        .evaluate((node) =>
          Math.max(...[...node.children].map((it) => it.getBoundingClientRect().bottom))
        );
      expect(last).toBeLessThanOrEqual(place === "bottom" ? box!.y : PHONE.height);
      await nav.locator('[data-nav-item="devices"]').click();
      await expect(page).toHaveURL(/\/devices/);
      await expect(nav.locator('[data-nav-item="devices"]')).toHaveAttribute(
        "aria-current",
        "page"
      );
      expect(errors).toEqual([]);
    });
  }

  test("a menu without a place stands as before: the bar at the bottom, the capsule on top", async ({
    page,
  }) => {
    for (const [format, part] of [
      ["bar", ".bottom-nav"],
      ["seg", ".nav-seg"],
    ]) {
      await cabinet(page, { looks: { nav: format } });
      await open(page);
      const box = (await page.locator(part).boundingBox())!;
      expect(box.y < 40).toBe(format === "seg");
      await page.unrouteAll({ behavior: "ignoreErrors" });
    }
  });

  test("the island aligned, a pill, labels only at the current item", async ({ page }) => {
    await cabinet(page, {
      looks: { nav: "island", nav_pos: "right", nav_active: "pill", nav_labels: "active" },
    });
    await open(page);
    const nav = page.locator(".bottom-nav");
    const box = (await nav.boundingBox())!;
    expect(box.x + box.width).toBeGreaterThan(PHONE.width - 30);
    expect(box.x).toBeGreaterThan(20);
    const current = nav.locator('[data-nav-item="home"]');
    expect(await current.evaluate((node) => getComputedStyle(node).backgroundColor)).not.toBe(
      "rgba(0, 0, 0, 0)"
    );
    await expect(current.locator(".bottom-nav-label")).toBeVisible();
    await expect(nav.locator('[data-nav-item="devices"] .bottom-nav-label')).toBeHidden();
  });

  test("the height and the icons of the bar", async ({ page }) => {
    await cabinet(page, {
      looks: { nav: "bar", nav_height: "own", nav_icon: "own" },
      tokens: { "--bottom-nav-height": "48px", "--nav-icon": "26px" },
    });
    await open(page);
    const icon = page.locator('.bottom-nav [data-nav-item="home"] svg');
    await expect.poll(async () => (await icon.boundingBox())?.width).toBe(26);
    const nav = page.locator(".bottom-nav");
    await expect.poll(async () => Math.round((await nav.boundingBox())?.height ?? 0)).toBe(48);
  });

  test("the sheet rises from its button and closes with Escape, «Back» and a tap beside", async ({
    page,
  }) => {
    const errors = await cabinet(page, { looks: { nav: "sheet" }, admin: true });
    await open(page);
    await expect(page.locator(".bottom-nav")).toHaveCount(0);
    const toggle = page.locator('[data-part="nav.toggle"]');
    const sheet = page.locator('[data-part="nav.sheet"]');
    // The button is under the thumb and names the open section.
    await expect(toggle).toHaveText("Главная");
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    const button = (await toggle.boundingBox())!;
    expect(button.height).toBeGreaterThanOrEqual(44);
    expect(PHONE.height - button.y - button.height).toBeLessThan(24);

    await toggle.click();
    await expect(sheet).toHaveAttribute("role", "dialog");
    await expect(sheet.locator('[data-nav-item="home"]')).toBeFocused();
    await expect(sheet.locator('[data-nav-item="home"]')).toHaveAttribute("aria-current", "page");
    await expect(sheet.locator(`[data-nav-item="${PLUGIN_ITEM}"]`)).toBeVisible();
    await expect(sheet.locator("[data-nav-admin]")).toBeInViewport({ ratio: 1 });
    // The screen under it does not take the focus, and Tab stays in the sheet.
    expect(
      await page.locator(".home-layout").evaluate((node) => node.closest("[inert]") !== null)
    ).toBe(true);
    for (let step = 0; step < 9; step += 1) await page.keyboard.press("Tab");
    expect(await sheet.evaluate((node) => node.contains(document.activeElement))).toBe(true);
    await page.keyboard.press("Escape");
    await expect(sheet).toHaveCount(0);
    await expect(toggle).toBeFocused();

    await toggle.click();
    await expect(sheet).toBeVisible();
    await page.goBack();
    await expect(sheet).toHaveCount(0);
    await expect(page).toHaveURL(/\/home/);
    await expect(toggle).toBeVisible();

    await toggle.click();
    await expect(sheet).toBeVisible();
    await page.mouse.click(PHONE.width / 2, 60);
    await expect(sheet).toHaveCount(0);

    // A choice opens the section; the menu leaves no step of its own in the history.
    await toggle.click();
    await sheet.locator('[data-nav-item="devices"]').click();
    await expect(page).toHaveURL(/\/devices/);
    await expect(sheet).toHaveCount(0);
    await expect(toggle).toHaveText("Устройства");
    await page.goBack();
    await expect(page).toHaveURL(/\/home/);
    await expect(toggle).toHaveText("Главная");
    expect(await page.evaluate(() => window.history.state?.menuOpen)).toBeFalsy();
    // The fixture has no words for the admin panel an administrator gets ready.
    expect(errors.filter((error) => !error.startsWith("i18n_load_failed:admin"))).toEqual([]);
  });

  test("the sheet: a swipe up raises it, a pull down lowers it, a short one does not", async ({
    page,
  }) => {
    await cabinet(page, { looks: { nav: "sheet" } });
    await open(page);
    const toggle = page.locator('[data-part="nav.toggle"]');
    const sheet = page.locator('[data-part="nav.sheet"]');
    const drag = async (from: { x: number; y: number }, by: number, hold = 0) => {
      await page.mouse.move(from.x, from.y);
      await page.mouse.down();
      await page.mouse.move(from.x, from.y + by / 2, { steps: 3 });
      await page.waitForTimeout(hold);
      await page.mouse.move(from.x, from.y + by, { steps: 3 });
      await page.mouse.up();
    };
    const button = (await toggle.boundingBox())!;
    const middle = { x: button.x + button.width / 2, y: button.y + button.height / 2 };
    await drag(middle, -60);
    await expect(sheet).toBeVisible();
    // The click after the swipe does not close it again.
    await page.waitForTimeout(400);
    await expect(toggle).toHaveAttribute("aria-expanded", "true");
    const top = (await sheet.boundingBox())!.y;
    const item = (await sheet.locator('[data-nav-item="devices"]').boundingBox())!;
    const on = { x: item.x + 40, y: item.y + 20 };
    // A short slow pull goes back, and is not a tap on the item under the finger.
    await drag(on, 40, 300);
    await expect.poll(async () => (await sheet.boundingBox())!.y).toBe(top);
    await expect(page).toHaveURL(/\/home/);
    await drag(on, 140);
    await expect(sheet).toHaveCount(0);
    await expect(page).toHaveURL(/\/home/);
  });

  test("the sheet holds any number of sections on any phone", async ({ page }) => {
    const many = Array.from({ length: 6 }, (_, index) => ({
      id: `page${index}`,
      label: index ? `Раздел ${index}` : "Партнёрская программа",
    }));
    for (const plugins of [[], many]) {
      await cabinet(page, {
        looks: { nav: "sheet" },
        plugins,
        admin: true,
        ...(plugins.length ? {} : { layout: { order: [], hidden: ["invite", "support"] } }),
      });
      for (const size of [
        { width: 320, height: 520 },
        { width: 390, height: 844 },
        { width: 768, height: 1024 },
      ]) {
        await page.setViewportSize(size);
        await open(page);
        await page.locator('[data-part="nav.toggle"]').click();
        const sheet = page.locator('[data-part="nav.sheet"]');
        await expect
          .poll(async () => {
            const box = (await sheet.boundingBox())!;
            return Math.round(box.y + box.height);
          })
          .toBe(size.height);
        const rows = sheet.locator('[data-part="nav.item"]');
        await expect(rows).toHaveCount(plugins.length ? 12 : 4);
        for (const row of await rows.all()) {
          await row.scrollIntoViewIfNeeded();
          await expect(row).toBeInViewport({ ratio: 1 });
          const [height, cut] = await row.evaluate((node) => {
            const label = node.querySelector(".nav-label")!;
            return [node.clientHeight, label.scrollWidth > label.clientWidth + 1];
          });
          expect(height).toBeGreaterThanOrEqual(48);
          expect(cut).toBe(false);
        }
        expect((await sheet.boundingBox())!.y).toBeGreaterThan(40);
      }
      await page.unrouteAll({ behavior: "ignoreErrors" });
    }
  });

  test("the sheet stands at once without motion", async ({ page }) => {
    const moves = () =>
      page
        .locator(".nav-sheet")
        .evaluate((node) =>
          node.getAnimations().some((it) => Number(it.effect!.getTiming().duration) > 0)
        );
    for (const [motion, reduced] of [
      ["smooth", false],
      ["none", false],
      ["smooth", true],
    ] as const) {
      await page.emulateMedia({ reducedMotion: reduced ? "reduce" : "no-preference" });
      await cabinet(page, { looks: { nav: "sheet", motion } });
      await open(page);
      await page.locator(".nav-sheet-toggle").evaluate((node: HTMLElement) => node.click());
      expect(await moves(), `${motion}, less motion asked: ${reduced}`).toBe(
        motion === "smooth" && !reduced
      );
      await page.unrouteAll({ behavior: "ignoreErrors" });
    }
  });

  test("the sheet of Windows 95 is made of buttons, the open section is filled", async ({
    page,
  }) => {
    await cabinet(page, {
      looks: { nav: "sheet", surface: "win95" },
      tokens: { "--accent": "#000080" },
    });
    await open(page);
    const toggle = page.locator(".nav-sheet-toggle");
    await expect(toggle).toHaveCSS("border-top-color", "rgb(255, 255, 255)");
    await expect(toggle).toHaveCSS("border-bottom-color", "rgb(64, 64, 64)");
    await toggle.click();
    await expect(page.locator('.nav-sheet [data-nav-item="home"]')).toHaveCSS(
      "background-color",
      "rgb(0, 0, 128)"
    );
  });

  test("a format the core does not know leaves the shop its own menu", async ({ page }) => {
    const errors = await cabinet(page, { looks: { nav: "drawer", toast_place: "corner" } });
    await open(page);
    await expect(page.locator(".bottom-nav [data-nav-item]").first()).toBeVisible();
    await expect(page.locator("html")).not.toHaveAttribute("data-nav", /./);
    expect(errors).toEqual([]);
  });

  test("the round button opens the items in a fan", async ({ page }) => {
    await cabinet(page, { looks: { nav: "fab" } });
    await open(page);
    const toggle = page.locator('[data-part="nav.toggle"]');
    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "true");
    const fan = page.locator('[data-part="nav.sheet"]');
    expect(await items(page, '[data-part="nav.sheet"]')).toContain(PLUGIN_ITEM);
    for (const item of await fan.locator("[data-nav-item]").all())
      await expect(item).toBeInViewport();
    await page.keyboard.press("Escape");
    await expect(fan).toHaveCount(0);
    await expect(toggle).toBeFocused();
  });

  test("the capsule: its items and the room under it", async ({ page }) => {
    await cabinet(page, { looks: { nav: "seg" } });
    await open(page);
    const seg = page.locator(".nav-seg");
    await expect(seg.locator('[data-nav-item="home"]')).toHaveAttribute("aria-current", "page");
    expect(await items(page, ".nav-seg")).toContain(PLUGIN_ITEM);
    // The screen leaves room under the capsule.
    const top = (await page.locator('[data-part="home.logo"]').boundingBox())!.y;
    expect(top).toBeGreaterThanOrEqual((await seg.boundingBox())!.y + 44);
  });

  test("no menu: the sections as tiles, the way back in the header", async ({ page }) => {
    await cabinet(page, { looks: { nav: "launcher" } });
    await open(page);
    await expect(page.locator("[data-part='nav.item']")).toHaveCount(0);
    const tiles = page.locator('[data-part="nav.tile"]');
    await expect(page.locator(`.home-sections [data-nav-item="${PLUGIN_ITEM}"]`)).toBeVisible();
    expect(await items(page, ".home-sections")).toEqual(
      expect.arrayContaining(["devices", "settings", PLUGIN_ITEM])
    );
    expect(await items(page, ".home-sections")).not.toContain("home");
    await expect(tiles.first()).toBeVisible();
    await page.locator('.home-sections [data-nav-item="devices"]').click();
    await expect(page).toHaveURL(/\/devices/);
    const back = page.locator('[data-part="nav.back"]');
    await back.click();
    await expect(page.locator(".home-sections")).toBeVisible();
    await expect(back).toHaveCount(0);
  });

  test("the theme's order and hidden items; home and the settings stay", async ({ page }) => {
    await cabinet(page, {
      looks: { nav: "bar" },
      layout: { order: [PLUGIN_ITEM, "settings", "home"], hidden: ["devices", "home"] },
    });
    await open(page);
    await expect(page.locator(`.bottom-nav [data-nav-item="${PLUGIN_ITEM}"]`)).toBeVisible();
    const ids = await items(page, ".bottom-nav");
    expect(ids.slice(0, 3)).toEqual([PLUGIN_ITEM, "settings", "home"]);
    expect(ids).not.toContain("devices");
  });

  test("the menus leave room for the safe areas", async ({ page }) => {
    for (const [format, part, place = ""] of [
      ["bar", ".bottom-nav"],
      ["bar", ".bottom-nav", "top"],
      ["island", ".bottom-nav", "top"],
      ["seg", ".nav-seg", "top"],
      ["seg", ".nav-seg", "bottom"],
      ["fab", '[data-part="nav.toggle"]'],
      ["sheet", '[data-part="nav.toggle"]'],
    ] as const) {
      await cabinet(page, { looks: { nav: format, ...(place ? { nav_place: place } : {}) } });
      await open(page);
      // Telegram's insets, as its client sets them on the document.
      await page.addStyleTag({
        content:
          ":root { --tg-safe-area-inset-bottom: 34px !important; --tg-safe-area-inset-top: 40px !important; }",
      });
      const box = (await page.locator(part).boundingBox())!;
      if (format === "bar" && place === "top") {
        const items = (await page.locator(`${part} [data-nav-item]`).first().boundingBox())!;
        expect(box.y).toBe(0);
        expect(items.y).toBeGreaterThanOrEqual(40);
      } else if (place === "top") expect(box.y).toBeGreaterThanOrEqual(40);
      else if (["fab", "seg", "sheet"].includes(format))
        expect(box.y + box.height).toBeLessThanOrEqual(PHONE.height - 34);
      else {
        const padding = await page
          .locator(part)
          .evaluate((node) => parseFloat(getComputedStyle(node).paddingBottom));
        expect(padding).toBeGreaterThanOrEqual(34);
      }
      await page.unrouteAll({ behavior: "ignoreErrors" });
    }
  });

  test("the menu does not move once the app has started", async ({ page }) => {
    await cabinet(page, {
      looks: { nav: "island", nav_pos: "center", nav_height: "own" },
      tokens: { "--bottom-nav-height": "56px" },
    });
    await open(page);
    const nav = page.locator(".bottom-nav");
    const first = await nav.boundingBox();
    await page.waitForTimeout(800);
    expect(await nav.boundingBox()).toEqual(first);
  });
});

test.describe("the menu on a computer", () => {
  test.use({ viewport: DESKTOP });

  test("the core's column by default, with the plugin's page", async ({ page }) => {
    await cabinet(page, { looks: { nav: "sheet" } });
    await open(page);
    const nav = page.locator(".bottom-nav");
    await expect(nav.locator(`[data-nav-item="${PLUGIN_ITEM}"]`)).toBeVisible();
    expect((await nav.boundingBox())!.x).toBe(0);
    await expect(page.locator('[data-part="nav.toggle"]')).toHaveCount(0);
  });

  test("the bar on top: the logo and the items in the middle", async ({ page }) => {
    await cabinet(page, { looks: { nav_desktop: "topbar", nav_labels: "none" } });
    await open(page);
    await expect(page.locator(".bottom-nav")).toHaveCount(0);
    const bar = page.locator(".nav-topbar");
    const box = (await bar.boundingBox())!;
    expect(Math.abs(box.x + box.width / 2 - DESKTOP.width / 2)).toBeLessThan(2);
    expect(await items(page, ".nav-topbar")).toContain(PLUGIN_ITEM);
    await expect(bar.locator(".nav-label").first()).toBeHidden();
    // The content is no longer pushed aside by the column.
    const logo = (await page.locator('[data-part="home.logo"]').boundingBox())!;
    expect(logo.y).toBeGreaterThan(box.y + box.height);
  });

  test("no menu: tiles on the home screen", async ({ page }) => {
    await cabinet(page, { looks: { nav_desktop: "launcher" } });
    await open(page);
    await expect(page.locator(".bottom-nav")).toHaveCount(0);
    // The tiles come with the home screen's data: wait for them before reading them.
    await expect(page.locator(".home-sections [data-nav-item]").first()).toBeVisible();
    expect(await items(page, ".home-sections")).toEqual(
      expect.arrayContaining(["devices", "settings", PLUGIN_ITEM])
    );
  });
});

test.describe("the editor's «Navigation»", () => {
  test.use({ viewport: DESKTOP });

  test("the format, the open menu, the computer's bar and the items change the preview", async ({
    page,
  }) => {
    await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
    await page.locator(".appearance-library [data-theme-create]").click();
    const create = page.locator(".theme-create-dialog");
    await create.locator('.cb-option[data-value="dark"]').click();
    await create.locator("[data-theme-name]").fill("Menu");
    await create.locator("[data-create]").click();
    await page.locator('.cb-rail-item[data-step="nav"]').click();
    await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", "nav");
    const app = page.frameLocator(".theme-preview-frame");

    await page.locator('[data-section="nav-format"] .cb-option[data-value="sheet"]').click();
    await expect(app.locator("html")).toHaveAttribute("data-nav", "sheet");
    await expect(app.locator('[data-part="nav.toggle"]')).toBeVisible();
    // Only what the chosen format draws is offered: the sheet has no edge, no labels, no height.
    const look = page.locator('[data-section="nav-look"]');
    const row = (name: string) => look.getByRole("group", { name, exact: true });
    await expect(row("Текущий пункт")).toBeVisible();
    for (const name of ["Расположение", "Выравнивание", "Подписи"])
      await expect(row(name)).toHaveCount(0);
    await expect(look).not.toContainText("Высота меню");
    await page.locator("[data-nav-open]").click();
    await expect(app.locator('[data-part="nav.sheet"]')).toBeVisible();
    await page.locator("[data-nav-open]").click();
    await expect(app.locator('[data-part="nav.sheet"]')).toHaveCount(0);

    // The capsule without a choice shows icons only: «None», and no second name for it.
    await page.locator('[data-section="nav-format"] .cb-option[data-value="seg"]').click();
    const label = (name: string) => row("Подписи").getByRole("button", { name, exact: true });
    await expect(label("Как в ядре")).toHaveCount(0);
    await expect(label("Нет")).toHaveAttribute("aria-pressed", "true");
    await expect(row("Текущий пункт").getByRole("button", { name: "Оттенок" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );

    await page.locator('[data-section="nav-format"] .cb-option[data-value="island"]').click();
    await expect(label("Как в ядре")).toHaveAttribute("aria-pressed", "true");
    await expect(app.locator("html")).not.toHaveAttribute("data-nav", /./);
    await row("Выравнивание").getByRole("button", { name: "По центру", exact: true }).click();
    await expect(app.locator("html")).toHaveAttribute("data-nav-pos", "center");
    // The edge moves the menu, and the pictures of the formats follow it.
    const picture = (format: string) =>
      page.locator(`[data-section="nav-format"] [data-value="${format}"] .theme-nav-phone`);
    await expect(picture("bar")).toHaveAttribute("data-place", "bottom");
    await expect(picture("seg")).toHaveAttribute("data-place", "top");
    await row("Расположение").getByRole("button", { name: "Сверху", exact: true }).click();
    await expect(app.locator("html")).toHaveAttribute("data-nav-place", "top");
    for (const format of ["bar", "island", "seg"])
      await expect(picture(format)).toHaveAttribute("data-place", "top");
    expect(
      await app.locator(".bottom-nav").evaluate((node) => node.getBoundingClientRect().top)
    ).toBeLessThan(40);
    // The format's own edge writes nothing.
    await row("Расположение").getByRole("button", { name: "Снизу", exact: true }).click();
    await expect(app.locator("html")).not.toHaveAttribute("data-nav-place", /./);

    // Hiding an item takes it out of the menu.
    await page.locator('[data-section="nav-items"] [data-toggle="devices"]').click();
    await expect(page.locator('[data-section="nav-items"] [data-toggle="home"]')).toHaveCount(0);
    await expect(app.locator('.bottom-nav [data-nav-item="devices"]')).toHaveCount(0);

    // A choice for a computer shows a computer.
    await page.locator('[data-section="nav-desktop"] .cb-option[data-value="topbar"]').click();
    await expect(app.locator(".nav-topbar")).toBeVisible();
    await expect(app.locator("html")).toHaveAttribute("data-nav-desktop", "topbar");
  });

  // The cabinet gives the room of its column to the page; the admin panel keeps its own menu.
  for (const format of ["topbar", "launcher"])
    test(`the admin panel keeps its menu under an active theme with «${format}»`, async ({
      page,
    }) => {
      await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
      const column = page.locator(".admin-sidebar");
      const item = column.locator(".admin-nav-item.active");
      await expect(item).toBeVisible();
      const widths = async () => [
        (await column.boundingBox())!.width,
        (await item.boundingBox())!.width,
      ];
      const before = await widths();
      await page.locator(".appearance-library [data-theme-create]").click();
      const create = page.locator(".theme-create-dialog");
      await create.locator('.cb-option[data-value="dark"]').click();
      await create.locator("[data-theme-name]").fill("Menu");
      await create.locator("[data-create]").click();
      await page.locator('.cb-rail-item[data-step="nav"]').click();
      await page.locator(`[data-section="nav-desktop"] [data-value="${format}"]`).click();
      await page.locator("[data-save]").click();
      await expect(page.locator("[data-save]")).toBeDisabled();
      await page.locator("[data-editor-back]").click();
      await page
        .locator("[data-theme-key]")
        .filter({ hasText: "Menu" })
        .locator(".theme-card-primary")
        .click();
      await expect(page.locator("html")).toHaveAttribute("data-nav-desktop", format);
      expect(await widths()).toEqual(before);
      await openAdminSection(page, "users");
      await expect(page).toHaveURL(/users/);
      // Back in the cabinet its page takes the room of the column again.
      await column.getByRole("button", { name: "Кабинет пользователя", exact: true }).click();
      const screen = page.locator(".phone-screen");
      await expect(screen).toBeVisible();
      await expect(screen).toHaveCSS(
        "padding-left",
        await screen.evaluate((node) => getComputedStyle(node).paddingRight)
      );
      // An administrator must also be able to get back without opening a direct URL.
      const entry = page.locator('[data-webapp-action="open-admin-panel"]');
      if (format === "launcher") {
        await expect(entry).toBeVisible();
        await entry.click();
      } else {
        await expect(entry).toBeHidden();
        await page.locator(".nav-topbar").getByRole("button", { name: "Админ-панель" }).click();
      }
      await expect(item).toBeVisible();
      expect(await widths()).toEqual(before);
    });
});
