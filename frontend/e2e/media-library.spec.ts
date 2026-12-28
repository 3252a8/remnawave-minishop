/** One media library for the templates, «Tariffs» and the themes, without reloading the page. */
import { test, expect } from "@playwright/test";

import {
  chooseMedia,
  closeMedia,
  editTemplate,
  mediaUploaded,
  mediaWindow,
  openMedia,
  url,
  watchErrors,
} from "./checkoutEditor";

const PICTURE = {
  name: "own.svg",
  mimeType: "image/svg+xml",
  buffer: Buffer.from(
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30"><rect width="40" height="30" fill="#e0a"/></svg>'
  ),
};

test("a picture uploaded in a template is in «Tariffs» and in a theme at once", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await page.evaluate(() => Object.assign(window, { sameDocument: true }));

  // A template's tariff takes an upload straight into its place.
  const editor = await editTemplate(page, "Моя витрина");
  const standard = editor.locator('.cb-look[data-tariff="standard"]');
  await standard.locator('input[type="file"]').setInputFiles(PICTURE);
  await expect(standard.locator("[data-media-place]")).toHaveAttribute("data-value", /./);
  await editor.locator("[data-editor-back]").click();
  await page.getByRole("button", { name: "Выйти без сохранения", exact: true }).click();

  // «Tariffs» offers it and keeps it: the tariff holds the picture.
  await page.getByRole("button", { name: "Тарифы", exact: true }).click();
  await page.getByRole("button", { name: "Настроить", exact: true }).first().click();
  const look = page.locator(".tariff-look-picture");
  await openMedia(look);
  await expect(mediaUploaded(page)).toHaveCount(1);
  await chooseMedia(page, mediaUploaded(page));
  await expect(look.locator("[data-media-place]")).toHaveAttribute("data-value", /./);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: /^Сохранить/ })
    .click();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  // A theme sees it too, with the tariff that keeps it from being deleted.
  await page.getByRole("button", { name: "Внешний вид", exact: true }).click();
  await page.getByRole("button", { name: "Настроить «По умолчанию»" }).click();
  await page.locator('.cb-rail-item[data-step="backdrop"]').click();
  await page.locator('[data-section="background"] .cb-option[data-value="media"]').click();
  await openMedia(page.locator("[data-media-picker]").first());
  const card = mediaUploaded(page);
  await expect(card).toHaveCount(1);
  await expect(card).toContainText("Используется · 1");
  await card.click();
  await expect(mediaWindow(page).locator("[data-media-info]")).toContainText("Тариф");
  await mediaWindow(page).getByRole("button", { name: "Удалить…" }).click();
  const ask = page.locator(".cb-picture-delete");
  await expect(ask).toContainText("Пока она там, удалить её нельзя");
  await expect(ask.getByRole("button", { name: "Удалить", exact: true })).toBeDisabled();
  await ask.getByRole("button", { name: "Отмена" }).click();
  await closeMedia(page);

  expect(await page.evaluate(() => "sameDocument" in window)).toBe(true);
  expect(errors).toEqual([]);
});

test("a picture of the library becomes the icon of the tab and leaves the logo alone", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await page.getByRole("button", { name: "Настроить «По умолчанию»" }).click();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  await page.locator('[data-expand="logo"]').click();
  const logo = page.locator('[data-section="logo"]');
  // The demo shop has no logo of its own.
  const picture = logo.locator(".theme-logo-picture").first().locator("img");
  await expect(picture).toHaveCount(0);
  await logo.getByRole("switch", { name: "Отдельный значок вкладки" }).click();
  await logo.locator("[data-favicon]").getByRole("button", { name: "Медиатека" }).click();
  const library = mediaWindow(page);
  await library.locator('input[type="file"]').setInputFiles(PICTURE);
  await expect(mediaUploaded(page)).toHaveCount(1);
  await library.locator("[data-media-choose]").click();
  await expect(library).toHaveCount(0);
  await expect(logo.locator("[data-favicon] img")).toHaveAttribute("src", /1111111111111111/);
  await expect(picture).toHaveCount(0);
});

for (const width of [390, 1280])
  test(`the upload tile is one button inside its cell and takes a dropped file: ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto(url);
    await page.getByRole("button", { name: "Настроить «По умолчанию»" }).click();
    await page.locator('.cb-rail-item[data-step="backdrop"]').click();
    await page.locator('[data-section="background"] .cb-option[data-value="media"]').click();
    await openMedia(page.locator("[data-media-picker]").first());
    const grid = mediaWindow(page).locator('[data-picture-group="uploaded"]');
    const tile = grid.locator(".cb-upload-tile");
    await expect(tile).toHaveAccessibleName("Загрузить");
    // The cell and everything drawn in it: nothing sticks out, a long word neither.
    const fits = () =>
      tile.evaluate((button) => {
        const cell = button.getBoundingClientRect();
        const column = parseFloat(getComputedStyle(button.closest("section")!).gridTemplateColumns);
        const inside = [...button.children].every((part) => {
          const box = part.getBoundingClientRect();
          return (
            box.left >= cell.left &&
            box.right <= cell.right &&
            box.top >= cell.top &&
            box.bottom <= cell.bottom
          );
        });
        return inside && Math.abs(cell.width - column) < 1 && button.scrollWidth <= cell.width;
      });
    expect(await fits()).toBe(true);
    const label = tile.locator("span");
    await label.evaluate(
      (node) => (node.textContent = "Donaudampfschifffahrtsgesellschaft hochladen")
    );
    expect(await fits()).toBe(true);
    await label.evaluate((node) => (node.textContent = "Загрузить"));

    const drop = (name: string, type: string, body: string) =>
      page
        .evaluateHandle(
          ([name, type, body]) => {
            const data = new DataTransfer();
            data.items.add(new File([body], name, { type }));
            return data;
          },
          [name, type, body]
        )
        .then((dataTransfer) => tile.dispatchEvent("drop", { dataTransfer }));
    // What it does not take is said over the whole row of the grid.
    await drop("notes.txt", "text/plain", "notes");
    const why = grid.getByRole("alert");
    await expect(why).toBeVisible();
    const colour = (node: Element) => getComputedStyle(node).color;
    expect(await why.evaluate(colour)).not.toBe(await tile.evaluate(colour));
    const row = await why.boundingBox();
    expect(row!.width).toBeGreaterThan((await tile.boundingBox())!.width * 1.5);
    await drop(PICTURE.name, PICTURE.mimeType, PICTURE.buffer.toString());
    await expect(mediaUploaded(page)).toHaveCount(1);
    await expect(why).toHaveCount(0);
  });
