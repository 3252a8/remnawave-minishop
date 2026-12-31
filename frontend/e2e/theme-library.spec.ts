import { test, expect, type Locator } from "@playwright/test";
import path from "node:path";
import { readFileSync } from "node:fs";
import { strToU8, zipSync, unzipSync } from "fflate";

const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";
const sample = path.resolve("../docs-site/public/demo/theme-examples.zip");

/** «⋮» of a theme's card, opened: the menu of its actions. */
async function menuOf(card: Locator): Promise<Locator> {
  await card.getByRole("button", { name: /^Ещё о теме/ }).click();
  const menu = card.page().locator(".cb-card-menu");
  await expect(menu).toBeVisible();
  return menu;
}

for (const viewport of [
  { width: 1280, height: 900 },
  { width: 390, height: 844 },
]) {
  test("theme library lifecycle " + viewport.width, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.context().addInitScript(() => {
      sessionStorage.setItem(
        "minishop-demo-settings-changes",
        JSON.stringify([["WEBAPP_TITLE", { value: "Production Preview", deleted: false }]])
      );
    });
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(url);
    const library = page.locator(".appearance-library");
    await expect(library).toBeVisible();
    const actionBar = library.locator(".appearance-action-bar");
    await expect(actionBar.getByRole("button")).toHaveCount(5);
    // One row on wide screens; on phones the actions wrap instead of scrolling
    // sideways, so every button stays inside the bar.
    const rows = await actionBar.getByRole("button").evaluateAll((buttons) => {
      const bar = buttons[0].closest(".appearance-action-bar")!.getBoundingClientRect();
      return buttons.map((button) => {
        const box = button.getBoundingClientRect();
        return {
          top: Math.round(box.top),
          inside: box.left >= bar.left - 1 && box.right <= bar.right + 1,
        };
      });
    });
    expect(rows.every((row) => row.inside)).toBe(true);
    expect(new Set(rows.map((row) => row.top)).size).toBe(viewport.width > 650 ? 1 : 3);
    await expect(library).not.toContainText("Новые темы добавляются в библиотеку");
    await expect(library).not.toContainText("Ваш магазин, ваш стиль");
    await expect(library).not.toContainText("Выберите тему, добавьте свою");
    await expect(library.locator(".library-theme-card")).toHaveCount(3);
    const grid = library.locator(".theme-library-grid");
    const gap = await grid.evaluate((node) => {
      const [first, second] = [...node.children].map((card) => card.getBoundingClientRect());
      return second.top > first.bottom
        ? { x: 16, y: (first.height + second.top - first.top) / 2 }
        : { x: (first.width + second.left - first.left) / 2, y: 16 };
    });
    await grid.click({ position: gap });
    await expect(library.locator("#appearance-themes")).not.toBeFocused();
    expect(
      await library.locator(".library-theme-card").evaluateAll((cards) =>
        cards.every((card) => {
          const actions = card.querySelector(".theme-card-actions");
          return (
            actions &&
            card.getBoundingClientRect().bottom - actions.getBoundingClientRect().bottom <= 20
          );
        })
      )
    ).toBe(true);
    await expect
      .poll(async () =>
        library
          .locator(".theme-screenshot img")
          .evaluateAll((images) =>
            images.every(
              (image) =>
                image instanceof HTMLImageElement && image.complete && image.naturalWidth > 0
            )
          )
      )
      .toBe(true);
    // Stage G: no «Appearance settings» and no gear; «Customize» opens the theme editor.
    await expect(page.locator(".appearance-preferences-card")).toHaveCount(0);
    const dark = library.locator('[data-theme-key="dark"]');
    await expect(dark.locator("[data-theme-tune]")).toHaveText("Настроить");
    const darkMenu = await menuOf(dark);
    await expect(darkMenu.locator("[data-theme-source]")).toBeVisible();
    await expect(darkMenu.getByRole("button", { name: "Удалить тему" })).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(darkMenu).toBeHidden();

    await library.getByRole("button", { name: "Добавить темы", exact: true }).click();
    let dialog = page.locator(".appearance-import-dialog");
    await expect(dialog).toBeVisible();
    await dialog.locator('input[type="file"]').setInputFiles(sample);
    await expect(dialog.locator(".import-candidate")).toHaveCount(2);
    const previewButton = dialog.getByRole("button", { name: "Посмотреть ocean", exact: true });
    await previewButton.press("Enter");
    let importPreview = page.locator(".appearance-preview-dialog");
    await expect(importPreview).toContainText("В теме нет изображения для предпросмотра");
    await expect(importPreview.locator("iframe")).toHaveCount(0);
    await expect(importPreview.locator(".dialog-close-button")).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(importPreview).toBeHidden();
    await expect(previewButton).toBeFocused();
    await dialog.getByRole("button", { name: /Установить/ }).click();
    await expect(dialog).toBeHidden();
    await expect(library.locator(".library-theme-card")).toHaveCount(5);
    await expect(library.locator('[data-theme-key="dark"]')).toHaveClass(/active/);

    const ocean = library.locator('[data-theme-key="ocean"]');
    const popupPromise = page.waitForEvent("popup");
    await ocean.locator(".theme-card-actions button").first().click();
    const preview = await popupPromise;
    await preview.waitForLoadState();
    await expect(preview).toHaveURL(/\/demo\/runtime\/home\?theme_preview=ocean$/);
    await expect(preview.locator(".app-shell")).toHaveClass(/theme-key-ocean/);
    await expect(preview.locator(".home-brand h1")).toHaveText("Production Preview");
    await expect(
      preview.locator('.home-brand img[src*="/demo/runtime/default-brand/default-logo.webp"]')
    ).toBeVisible();
    await expect(page.locator(".appearance-preview-dialog")).toHaveCount(0);
    await preview.close();

    await ocean.getByRole("button", { name: "Активировать", exact: true }).click();
    await expect(ocean).toHaveClass(/active/);
    let menu = await menuOf(ocean);
    await expect(menu.getByRole("button", { name: "Удалить тему", exact: true })).toBeDisabled();
    await page.keyboard.press("Escape");
    await library
      .locator('[data-theme-key="dark"]')
      .getByRole("button", { name: "Активировать", exact: true })
      .click();

    await library.getByRole("button", { name: "Добавить темы", exact: true }).click();
    dialog = page.locator(".appearance-import-dialog");
    await dialog.locator('input[type="file"]').setInputFiles(sample);
    await expect(dialog.getByRole("button", { name: /Установить/ })).toBeDisabled();
    const update = unzipSync(readFileSync(sample));
    update["ocean/preview.webp"] = new Uint8Array(
      readFileSync(path.resolve("../backend/bot/app/web/themes/ascii/preview.webp"))
    );
    update["ocean/theme-package.json"] = strToU8(
      JSON.stringify({
        schema_version: 1,
        version: "2.0.0",
        preview: "preview.webp",
        compatibility: { theme_api: 1 },
      })
    );
    await dialog.getByRole("button", { name: "Назад", exact: true }).click();
    await dialog.locator('input[type="file"]').setInputFiles({
      name: "update.zip",
      mimeType: "application/zip",
      buffer: Buffer.from(zipSync(update)),
    });
    await dialog.getByRole("button", { name: "Посмотреть ocean", exact: true }).click();
    importPreview = page.locator(".appearance-preview-dialog");
    const importedImage = importPreview.locator(".theme-screenshot img");
    await expect(importedImage).toBeVisible();
    await expect
      .poll(() => importedImage.evaluate((image) => (image as HTMLImageElement).naturalWidth))
      .toBeGreaterThan(0);
    await importPreview.locator(".dialog-head button").click();
    await dialog.getByRole("combobox", { name: "Если тема уже установлена", exact: true }).click();
    await page.getByRole("option", { name: /Обновить/ }).click();
    await dialog.getByRole("button", { name: /Установить/ }).click();
    await expect(dialog).toBeHidden();
    menu = await menuOf(ocean);
    await menu.getByRole("button", { name: "Вернуть предыдущую версию", exact: true }).click();
    await expect(menu).toBeHidden();

    menu = await menuOf(ocean);
    await menu.getByRole("button", { name: "Скачать", exact: true }).click();
    const exportDialog = page
      .locator(".dialog-card")
      .filter({ has: page.getByRole("button", { name: "Скачать ZIP", exact: true }) });
    await expect(exportDialog.getByRole("textbox")).toHaveValue("ocean");
    await expect(exportDialog.getByRole("checkbox")).toBeChecked();
    await expect(
      exportDialog.getByRole("button", { name: "Скачать ZIP", exact: true })
    ).toBeEnabled();
    await exportDialog.getByRole("textbox").fill("my-ocean");
    const downloadPromise = page.waitForEvent("download");
    await exportDialog.getByRole("button", { name: "Скачать ZIP", exact: true }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toBe("my-ocean-1.0.0.zip");
    menu = await menuOf(ocean);
    await menu.getByRole("button", { name: "Удалить тему", exact: true }).click();
    const removeDialog = page
      .locator(".dialog-card")
      .filter({ has: page.getByRole("heading", { name: "Удалить тему", exact: true }) });
    await removeDialog.getByRole("button", { name: "Удалить тему", exact: true }).click();
    await expect(ocean).toHaveCount(0);
    expect(
      await library.evaluate((element) => element.scrollWidth <= element.clientWidth + 1)
    ).toBe(true);
    expect(errors).toEqual([]);
  });
}

for (const width of [1024, 1440]) {
  test(`every card's buttons fit and «⋮» opens at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(url);
    // A theme of the older format: «Colours and logo» stands where «Customize» does.
    await page.getByRole("button", { name: "Добавить темы", exact: true }).first().click();
    const add = page.locator(".appearance-import-dialog");
    await add.locator('input[type="file"]').setInputFiles("../examples/theme-effects/tilt.zip");
    await add.getByRole("button", { name: /Установить/ }).click();
    await expect(add).toBeHidden();
    await expect(page.locator('[data-theme-key="tilt"] [data-theme-look-open]')).toBeVisible();
    const groups = [
      { cards: page.locator(".appearance-library .library-theme-card"), more: /^Ещё о теме/ },
      { cards: page.locator("[data-checkout-layouts] [data-layout-key]"), more: /^Ещё действия с/ },
    ];
    for (const { cards, more } of groups) {
      await expect(cards.first()).toBeVisible();
      for (const card of await cards.all()) {
        await card.scrollIntoViewIfNeeded();
        const trigger = card.getByRole("button", { name: more });
        await expect(trigger).toBeVisible();
        // Inside the card and nothing of its row hidden past an edge.
        const fits = await card.evaluate((node, label) => {
          const box = node.getBoundingClientRect();
          const button = [...node.querySelectorAll("button")].find((item) =>
            new RegExp(label).test(item.getAttribute("aria-label") || "")
          );
          const own = button!.getBoundingClientRect();
          const rows = [...node.querySelectorAll(".theme-card-actions, .cb-card-actions")];
          return (
            own.left >= box.left - 1 &&
            own.right <= box.right + 1 &&
            rows.every((row) => row.scrollWidth <= row.clientWidth + 1)
          );
        }, more.source);
        expect(fits, (await card.getAttribute("data-theme-key")) ?? "").toBe(true);
        await trigger.click();
        await expect(page.locator(".cb-card-menu")).toBeVisible();
        await page.keyboard.press("Escape");
        await expect(page.locator(".cb-card-menu")).toBeHidden();
      }
    }
  });
}

for (const lang of ["ru", "en"])
  test(`a card keeps both groups of buttons and whole labels at every width (${lang})`, async ({
    page,
  }) => {
    await page.goto(`/demo/runtime/admin/appearance?lang=${lang}`);
    await page
      .getByRole("button", { name: /^(Добавить темы|Add themes)$/ })
      .first()
      .click();
    const add = page.locator(".appearance-import-dialog");
    await add.locator('input[type="file"]').setInputFiles("../examples/theme-effects/tilt.zip");
    await add.getByRole("button", { name: /Установить|Install/ }).click();
    await expect(add).toBeHidden();
    await expect(page.locator("[data-theme-look-open]")).toBeVisible();
    // 1101 px gives the narrowest card of the grid.
    for (const width of [320, 390, 480, 660, 1024, 1101, 1280, 1440, 1550, 1920]) {
      await page.setViewportSize({ width, height: 900 });
      const wrong = () =>
        page.locator(".library-theme-card .theme-card-actions").evaluateAll((rows) =>
          rows.flatMap((row) => {
            const buttons = [...row.querySelectorAll("button")];
            const middle = (node: Element) => {
              const box = node.getBoundingClientRect();
              return Math.round(box.top + box.height / 2);
            };
            const edge = row.getBoundingClientRect().right + 1;
            return buttons
              .filter(
                (node) =>
                  // On narrow cards the tools can wrap together, never individually.
                  Math.abs(middle(node) - middle(node.parentElement!.querySelector("button")!)) >
                    1 ||
                  (row.clientWidth >= 350 && Math.abs(middle(node) - middle(buttons[0])) > 1) ||
                  (node.hasAttribute("data-theme-tune") &&
                    (!node.innerText.trim() || !node.querySelector("svg"))) ||
                  node.scrollWidth > node.clientWidth + 1 ||
                  node.getBoundingClientRect().right > edge ||
                  // An icon alone still says what it does.
                  !(node.innerText.trim() || (node.title && node.getAttribute("aria-label")))
              )
              .map((node) => node.outerHTML.slice(0, 160));
          })
        );
      await expect.poll(wrong, `${width}`).toEqual([]);
      await expect(page.locator(".theme-card-primary").first()).toHaveText(/\S/);
      await expect(page.locator("[data-theme-tune] .theme-card-tool-label").first()).toBeVisible();
    }
  });

test("«⋮» chooses the scheme a theme opens in", async ({ page }) => {
  await page.goto(url);
  const dark = page.locator('.appearance-library [data-theme-key="dark"]');
  let menu = await menuOf(dark);
  await expect(menu.locator('[data-theme-scheme="dark"]')).toHaveAttribute("aria-pressed", "true");
  await menu.locator('[data-theme-scheme="light"]').click();
  await expect(menu).toBeHidden();
  menu = await menuOf(dark);
  await expect(menu.locator('[data-theme-scheme="light"]')).toHaveAttribute("aria-pressed", "true");
});

test("theme import rejects unsafe archives and protected keys", async ({ page }) => {
  await page.goto(url);
  await page
    .locator(".appearance-library")
    .getByRole("button", { name: "Добавить темы", exact: true })
    .click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "bad.zip",
    mimeType: "application/zip",
    buffer: Buffer.from(zipSync({ "../escape/theme.json": strToU8("{}") })),
  });
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(dialog.getByRole("button", { name: /Установить/ })).toHaveCount(0);
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "protected.zip",
    mimeType: "application/zip",
    buffer: Buffer.from(zipSync({ "dark/theme.json": strToU8(JSON.stringify({ key: "dark" })) })),
  });
  await expect(dialog.locator(".import-candidate")).toHaveCount(1);
  await expect(dialog.getByRole("button", { name: /Установить/ })).toBeDisabled();
});

test("saves a captured theme preview", async ({ page }) => {
  await page.route("**/demo/runtime/**", async (route) => {
    if (route.request().resourceType() !== "document") {
      await route.continue();
      return;
    }
    const response = await route.fetch();
    await route.fulfill({
      response,
      headers: {
        ...response.headers(),
        "content-security-policy":
          "default-src 'self'; script-src 'self' 'unsafe-inline' https://telegram.org; " +
          "frame-src 'self' https://oauth.telegram.org; " +
          "frame-ancestors 'self' https://web.telegram.org https://t.me; " +
          "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; " +
          "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net data:; " +
          "img-src 'self' data: blob: https:; connect-src 'self' https://oauth.telegram.org; " +
          "object-src 'none'; base-uri 'self'; form-action 'self'",
      },
    });
  });
  await page.goto(url);
  const library = page.locator(".appearance-library");
  const theme = library.locator('[data-theme-key="dark"]');
  const previewImage = theme.locator(".theme-screenshot img");

  let menu = await menuOf(theme);
  await menu.getByRole("button", { name: "Сохранить превью", exact: true }).click();

  await expect(previewImage).toHaveAttribute("src", /^data:image\/png/, { timeout: 20_000 });
  menu = await menuOf(theme);
  await expect(menu.getByRole("button", { name: "Сохранить превью", exact: true })).toBeEnabled();
});

for (const viewport of [
  { name: "desktop", width: 1280, height: 900 },
  { name: "mobile", width: 390, height: 844 },
]) {
  test(`exports a built-in theme with its original key on ${viewport.name}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto(url);
    const library = page.locator(".appearance-library");
    const menu = await menuOf(library.locator('[data-theme-key="dark"]'));
    await menu.getByRole("button", { name: "Скачать", exact: true }).click();
    const dialog = page
      .locator(".dialog-card")
      .filter({ has: page.getByRole("button", { name: "Скачать ZIP", exact: true }) });

    await expect(dialog.getByRole("textbox")).toHaveValue("dark");
    await expect(dialog.getByRole("checkbox")).toBeChecked();
    const downloadPromise = page.waitForEvent("download");
    await dialog.getByRole("button", { name: "Скачать ZIP", exact: true }).click();
    expect((await downloadPromise).suggestedFilename()).toBe("dark.zip");
  });
}

test("imported admin theme applies without toggling its checkbox", async ({ page }) => {
  await page.goto(url);
  const library = page.locator(".appearance-library");
  await library.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "admin-theme.zip",
    mimeType: "application/zip",
    buffer: Buffer.from(
      zipSync({
        "admin-theme/theme.json": strToU8(
          JSON.stringify({
            key: "admin-theme",
            names: { ru: "Admin theme", en: "Admin theme" },
            enabled: true,
            use_in_admin: true,
            tokens: {
              color_scheme: "dark",
              bg: "#123456",
              admin_bg: "#123456",
              home_logo_scale_mobile: 125,
              radius: "0px",
            },
          })
        ),
      })
    ),
  });
  await dialog.getByRole("button", { name: /Установить/ }).click();
  await expect(dialog).toBeHidden();
  const theme = library.locator('[data-theme-key="admin-theme"]');
  await theme.getByRole("button", { name: "Активировать", exact: true }).click();
  await expect(page.locator(".app-shell")).toHaveClass(/theme-key-admin-theme/);
  // Its tokens are applied as they are; «use in the admin panel» is in «⋮».
  await expect
    .poll(() =>
      page
        .locator(".app-shell")
        .evaluate((node) => getComputedStyle(node).getPropertyValue("--radius").trim())
    )
    .toBe("0px");
  const menu = await menuOf(theme);
  await expect(menu.locator("[data-theme-admin-use]")).toHaveAttribute("aria-pressed", "true");
});

for (const layout of [
  { name: "wide", width: 1600, addCardFillsRow: false },
  { name: "desktop", width: 1280, addCardFillsRow: true },
  { name: "mobile", width: 390, addCardFillsRow: true },
]) {
  test(`theme grid cards in one row have equal heights on ${layout.name}`, async ({ page }) => {
    await page.setViewportSize({ width: layout.width, height: 900 });
    await page.goto(url);
    const library = page.locator(".appearance-library");
    await expect(library.locator(".library-theme-card")).toHaveCount(3);
    const metrics = await library.locator(".theme-library-grid").evaluate((grid) => {
      const themes = [...grid.querySelectorAll(".library-theme-card")];
      const addCard = grid.querySelector(".theme-add-card");
      return {
        gridWidth: grid.getBoundingClientRect().width,
        themeWidth: themes[0]?.getBoundingClientRect().width || 0,
        addCardWidth: addCard?.getBoundingClientRect().width || 0,
        addCardHeight: addCard?.getBoundingClientRect().height || 0,
        themes: themes.map((card) => {
          const { top, height } = card.getBoundingClientRect();
          return { top: Math.round(top), height };
        }),
      };
    });
    for (const { top, height } of metrics.themes) {
      const row = metrics.themes.filter((theme) => theme.top === top);
      for (const theme of row) expect(Math.abs(theme.height - height)).toBeLessThanOrEqual(1);
    }
    const themeHeight = Math.min(...metrics.themes.map((theme) => theme.height));
    // Beside a theme the add card has its height; on a row of its own it is a low strip.
    if (layout.addCardFillsRow) {
      expect(metrics.addCardHeight).toBeGreaterThan(0);
      expect(metrics.addCardHeight).toBeLessThan(themeHeight * 0.75);
    } else expect(Math.abs(metrics.addCardHeight - themeHeight)).toBeLessThanOrEqual(1);
    expect(metrics.addCardWidth).toBeCloseTo(
      layout.addCardFillsRow ? metrics.gridWidth : metrics.themeWidth,
      0
    );
  });
}

test("theme library supports repository review, Escape and archive drop", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url);
  const library = page.locator(".appearance-library");
  await library.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.getByRole("button", { name: "Git-репозиторий", exact: true }).click();
  await dialog.locator('input[type="url"]').fill("https://gitlab.com/author/group/themes");
  await dialog.getByRole("button", { name: "Найти темы", exact: true }).click();
  await expect(dialog.locator(".import-candidate")).toHaveCount(2);
  await expect(dialog.locator(":focus")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await library.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const transfer = await page.evaluateHandle(
    (bytes) => {
      const data = new DataTransfer();
      data.items.add(new File([new Uint8Array(bytes)], "dropped.zip", { type: "application/zip" }));
      return data;
    },
    Array.from(readFileSync(sample))
  );
  await dialog.locator(".import-drop").dispatchEvent("drop", { dataTransfer: transfer });
  await expect(dialog.locator(".import-candidate")).toHaveCount(2);
  await expect(dialog.getByRole("button", { name: /Установить/ })).toBeEnabled();
  await expect(dialog.locator(":focus")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});

for (const width of [1280, 390]) {
  test("legacy theme without metadata remains usable " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors: string[] = [];
    const thumbnails: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("request", (request) => {
      if (request.url().includes("CustomTheme/preview")) thumbnails.push(request.url());
    });
    await page.route("**/themes/ascii/preview.webp*", (route) =>
      route.fulfill({
        status: 200,
        contentType: "image/webp",
        body: "broken image",
      })
    );
    await page.goto(url + "&mock=legacy-themes");
    const library = page.locator(".appearance-library");
    const theme = library.locator('[data-theme-key="CustomTheme"]');
    await expect(theme).toBeVisible();
    await expect(theme).toHaveClass(/active/);
    await expect(theme.locator(".theme-screenshot img")).toHaveCount(0);
    await expect(theme.locator(".theme-screenshot")).toContainText("Автор не добавил скриншот");
    const popupPromise = page.waitForEvent("popup");
    await theme.locator(".theme-card-actions button").first().click();
    const preview = await popupPromise;
    await preview.waitForLoadState();
    await expect(preview).toHaveURL(/theme_preview=CustomTheme/);
    await expect(preview.locator(".app-shell")).toHaveClass(/theme-key-customtheme/);
    await expect(page.locator(".appearance-preview-dialog")).toHaveCount(0);
    await preview.close();
    await library
      .locator('[data-theme-key="dark"]')
      .getByRole("button", { name: "Активировать", exact: true })
      .click();
    await theme.getByRole("button", { name: "Активировать", exact: true }).click();
    await expect(theme).toHaveClass(/active/);
    // Of the old format: not in the editor until it is moved into it; «⋮» stays.
    await expect(theme.locator("[data-theme-tune]")).toHaveCount(0);
    const menu = await menuOf(theme);
    await expect(menu.locator("[data-theme-source]")).toBeVisible();
    await page.keyboard.press("Escape");
    expect(
      await library.evaluate((element) => element.scrollWidth <= element.clientWidth + 1)
    ).toBe(true);
    await expect(library.locator('[data-theme-key="ascii"] .theme-screenshot')).toContainText(
      "Автор не добавил скриншот"
    );
    expect(thumbnails).toEqual([]);
    expect(errors).toEqual([]);
  });
}
