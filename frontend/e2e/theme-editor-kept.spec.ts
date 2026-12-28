import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";

// What the owner did in the theme editor is never lost without a word: the draft, the steps
// back that ask first, the undo of a replaced section, and a list moved by the keyboard.
const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

async function create(page: Page, name = "Mine") {
  await page.locator(".appearance-library [data-theme-create]").click();
  const dialog = page.locator(".theme-create-dialog");
  await dialog.locator('.cb-option[data-value="dark"]').click();
  await dialog.locator("[data-theme-name]").fill(name);
  await dialog.locator("[data-create]").click();
  await expect(page.locator(".cb-editor")).toBeVisible();
}
async function section(page: Page, step: string) {
  await page.locator(`.cb-rail-item[data-step="${step}"]`).click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", step);
}
const name = (page: Page) => page.locator('[data-section="about"] input');
const state = (page: Page) => page.locator(".cb-editor-state");
const dialog = (page: Page) => page.getByRole("dialog").last();
async function leave(page: Page) {
  await page.locator("[data-editor-back]").click();
  await dialog(page).getByRole("button", { name: "Выйти" }).click();
  await expect(page.locator(".cb-editor")).toHaveCount(0);
}
const openMine = (page: Page) =>
  page.locator('.library-theme-card[data-theme-key="mine"] [data-theme-tune]').click();

test.describe("the theme editor keeps the owner's work", () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  test.beforeEach(async ({ page }) => {
    await page.goto(url);
    await create(page);
  });

  test("a change made right before leaving is in the draft; dropped, the draft is gone", async ({
    page,
  }) => {
    await name(page).fill("Last word");
    await leave(page);
    await openMine(page);
    await expect(page.locator("[data-from-draft]")).toBeVisible();
    await expect(name(page)).toHaveValue("Last word");

    await page.locator("[data-draft-drop]").click();
    await expect(dialog(page)).toContainText("Отбросить черновик?");
    await dialog(page).getByRole("button", { name: "Отбросить" }).click();
    await expect(name(page)).toHaveValue("Mine");
    await expect(page.locator("[data-from-draft]")).toHaveCount(0);
    await page.locator("[data-editor-back]").click();
    await openMine(page);
    await expect(name(page)).toHaveValue("Mine");
    await expect(page.locator("[data-from-draft]")).toHaveCount(0);
  });

  test("a step back over unsaved changes asks first", async ({ page }) => {
    await name(page).fill("Second");
    await page.locator("[data-save]").click();
    await expect(state(page)).toContainText("Сохранено");
    await name(page).fill("Unsaved");
    await page.getByRole("button", { name: "История версий" }).click();
    await page.locator("[data-rollback]").click();
    await expect(dialog(page)).toContainText("несохранённые изменения");
    await dialog(page).getByRole("button", { name: "Оставить" }).click();
    await expect(name(page)).toHaveValue("Unsaved");
    await page.locator("[data-rollback]").click();
    await dialog(page).getByRole("button", { name: "Вернуть и стереть" }).click();
    await expect(name(page)).toHaveValue("Mine");
  });

  test("what is changed while the theme is being saved stays", async ({ page }) => {
    await name(page).fill("Sent");
    await page.evaluate(() => {
      document.querySelector<HTMLElement>("[data-save]")!.click();
      const input = document.querySelector<HTMLInputElement>('[data-section="about"] input')!;
      input.value = "Typed on";
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await expect(page.locator("[data-history]")).toHaveCount(0);
    await expect(state(page)).toHaveText("Не сохранено");
    await expect(page.locator("[data-save]")).toBeEnabled();
    await expect(name(page)).toHaveValue("Typed on");
    await page.getByRole("button", { name: "История версий" }).click();
    await expect(page.locator("[data-history] li")).toHaveCount(2);
  });

  test("the reason «Save» is off is said in every section", async ({ page }) => {
    await name(page).fill("");
    await section(page, "colors");
    await expect(page.locator("[data-save]")).toBeDisabled();
    await expect(state(page)).toHaveText("Не сохранено: у темы нет названия");
  });

  test("a section put back and a computer's list switched off can be undone", async ({ page }) => {
    await section(page, "home");
    const hidden = page.locator('.cb-blocks-row.is-hidden[data-block="traffic"]');
    await page.locator('[data-toggle="traffic"]').click();
    await expect(hidden).toHaveCount(1);
    await page.locator("[data-restore]").click();
    await expect(hidden).toHaveCount(0);
    const undo = page.locator("[data-section-undo]");
    await expect(undo).toContainText("Раздел вернулся");
    await undo.getByRole("button").click();
    await expect(hidden).toHaveCount(1);
    await expect(undo).toHaveCount(0);

    const desktop = page.getByRole("switch", { name: /Отдельно для компьютера/ });
    await desktop.click();
    await expect(page.locator(".cb-blocks")).toHaveCount(2);
    await desktop.click();
    await expect(page.locator(".cb-blocks")).toHaveCount(1);
    await undo.getByRole("button").click();
    await expect(page.locator(".cb-blocks")).toHaveCount(2);
  });

  test("another palette, font or background is a look, not a loss", async ({ page }) => {
    const undo = page.locator("[data-section-undo]");
    const option = (section: string, value: string) =>
      page.locator(`[data-section="${section}"] .cb-option[data-value="${value}"]`);
    await section(page, "colors");
    const bg = page.locator('[data-token="bg"] input').first();
    const background = () =>
      page
        .frameLocator(".theme-preview-frame")
        .locator(".app-shell")
        .evaluate((node) => getComputedStyle(node).getPropertyValue("--bg").trim());
    const before = await background();
    await option("palette", "ocean").click();
    // Nothing of the owner's was there: there is nothing to undo.
    await expect(undo).toHaveCount(0);
    await bg.evaluate((input: HTMLInputElement) => {
      input.value = "#123456";
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await expect.poll(background).toBe("#123456");
    await option("palette", "rose").click();
    await expect(undo).toContainText("заменила ваши цвета");
    await undo.getByRole("button").click();
    await expect.poll(background).toBe("#123456");
    expect(before).not.toBe("#123456");

    await section(page, "backdrop");
    await option("background", "media").click();
    await page.locator('[data-section="background"] [data-media-open]').first().click();
    const library = page.locator(".media-dialog");
    await library.locator('[data-media-tab="pictures"]').click();
    await library.locator("[data-picture]").first().click();
    await library.locator("[data-media-choose]").click();
    const place = page.locator('[data-section="background"] [data-media-place]').first();
    const picture = await place.getAttribute("data-value");
    expect(picture).toContain("builtin:");
    await option("background", "dots").click();
    await expect(place).toHaveCount(0);
    await option("background", "media").click();
    await expect(place).toHaveAttribute("data-value", picture!);
    await option("background", "plain").click();
    await expect(page.locator("[data-differs]")).toHaveCount(0);
  });

  test("a block moved by the keyboard keeps the focus and says its place", async ({ page }) => {
    await section(page, "home");
    const list = page.locator(".cb-blocks").first();
    const handle = page.getByRole("button", { name: "Перетащить блок «Логотип»" });
    await handle.focus();
    await page.keyboard.press("ArrowDown");
    await expect(handle).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(list.locator("[data-block]").nth(2)).toHaveAttribute("data-block", "logo");
    await expect(list.locator("[aria-live]")).toContainText("Логотип: место 3 из");

    // At the top the arrow that still works takes the focus.
    const row = list.locator('[data-block="logo"]');
    await row.locator('[data-move="up"]').focus();
    await page.keyboard.press("Enter");
    await expect(row.locator('[data-move="up"]')).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(row.locator('[data-move="down"]')).toBeFocused();
  });

  test("the keys stay in the window when the pressed button goes", async ({ page }) => {
    await section(page, "home");
    await page.locator('[data-toggle="traffic"]').click();
    await page.locator("[data-restore]").focus();
    await page.keyboard.press("Enter");
    await expect(page.locator(".cb-editor-middle")).toBeFocused();
    await page.locator("[data-section-undo] button").focus();
    await page.keyboard.press("Enter");
    await page.keyboard.press("Escape");
    await expect(dialog(page)).toContainText("Выйти без сохранения?");
    await page.keyboard.press("Escape");
    await leave(page);

    // «Back» of a review goes with the review.
    await page.getByRole("button", { name: "Добавить темы", exact: true }).first().click();
    const importing = page.locator(".appearance-import-dialog");
    await importing.getByRole("button", { name: /пример/i }).click();
    await importing.getByRole("button", { name: "Назад" }).click();
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    await page.keyboard.press("Escape");
    await expect(importing).toHaveCount(0);
  });

  test("a long name of a customer's state leaves the button of the full screen whole", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1100, height: 800 });
    const pane = page.locator(".cb-editor-aside");
    await page.locator("[data-preview-state] button").first().click();
    await page.getByRole("option", { name: "Устройства без лимита" }).click();
    const edge = await pane.boundingBox();
    const button = await page.locator("[data-preview-large]").boundingBox();
    expect(button!.x + button!.width).toBeLessThanOrEqual(edge!.x + edge!.width);
  });

  test("a ZIP over a theme of the editor says whose settings stay", async ({ page }) => {
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Скачать ZIP" }).click();
    const zip = await (await download).path();
    await page.locator("[data-editor-back]").click();
    await page.getByRole("button", { name: "Добавить темы", exact: true }).first().click();
    const importing = page.locator(".appearance-import-dialog");
    await importing.locator('input[type="file"]').setInputFiles({
      name: "mine.zip",
      mimeType: "application/zip",
      buffer: readFileSync(zip),
    });
    const note = importing.locator('[data-import-warning="editor_settings"]');
    await expect(importing.locator(".import-candidate").first()).toBeVisible();
    await expect(note).toHaveCount(0);
    await importing.getByLabel("Если тема уже установлена").click();
    await page.getByRole("option", { name: /Обновить/ }).click();
    await expect(note).toContainText("Истории версий");
  });

  test("removing a theme of the editor says that nothing brings it back", async ({ page }) => {
    await page.locator("[data-editor-back]").click();
    await page.getByRole("button", { name: "Ещё о теме «Mine»" }).click();
    await page.getByRole("button", { name: "Удалить тему" }).click();
    await expect(dialog(page)).toContainText("вернуть их нельзя");
  });

  test("a damaged font and a file the menu cannot draw are refused with the reason", async ({
    page,
  }) => {
    await section(page, "type");
    const role = page.locator('[data-font-file="ui"]');
    const font = (buffer: Buffer) =>
      role.locator('input[type="file"]').setInputFiles({ name: "a.woff2", mimeType: "", buffer });
    await font(Buffer.concat([Buffer.from("wOF2"), Buffer.alloc(300)]));
    await expect(role.getByRole("alert")).toHaveText("Файл повреждён или это не шрифт");
    await font(Buffer.alloc(301 * 1024));
    await expect(role.getByRole("alert")).toHaveText("Файл больше 300 КБ");
    await expect(page.locator(".cb-editor")).toBeVisible();

    await section(page, "icons");
    const row = page.locator(".theme-icon-row").first();
    const before = await row.locator("strong").boundingBox();
    await row.locator('input[type="file"]').setInputFiles({
      name: "photo.jpg",
      mimeType: "image/jpeg",
      buffer: Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0, 0]),
    });
    await expect(row.getByRole("alert")).toContainText("SVG, PNG или WebP");
    await expect(row).toHaveAttribute("data-icon-row", "core");
    // The reason takes no room from the name of the item.
    expect((await row.locator("strong").boundingBox())!.height).toBe(before!.height);
  });
});

for (const theme of ["dark", "windows95"]) {
  test(`the main buttons of the editor are read in the light admin: ${theme}`, async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem("rw_webapp_theme_mode_v1", "light"));
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(url);
    if (theme !== "dark") {
      const card = page.locator(`.library-theme-card[data-theme-key="${theme}"]`);
      await card.getByRole("button", { name: "Активировать" }).click();
      await expect(card).toHaveClass(/active/);
    }
    await create(page);
    await name(page).fill("Light");
    await section(page, "type");
    const contrast = (selector: string) =>
      page
        .locator(selector)
        .first()
        .evaluate((node) => {
          const canvas = document.createElement("canvas").getContext("2d")!;
          const light = (color: string) => {
            canvas.fillStyle = color;
            canvas.fillRect(0, 0, 1, 1);
            const [r, g, b] = [...canvas.getImageData(0, 0, 1, 1).data].map((part) => {
              const value = part / 255;
              return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
            });
            return 0.2126 * r + 0.7152 * g + 0.0722 * b;
          };
          const style = getComputedStyle(node);
          const drawn = /(?:rgba?|color)\([^)]*\)/.exec(style.backgroundImage)?.[0];
          const pair = [light(style.color), light(drawn || style.backgroundColor)];
          return (Math.max(...pair) + 0.05) / (Math.min(...pair) + 0.05);
        });
    expect(await contrast("[data-save]")).toBeGreaterThan(4.5);
    expect(await contrast(".ui-file-input-control button")).toBeGreaterThan(4.5);
  });
}
