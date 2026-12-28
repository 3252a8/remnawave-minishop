/** Where the owner finds the pictures, colours and words of tariffs, and that they act. */
import { test, expect, type Locator, type Page } from "@playwright/test";

import {
  card,
  chooseMedia,
  chooseStanding,
  mediaWindow,
  openMedia,
  openPart,
  openStep,
  openTab,
  saveEditor,
  segment,
  SET_PICTURE,
  setView,
  slide,
  storedLayout,
  STORAGE_KEY,
  type StoredLayouts,
  tabOf,
  url,
  watchErrors,
} from "./checkoutEditor";

const PICTURE = {
  name: "plus.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    "base64"
  ),
};

async function copyOf(page: Page, key: string): Promise<Locator> {
  await page
    .locator(`[data-layout-key="${key}"]`)
    .getByRole("button", { name: /^Ещё действия/ })
    .click();
  await page.getByRole("button", { name: /^Сделать копию «/ }).click();
  const editor = page.locator(".cb-editor-dialog");
  await expect(editor.locator(".cb-editor")).toBeVisible();
  return editor;
}
const strip = (editor: Locator) => editor.locator("[data-tariff-strip]");
// The tiles of the part «Choice of tariff»; on a screen without it, the strip of the background.
const tile = (editor: Locator, key: string) => editor.locator(`[data-tariff-look="${key}"]`).last();
const look = (editor: Locator, key: string) => editor.locator(`.cb-look[data-tariff="${key}"]`);
const preview = (editor: Locator) => editor.locator(".cb-preview .checkout");

test("the library is its name, its buttons and the templates", async ({ page }) => {
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(url);
    const library = page.locator("[data-checkout-layouts]");
    await expect(library.locator(".cb-card")).toHaveCount(7);
    await expect(library).not.toContainText(
      /Новое|Бот не меняется|Начните с копии|нельзя изменить/
    );
    // Nothing above the buttons but the name, nothing below the cards.
    const gaps = await library.evaluate((node) => {
      const box = (selector: string) => node.querySelector(selector)!.getBoundingClientRect();
      return [
        box(".admin-list-toolbar").top - box(".cb-library-title").bottom,
        node.getBoundingClientRect().bottom - box(".cb-library-grid").bottom,
      ];
    });
    expect(gaps[0]).toBeLessThanOrEqual(16);
    expect(gaps[1]).toBeLessThanOrEqual(2);
  }
});

test("every screen with tariffs leads to their pictures and back", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await copyOf(page, "poster");
  for (const screen of ["first_purchase", "renewal", "tariff_change", "gift"]) {
    await openStep(editor, screen);
    await openPart(editor, "tariffs");
    await expect(tile(editor, "plus"), screen).toContainText("Авто");
    await expect(tile(editor, "plus").locator("img").last()).toHaveAttribute("src", SET_PICTURE);
    await tile(editor, "plus").click();

    // The very tariff is open there, in sight, and the preview shows it.
    await expect(look(editor, "plus").locator(".cb-look-head")).toBeFocused();
    await expect(look(editor, "plus").locator(".cb-look-body")).toBeInViewport();
    await expect(editor.locator(".cb-look-body")).toHaveCount(1);
    await expect(preview(editor)).toContainText("Plus");

    const back = editor.locator("[data-return]");
    await expect(back).toBeInViewport();
    await back.click();
    await expect(editor.locator(`.cb-rail-item[data-step="${screen}"]`)).toHaveAttribute(
      "aria-current",
      "page"
    );
    await expect(tabOf(editor, "Фон и постановка")).toHaveAttribute("data-state", "active");
    await expect(tile(editor, "plus")).toBeFocused();
    await expect(tile(editor, "plus")).toBeInViewport();
  }
  // A screen without a choice of tariffs, whose picture is the tariff's.
  await openStep(editor, "addon");
  await openTab(editor, "Фон и постановка");
  await expect(strip(editor)).toHaveCount(0);
  await openMedia(editor.locator('[data-section="staging"]'));
  await chooseStanding(page, "tariff");
  await tile(editor, "standard").click();
  await editor.locator("[data-return]").click();
  await expect(tabOf(editor, "Фон и постановка")).toHaveAttribute("data-state", "active");
  // A step picked from the list has nothing to go back to.
  await openStep(editor, "template");
  await expect(editor.locator("[data-return]")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a first picture is seen at once, also where cards had none", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  // "Step by step" lists its tariffs without pictures.
  const editor = await copyOf(page, "steps");
  const row = preview(editor).locator(".co-tariff-row").filter({ hasText: "Plus" });
  await openStep(editor, "first_purchase");
  await openPart(editor, "tariffs");
  await expect(tile(editor, "plus")).toContainText("Без картинки");
  await expect(row.locator(".co-tariff-thumb")).toHaveCount(0);

  await tile(editor, "plus").click();
  const plus = look(editor, "plus");
  await plus.locator('input[type="file"]').setInputFiles(PICTURE);
  await expect(plus.locator(".cb-tariff-thumb img")).toHaveCount(1);
  await expect(row.locator(".co-tariff-thumb img")).toHaveCount(1);
  await editor.locator("[data-return]").click();
  await expect(tile(editor, "plus")).toContainText("Свой рисунок");
  // Another view and another screen have it too.
  await setView(editor, "tariffs", "grid");
  const cardOf = preview(editor).locator(".co-tariff-grid-item").filter({ hasText: "Plus" });
  await expect(cardOf.locator("img")).toBeVisible();
  await openStep(editor, "tariff_change");
  await expect(cardOf.locator("img")).toBeVisible();

  // One of the set, then none again.
  await openPart(editor, "tariffs");
  await tile(editor, "plus").click();
  await openMedia(plus);
  await chooseMedia(page, "builtin:eclipse", "pictures");
  await expect(plus.locator(".cb-row").first()).toContainText("Затмение");
  await openMedia(plus);
  await chooseStanding(page, "");
  await expect(plus.locator(".cb-row").first()).toContainText("Без картинки");
  await expect(plus.locator(".cb-look-head img")).toHaveCount(0);
  await expect(plus.getByRole("button", { name: /^Убрать картинку/ })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("the choice of a picture is kept when the view or the template's window changes", async ({
  page,
}) => {
  await page.goto(url);
  const editor = await copyOf(page, "prism");
  await expect(look(editor, "plus").locator(".cb-tariff-thumb img")).toHaveAttribute(
    "src",
    SET_PICTURE
  );
  await look(editor, "plus").locator(".cb-look-head").click();
  await openMedia(look(editor, "plus"));
  await chooseMedia(page, "builtin:rocket", "figures");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Фон и постановка");
  await segment(editor, "Фон окна", "Нет").click();
  for (const view of ["list", "carousel", "tabs", "poster"]) await setView(editor, "tariffs", view);
  await expect(tile(editor, "plus")).toContainText("Ракета");
  await saveEditor(editor);
  const state = (await page.evaluate(
    (key) => JSON.parse(localStorage.getItem(key) || "{}"),
    STORAGE_KEY
  )) as StoredLayouts;
  const mine = state.items.find((item) => item.key !== "my-showcase")!.key;
  const saved = await storedLayout(page, mine);
  expect(saved?.tariffs.plus).toEqual({ image: "builtin:rocket" });
  const tariffs = saved?.blocks?.find((block) => block.type === "tariffs");
  // What other views do not draw is there for the one that does.
  expect(tariffs).toMatchObject({
    view: "poster",
    figures: true,
    switcher: "neighbours",
    scale: true,
  });
});

test("settings that would change nothing are not offered", async ({ page }) => {
  await page.goto(url);
  const editor = await copyOf(page, "compact");
  await openStep(editor, "first_purchase");
  // Payment methods are a strip only beside the choices, in a column of their own.
  const methods = await openPart(editor, "methods");
  await expect(card(methods, "row")).toBeVisible();
  await expect(card(methods, "strip")).toHaveCount(0);
  await openTab(editor, "Окно");
  await card(editor.locator('[data-section="desktop"]'), "split").click();
  await openPart(editor, "methods");
  await expect(card(methods, "strip")).toBeVisible();

  // A caption and a mark are offered once some tariff has them.
  await setView(editor, "tariffs", "list");
  const fact = (name: string) => editor.locator(`.cb-part-body [data-fact="${name}"]`);
  await expect(fact("traffic")).toHaveCount(1);
  await expect(fact("label")).toHaveCount(0);
  await tile(editor, "plus").click();
  await look(editor, "plus")
    .getByRole("textbox", { name: "Подпись тарифа «Plus» (RU)" })
    .fill("Хит");
  await editor.locator("[data-return]").click();
  await expect(fact("label")).toHaveAttribute("aria-pressed", "true");
  await expect(fact("corner")).toHaveCount(0);

  // The renewed tariff says its limits itself: they have no look of their own.
  await openStep(editor, "renewal");
  await openTab(editor, "Порядок");
  await editor.locator('[data-row][data-block="limits"] [data-open-look]').click();
  await expect(editor.locator('.cb-part[data-block="limits"]')).toHaveCount(0);
  await expect(editor.locator('.cb-part[data-block="tariffs"] .cb-part-body')).toBeVisible();
});

test("in a light admin the preview is light on paper and in the studio", async ({ page }) => {
  await page.goto(`${url}&theme_preview=light`);
  for (const key of ["poster", "prism"]) {
    const editor = await copyOf(page, key);
    const ink = () =>
      preview(editor).evaluate((node) => {
        // A newly loaded template can replace the preview between lookup and evaluation.
        const color = getComputedStyle(node).color;
        if (!node.isConnected || !color) return Number.POSITIVE_INFINITY;
        const context = document.createElement("canvas").getContext("2d")!;
        context.fillStyle = color;
        context.fillRect(0, 0, 1, 1);
        const [red, green, blue] = context.getImageData(0, 0, 1, 1).data;
        return Math.max(red, green, blue);
      });
    await expect.poll(ink, key).toBeLessThan(90);
    await editor.locator("[data-editor-back]").click();
    await expect(editor).toHaveCount(0);
  }
});

test("by steps the size of prices turns the preview to them", async ({ page }) => {
  await page.goto(url);
  const editor = await copyOf(page, "steps");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Окно");
  await expect(preview(editor).locator('[data-block="periods"]')).toHaveCount(0);
  await slide(editor, "Размер цен", "Огромный");
  await expect(preview(editor).locator('[data-block="periods"]')).toBeVisible();
});

test("the outline of a block is as square as the window", async ({ page }) => {
  await page.goto(url);
  for (const [key, radius] of [
    ["poster", "0px"],
    ["showcase", "12px"],
  ]) {
    const editor = await copyOf(page, key);
    await openStep(editor, "tariff_change");
    await openPart(editor, "strategy");
    const outlined = () =>
      page.evaluate(() =>
        document
          .getAnimations()
          .map((item) => item.effect)
          .filter((effect) => effect instanceof KeyframeEffect)
          .filter((effect) => effect.getKeyframes().some((frame) => "outlineOffset" in frame))
          .map((effect) => getComputedStyle(effect.target!).borderRadius)
      );
    await expect.poll(outlined, key).toEqual([radius]);
    await editor.locator("[data-editor-back]").click();
    await expect(editor).toHaveCount(0);
  }
});

test("names in the editor are whole and a long row of screens shows it goes on", async ({
  page,
}) => {
  /** Words cut by their box or broken in the middle. */
  const broken = (scope: Locator) =>
    scope.evaluateAll((nodes) =>
      nodes
        .filter((node) => {
          const range = document.createRange();
          return [...node.childNodes].some((text) => {
            if (text.nodeType !== Node.TEXT_NODE) return false;
            return [...text.textContent!.matchAll(/\S+/g)].some(({ index, 0: word }) => {
              range.setStart(text, index);
              range.setEnd(text, index + word.length);
              const box = node.parentElement!.parentElement!.getBoundingClientRect();
              const rects = [...range.getClientRects()];
              return rects.length > 1 || rects.some(({ right }) => right > box.right + 1);
            });
          });
        })
        .map((node) => node.textContent)
    );
  for (const width of [1500, 1280, 390, 320]) {
    await page.setViewportSize({ width, height: 860 });
    await page.goto(url);
    const editor = await copyOf(page, "prism");
    await openMedia(editor.locator(".cb-look").first(), "figures");
    expect(await broken(mediaWindow(page).locator(".media-name")), `${width}`).toEqual([]);
    await page.keyboard.press("Escape");
    const rail = editor.locator(".cb-rail");
    if (width < 1180) await expect(rail).toHaveClass(/has-after/);
    // The last of the list: the window's special style.
    await openStep(editor, "style");
    await expect(rail).not.toHaveClass(/has-after/);
    await openStep(editor, "gift");
    const periods = await openPart(editor, "periods");
    expect(await broken(periods.locator(".cb-option strong")), `${width}`).toEqual([]);
    await openTab(editor, "Порядок");
    expect(await broken(editor.locator(".cb-order-name small")), `${width}`).toEqual([]);
    const overlap = await editor
      .locator(".cb-order-item:has(.ui-sortable-handle)")
      .first()
      .evaluate((row) => {
        const handle = row.querySelector(".ui-sortable-handle")!.getBoundingClientRect();
        return handle.right - row.querySelector(".cb-order-name")!.getBoundingClientRect().left;
      });
    expect(overlap, `${width}`).toBeLessThanOrEqual(0);
  }
});

test("two columns over a picture are one choice with the picture and the order", async ({
  page,
}) => {
  await page.goto(url);
  const editor = await copyOf(page, "showcase");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Окно");
  const desktop = editor.locator('[data-section="desktop"]');
  await expect(card(desktop, "wide")).toHaveAttribute("aria-pressed", "true");
  await openTab(editor, "Фон и постановка");
  await segment(editor, "Фон окна", "Рисунок").click();
  await openTab(editor, "Окно");
  await expect(card(desktop, "wide")).toHaveCount(0);
  await expect(card(desktop, "split")).toHaveAttribute("aria-pressed", "true");
  // Nothing was chosen instead: without the picture two columns are back.
  await openTab(editor, "Фон и постановка");
  await segment(editor, "Фон окна", "Свет").click();
  await openTab(editor, "Окно");
  await expect(card(desktop, "wide")).toHaveAttribute("aria-pressed", "true");
});
