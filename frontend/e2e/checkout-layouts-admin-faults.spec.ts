/** The checkout template editor when a request is slow or fails, and when things are put back. */
import { test, expect, type Locator, type Page } from "@playwright/test";
import { writeFileSync } from "node:fs";

import {
  answer,
  answerApi,
  BACK,
  card,
  changeStored,
  editTemplate,
  openPart,
  SET_PICTURE,
  openStep,
  openTab,
  order,
  saveButton,
  saveEditor,
  setView,
  slide,
  state,
  stepState,
  STORAGE_KEY,
  storeDemo,
  storedLayout,
  url,
  watchErrors,
} from "./checkoutEditor";

const LAYOUTS = "/admin/checkout-layouts";
const PICTURE = {
  name: "tariff.svg",
  mimeType: "image/svg+xml",
  buffer: Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>'),
};
const MISSING = `/api/checkout-layouts/assets/${"a".repeat(64)}.png`;
const named = (editor: Locator) => editor.getByRole("textbox", { name: "Название (RU)" });
const libraryOf = (page: Page) => page.locator("[data-checkout-layouts]");

async function discard(page: Page, editor: Locator) {
  await editor.getByRole("button", { name: BACK }).click();
  await page.getByRole("button", { name: "Выйти без сохранения", exact: true }).click();
  await expect(editor).toHaveCount(0);
}

test("what is typed while a save runs stays and is not called saved", async ({ page }) => {
  const errors = watchErrors(page);
  await answerApi(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const text = editor.getByRole("textbox", { name: "Описание подписки (RU)" });
  await answer(page, `PUT ${LAYOUTS}`, { wait: 900 });
  await named(editor).fill("Первое имя");
  await saveButton(editor).click();
  await named(editor).fill("Второе имя");
  await openStep(editor, "gift");
  await card(editor.locator('[data-section="phone"]'), "page").click();
  // The button has its name again once the answer is there.
  await expect(saveButton(editor)).toBeEnabled();
  await expect(state(editor)).toHaveText("Есть несохранённые изменения");
  let saved = await storedLayout(page, "my-showcase");
  expect(JSON.stringify(saved)).toContain("Первое имя");
  expect(saved?.scenarios.gift?.window).toBeUndefined();
  await openStep(editor, "template");
  await expect(named(editor)).toHaveValue("Второе имя");
  await saveEditor(editor);
  saved = await storedLayout(page, "my-showcase");
  expect(JSON.stringify(saved)).toContain("Второе имя");
  expect(saved?.scenarios.gift?.window?.phone).toBe("page");

  // The same with the store's text, and the field keeps the keyboard.
  await answer(page, "PATCH /admin/settings", { wait: 900 });
  await text.fill("Первый текст");
  await saveButton(editor).click();
  await text.fill("Второй текст");
  await expect(saveButton(editor)).toBeEnabled();
  await expect(text).toHaveValue("Второй текст");
  await expect(text).toBeFocused();
  await expect(state(editor)).toHaveText("Есть несохранённые изменения");
  expect(errors).toEqual([]);
});

test("a late picture goes to its own template, tariff and screen", async ({ page }) => {
  const errors = watchErrors(page);
  await answerApi(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await answer(page, `POST ${LAYOUTS}/assets`, { wait: 900 });
  const upload = editor.locator('[data-tariff="standard"] input[type="file"]');
  await upload.setInputFiles(PICTURE);
  // Another screen of the same template: the tariff still gets its picture.
  await openStep(editor, "gift");
  await expect(state(editor)).toHaveText("Есть несохранённые изменения");
  await openStep(editor, "template");
  await expect(editor.locator('[data-tariff="standard"] img')).not.toHaveCount(0);
  await discard(page, editor);

  // Another template: nothing of it changes.
  await editTemplate(page, "Моя витрина");
  await upload.setInputFiles(PICTURE);
  await editor.getByRole("button", { name: BACK }).click();
  await expect(editor).toHaveCount(0);
  await libraryOf(page).getByRole("button", { name: "Копировать и изменить «Компактный»" }).click();
  await expect(editor.getByRole("heading", { name: "Компактный — копия" })).toBeVisible();
  await page.waitForTimeout(1200);
  await expect(state(editor)).toHaveText("");
  await expect(editor.locator('[data-tariff="standard"] .cb-tariff-thumb img')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("the keyboard goes through the preview and on", async ({ page }) => {
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  const inside = () =>
    page.evaluate(() => Boolean(document.activeElement?.closest(".checkout-layout-preview")));
  await editor.getByRole("button", { name: "Развернуть на весь экран" }).focus();
  await page.keyboard.press("Tab");
  expect(await inside()).toBe(true);
  for (let count = 0; count < 60 && (await inside()); count += 1) await page.keyboard.press("Tab");
  // After the last control of the preview the editor starts again from its first one.
  expect(await inside()).toBe(false);
  await expect(editor.getByRole("button", { name: BACK })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  expect(await inside()).toBe(true);
  for (let count = 0; count < 60 && (await inside()); count += 1) {
    await page.keyboard.press("Shift+Tab");
  }
  await expect(editor.getByRole("button", { name: "Развернуть на весь экран" })).toBeFocused();
  // Escape belongs to the editor, not to the window drawn in it.
  await page.keyboard.press("Tab");
  await page.keyboard.press("Escape");
  await expect(editor).toHaveCount(0);
});

test("the open part stays open when its place in the list changes", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  // Purchase's view drops the screen's own list: the part is another one by number.
  for (const [step, block, view] of [
    ["addon", "addons", "stepper"],
    ["balance_topup", "amount", "field"],
  ]) {
    await openStep(editor, step);
    const part = await setView(editor, block, view);
    await expect(part.locator(".cb-part-body")).toBeVisible();
    await expect(card(part, view)).toBeFocused();
  }
  await openStep(editor, "gift");
  const promo = await setView(editor, "promo", "field");
  await saveEditor(editor);
  await expect(promo.locator(".cb-part-body")).toBeVisible();
  await expect(editor.locator(".cb-part-body")).toHaveCount(1);
  expect(errors).toEqual([]);
});

test("a look of purchase put back leaves the other screens as they were", async ({ page }) => {
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await setView(editor, "methods", "select");
  await setView(editor, "methods", "tiles");
  await expect(state(editor)).toHaveText("");
  for (const step of ["tariff_change", "addon", "balance_topup", "gift"]) {
    await openStep(editor, step);
    await expect(editor.locator('.cb-preview [data-block="methods"]')).toHaveAttribute(
      "data-view",
      "tiles"
    );
  }
  // Without add-ons on purchase their own screen still has them, in the list too.
  await openStep(editor, "first_purchase");
  await openTab(editor, "Порядок");
  await editor.getByRole("button", { name: "Скрыть «Докупки»" }).click();
  await openStep(editor, "addon");
  expect(await order(editor)).toContain("addons");
  await editor.getByRole("button", { name: "Поднять «Способ оплаты»" }).click();
  await saveEditor(editor);
});

test("a block comes back to its place, own words come back with undo", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await setView(editor, "promo", "field");
  await editor.getByRole("textbox", { name: "Подпись над блоком (RU)" }).fill("Есть код?");
  await openTab(editor, "Порядок");
  await editor.getByRole("button", { name: "Поднять «Промокод»" }).click();
  const before = await order(editor);
  await editor.getByRole("button", { name: "Скрыть «Промокод»" }).click();
  // Another tab and another screen in between.
  await openTab(editor, "Поведение");
  await openStep(editor, "gift");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Порядок");
  await editor.locator('[data-add="promo"]').click();
  expect(await order(editor)).toEqual(before);
  await expect(editor.locator('.cb-preview [data-block="promo"]')).toContainText("Есть код?");
  await expect(editor.locator('.cb-preview [data-block="promo"]')).toHaveAttribute(
    "data-view",
    "field"
  );

  // Two texts are told apart by their words.
  for (const words of ["Поддержка отвечает за 5 минут", "Возврат в течение недели"]) {
    await openTab(editor, "Порядок");
    await editor.locator('[data-add="text"]').click();
    await editor.getByRole("textbox", { name: "Текст, до 500 знаков (RU)" }).fill(words);
  }
  await openTab(editor, "Порядок");
  const texts = editor.locator('[data-row][data-block="text"]');
  await expect(texts).toContainText(["«Поддержка отвечает за 5 минут»", "«Возврат в течение"]);
  await texts.first().hover();
  await texts.first().getByRole("button", { name: "Удалить «Свой текст»" }).click();
  await expect(texts).toHaveCount(1);
  await expect(editor.locator("[data-replaced]")).toContainText("Свой текст: блок удалён");
  await expect(editor.getByRole("button", { name: "Отменить" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(texts).toHaveCount(2);

  // A handle says what it moves.
  await expect(
    editor.getByRole("button", { name: "Переместить «Промокод»: перетащите" })
  ).toHaveCount(1);
  expect(errors).toEqual([]);
});

test("the note of two columns says where the text goes and that there are no steps", async ({
  page,
}) => {
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const note = editor.locator("[data-columns-note]");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Порядок");
  await expect(note).toHaveCount(0);
  await openTab(editor, "Окно");
  await card(editor.locator('[data-section="desktop"]'), "wide").click();
  await openTab(editor, "Порядок");
  await expect(note).toContainText("Текст прямо перед кнопкой оплаты окажется там под ней.");
  await openTab(editor, "Окно");
  await editor.getByRole("button", { name: "По шагам", exact: true }).click();
  await openTab(editor, "Порядок");
  await expect(note).toContainText("Шаги — только на телефоне");
  await expect(editor.locator("[data-step-heading]")).toHaveCount(3);
});

test("a caption over the cards of add-ons is seen in the window", async ({ page }) => {
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "addon");
  const part = await openPart(editor, "addons");
  const drawn = editor.locator('.cb-preview [data-block="addons"]');
  for (const view of ["cards", "strip", "sliders", "stepper"]) {
    await card(part, view).click();
    await part.getByRole("textbox", { name: "Подпись над блоком (RU)" }).fill("Чего не хватает?");
    await expect(drawn.getByText("Чего не хватает?", { exact: true }), view).toBeVisible();
  }
});

test("failures name what failed and where", async ({ page }) => {
  await answerApi(page);
  await page.goto(url);
  const library = libraryOf(page);
  const editor = await editTemplate(page, "Моя витрина");
  const look = editor.locator('[data-tariff="standard"]');
  await answer(page, `POST ${LAYOUTS}/assets`, { fail: true });
  await look.locator('input[type="file"]').setInputFiles(PICTURE);
  await expect(look.getByRole("alert")).toHaveText(
    "Картинка не загрузилась: нет связи. Попробуйте ещё раз."
  );
  // The template is saved, the store's text is not.
  await answer(page, "PATCH /admin/settings", { fail: true });
  await named(editor).fill("Новое имя");
  await editor.getByRole("textbox", { name: "Описание подписки (RU)" }).fill("Новый текст");
  await saveButton(editor).click();
  await expect(editor.locator(".cb-editor-alert")).toHaveText(
    "Шаблон сохранён, а описание подписки — нет: нет связи. Попробуйте ещё раз."
  );
  expect(JSON.stringify(await storedLayout(page, "my-showcase"))).toContain("Новое имя");
  await expect(saveButton(editor)).toBeEnabled();

  // Leaving puts the keyboard back on the card, also when it was opened from its menu.
  await discard(page, editor);
  const focused = page.locator('[data-layout-key="my-showcase"] .cb-card-tools button').first();
  await expect(focused).toBeFocused();

  await answer(page, `DELETE ${LAYOUTS}`, { fail: true });
  const remove = async () => {
    await library.getByRole("button", { name: "Ещё действия с «Новое имя»" }).click();
    await page.getByRole("button", { name: "Удалить «Новое имя»" }).click();
  };
  await remove();
  const confirm = page.getByRole("dialog", { name: "Удалить шаблон" });
  await confirm.getByRole("button", { name: "Удалить шаблон" }).click();
  await expect(confirm.getByRole("alert")).toHaveText(
    "Не удалось удалить шаблон. Попробуйте ещё раз."
  );
  await answer(page, "NONE", {});
  await confirm.getByRole("button", { name: "Удалить шаблон" }).click();
  await expect(confirm).toHaveCount(0);
  await expect(library.getByRole("button", { name: "Создать шаблон", exact: true })).toBeFocused();
});

test("tariffs that did not come can be asked for again", async ({ page }) => {
  await answerApi(page);
  await page.addInitScript(() => {
    const broken = { fail: true };
    Object.assign(window, {
      __answerApi: (made: { path: string }) =>
        made.path.endsWith("/admin/tariffs") && !("tariffsBack" in window) ? broken : undefined,
    });
  });
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const looks = editor.locator('[data-section="looks"]');
  await expect(looks.getByRole("alert")).toContainText("Не удалось загрузить тарифы");
  await page.evaluate(() => Object.assign(window, { tariffsBack: true }));
  await looks.getByRole("button", { name: "Загрузить ещё раз" }).click();
  await expect(looks.locator('[data-tariff="plus"]')).toBeVisible();
  await expect(looks.getByRole("alert")).toHaveCount(0);
});

test("a long name leaves room for the word that says it is a copy", async ({ page }) => {
  await page.goto(url);
  await storeDemo(page);
  const long = "Очень длинное название шаблона оформления покупки клиента №1";
  expect(long).toHaveLength(60);
  await changeStored(page, (layout: { name: object }) => {
    layout.name = { ru: "", en: "" };
  });
  await page.evaluate(
    ([key, name]) => {
      const stored = JSON.parse(localStorage.getItem(key) || "{}");
      stored.items[0].name = { ru: name, en: name };
      stored.items[0].layout.name = { ru: name, en: name };
      localStorage.setItem(key, JSON.stringify(stored));
    },
    [STORAGE_KEY, long]
  );
  await page.reload();
  await libraryOf(page)
    .getByRole("button", { name: `Ещё действия с «${long}»` })
    .click();
  await page.getByRole("button", { name: "Копировать", exact: true }).click();
  const editor = page.locator(".cb-editor-dialog");
  await expect(named(editor)).toHaveValue(/^Очень длинное название .+… — копия$/);
  expect((await named(editor).inputValue()).length).toBeLessThanOrEqual(60);
  await openStep(editor, "first_purchase");
  await slide(editor, "Плотность", "Плотно");
  await saveEditor(editor);
});

test("a template of a newer version asks before a save, a broken one is only deleted", async ({
  page,
}, testInfo) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  await page.evaluate((key) => {
    const stored = JSON.parse(localStorage.getItem(key) || "{}");
    const [item] = stored.items;
    item.state = "partial";
    stored.items.push({ ...item, key: "broken", state: "broken", name: { ru: "Сломанный" } });
    localStorage.setItem(key, JSON.stringify(stored));
  }, STORAGE_KEY);
  await page.reload();
  const library = libraryOf(page);
  const broken = library.locator('[data-layout-key="broken"]');
  await expect(broken).toContainText("Не читается. Его можно только удалить.");
  await expect(broken.getByRole("button")).toHaveText(["Удалить шаблон"]);
  await expect(library.locator('[data-layout-key="my-showcase"]')).toContainText(
    "Прочитан не полностью"
  );

  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "gift");
  await editor.getByRole("button", { name: "Взять из шаблона" }).click();
  await expect(page.locator('.cb-take-dialog [data-value="broken"]')).toHaveCount(0);
  await page.keyboard.press("Escape");
  await slide(editor, "Плотность", "Плотно");
  await saveButton(editor).click();
  const ask = page.getByRole("dialog", { name: "Сохранить поверх новой версии?" });
  await ask.getByRole("button", { name: "Отмена" }).click();
  await expect(state(editor)).toHaveText("Есть несохранённые изменения");
  await saveButton(editor).click();
  await ask.getByRole("button", { name: "Сохранить" }).click();
  await expect(state(editor)).toHaveText("Сохранено");
  // Once: the saved template is whole for this version.
  await slide(editor, "Плотность", "Обычно");
  await saveEditor(editor);
  await expect(stepState(editor, "gift")).toHaveText("Есть отличия");
  await editor.getByRole("button", { name: BACK }).click();

  // Pictures stay in the shop the file came from.
  const saved = (await storedLayout(page, "my-showcase")) as object;
  const file = testInfo.outputPath("with-pictures.json");
  const tariffs = { plus: { image: MISSING }, premium: { image: MISSING } };
  writeFileSync(file, JSON.stringify({ ...saved, name: { ru: "С картинками" }, tariffs }));
  await library.locator('input[type="file"]').setInputFiles(file);
  await expect(library.getByRole("status")).toHaveText(
    "Шаблон «С картинками» загружен. Картинок из файла нет в этом магазине: 1. Загрузите их в редакторе шаблона."
  );
  expect(errors.filter((error) => !error.includes("404"))).toEqual([]);
});

test("pictures of the set are light in a light admin, in the preview and in the set", async ({
  page,
}) => {
  await page.goto(`${url}&theme_preview=light`);
  await libraryOf(page).getByRole("button", { name: "Копировать и изменить «Афиша»" }).click();
  const editor = page.locator(".cb-editor-dialog");
  /** The files of the set in a part of the editor: `<name>-light.webp` or `-dark`. */
  const files = (part: string) =>
    editor
      .locator(part)
      .evaluate((root) =>
        [root, ...root.querySelectorAll("*")]
          .map((node) => `${getComputedStyle(node).backgroundImage} ${node.getAttribute("src")}`)
          .flatMap((value) => value.match(/checkout-art\/[a-z]+-(light|dark)/g) || [])
      );
  await expect.poll(() => files(".cb-preview").then((names) => names.length)).toBeGreaterThan(0);
  await editor
    .locator('[data-tariff="standard"]')
    .getByRole("button", { name: /Выбрать из набора/ })
    .click();
  for (const part of [".cb-preview", ".cb-picture-groups"]) {
    const names = await files(part);
    expect(names.length, part).toBeGreaterThan(0);
    expect(
      names.filter((name) => name.endsWith("-dark")),
      part
    ).toEqual([]);
  }
});

test("a picture this shop does not have is named at its tariff and screen", async ({ page }) => {
  await page.goto(url);
  await storeDemo(page);
  await changeStored(
    page,
    (layout: { backdrop: string; picture: string; tariffs: Record<string, { image: string }> }) => {
      const missing = `/api/checkout-layouts/assets/${"b".repeat(64)}.png`;
      layout.backdrop = "picture";
      layout.picture = missing;
      layout.tariffs.plus.image = missing;
    }
  );
  const editor = await editTemplate(page, "Моя витрина");
  const plus = editor.locator('[data-tariff="plus"]');
  await expect(plus).toContainText("Картинки нет в этом магазине");
  // The customer sees the automatic one there, and so does the owner.
  await expect(plus.locator(".cb-tariff-thumb img").last()).toHaveAttribute("src", SET_PICTURE);
  await expect(editor.locator('[data-tariff="premium"]')).not.toContainText("Картинки нет");
  await plus.locator(".cb-look-head").click();
  await expect(plus).toContainText("Загрузите свою или выберите из набора");
  await plus.locator('input[type="file"]').setInputFiles(PICTURE);
  await expect(plus).not.toContainText("Картинки нет");

  await openStep(editor, "first_purchase");
  const note = editor.locator('[data-section="window"] [data-picture-missing]');
  await expect(note).toContainText("Картинки нет в этом магазине");
  await editor.locator('.cb-pictures [data-picture^="builtin:"]').first().click();
  await expect(note).toHaveCount(0);
});

test("the mark that came with a view goes away with it", async ({ page }) => {
  await page.goto(url);
  await libraryOf(page)
    .getByRole("button", { name: "Копировать и изменить «Классический»" })
    .or(page.locator('[data-layout-key="classic"]').getByRole("button", { name: /^Ещё/ }))
    .first()
    .click();
  await page.getByRole("button", { name: "Копировать", exact: true }).click();
  const editor = page.locator(".cb-editor-dialog");
  await openStep(editor, "first_purchase");
  await setView(editor, "periods", "featured");
  const badge = editor.getByRole("combobox", { name: "Выгодный срок" });
  await expect(badge).toContainText("Самый дешёвый за месяц");
  // Also after a look at another tab.
  await openTab(editor, "Поведение");
  await setView(editor, "periods", "tiles");
  await expect(badge).toContainText("Не выделять");
  await expect(state(editor)).toHaveText("");
});
