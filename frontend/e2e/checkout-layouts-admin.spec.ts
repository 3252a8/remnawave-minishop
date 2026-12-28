import { test, expect, type Page } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";

import {
  BACK,
  card,
  closeMedia,
  mediaWindow,
  openMedia,
  changeSettings,
  changeStored,
  drawn,
  copyTemplate,
  editTemplate,
  offeredViews,
  openPart,
  openStep,
  openTab,
  order,
  saveButton,
  saveEditor,
  segment,
  setView,
  slide,
  slider,
  state,
  stepState,
  STORAGE_KEY,
  storeDemo,
  type StoredLayout,
  storedLayout,
  type StoredLayouts,
  tabOf,
  url,
  watchErrors,
} from "./checkoutEditor";

test("a copied built-in template is edited, previewed, saved and activated", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const library = page.locator("[data-checkout-layouts]");
  await expect(library.locator(".cb-card")).toHaveCount(7);
  await expect(library.locator('[data-layout-key="classic"]')).toContainText("Активен");

  const editor = await copyTemplate(page, "Компактный");
  await expect(editor.getByRole("heading", { name: "Компактный — копия" })).toBeVisible();
  const preview = editor.locator(".cb-preview");
  await expect(preview).toHaveAttribute("data-window", "sheet");
  await expect(preview).toHaveAttribute("data-tariffs", "tabs");
  // The editor opens on what every screen shares; its preview shows purchase.
  await expect(editor.locator('.cb-rail-item[data-step="template"]')).toHaveAttribute(
    "aria-current",
    "page"
  );
  await expect(preview).toHaveAttribute("data-scenario", "first_purchase");

  await openStep(editor, "first_purchase");
  await card(editor.locator('[data-section="phone"]'), "page").click();
  await setView(editor, "tariffs", "carousel");
  await expect(preview).toHaveAttribute("data-window", "page");
  await expect(preview).toHaveAttribute("data-tariffs", "carousel");
  await expect(preview.locator(".checkout-layout-preview")).toHaveAttribute(
    "data-scenario",
    "first_purchase"
  );
  // The list of screens picks the screen the preview shows; the tab stays.
  await openStep(editor, "tariff_change");
  await expect(tabOf(editor, "Фон и постановка")).toHaveAttribute("data-state", "active");
  await expect(preview.locator(".checkout-layout-preview")).toHaveAttribute(
    "data-scenario",
    "tariff_change"
  );
  await expect(state(editor)).toHaveText("Есть несохранённые изменения");

  await saveEditor(editor);
  await expect(saveButton(editor)).toBeDisabled();
  await editor.getByRole("button", { name: BACK }).click();
  await expect(editor).toHaveCount(0);

  const copy = library.locator(".cb-card").filter({ hasText: "Компактный — копия" });
  await copy.getByRole("button", { name: "Активировать «Компактный — копия»" }).click();
  await expect(copy).toContainText("Активен");
  await expect(library.locator('[data-layout-key="classic"]')).not.toContainText("Активен");

  await page.reload();
  const saved = page.locator("[data-checkout-layouts] .cb-card").filter({
    hasText: "Компактный — копия",
  });
  await expect(saved).toContainText("Активен");
  await expect(saved).toContainText("Отдельный экран · Карусель карточек");
  expect(errors).toEqual([]);
});

test("unsaved changes ask before leaving and built-ins open read-only", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const library = page.locator("[data-checkout-layouts]");
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await slide(editor, "Размер заголовка", "Огромный");
  await editor.getByRole("button", { name: BACK }).click();
  const confirm = page.getByRole("dialog", { name: "Выйти без сохранения?" });
  await confirm.getByRole("button", { name: "Остаться" }).click();
  await expect(editor).toBeVisible();

  await openTab(editor, "Порядок");
  expect(await order(editor)).toEqual([
    "header",
    "tariffs",
    "periods",
    "addons",
    "methods",
    "promo",
    "balance",
    "description",
    "summary",
  ]);
  await editor.getByRole("button", { name: "Скрыть «Промокод»" }).click();
  await expect(editor.locator('[data-add="promo"]')).toBeVisible();
  expect(await order(editor)).not.toContain("promo");
  // What the window cannot do without has no such button.
  await expect(editor.getByRole("button", { name: "Скрыть «Выбор тарифа»" })).toHaveCount(0);
  await editor.getByRole("button", { name: "Поднять «Выбор срока»" }).click();
  expect((await order(editor)).slice(0, 3)).toEqual(["header", "periods", "tariffs"]);

  // Renewal repeats purchase until something is changed on it.
  await openStep(editor, "renewal");
  await expect(stepState(editor, "renewal")).toHaveText("Как в «Покупке»");
  expect((await order(editor)).slice(0, 3)).toEqual(["header", "periods", "tariffs"]);
  await editor.getByRole("button", { name: "Скрыть «Оплата с баланса»" }).click();
  expect(await order(editor)).not.toContain("balance");
  await expect(stepState(editor, "renewal")).toHaveText("Есть отличия");
  await expect(tabOf(editor, "Порядок").locator("[data-changed]")).toHaveCount(1);
  await expect(editor.locator(".cb-tabs-list [data-changed]")).toHaveCount(1);
  await openStep(editor, "first_purchase");
  expect(await order(editor)).toContain("balance");

  await saveEditor(editor);
  await editor.getByRole("button", { name: BACK }).click();
  await expect(editor).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a built-in template is changed and saved as the shop's own", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const library = page.locator("[data-checkout-layouts]");
  await expect(library.getByRole("button", { name: /^Настроить «/ })).toHaveCount(7);
  // Nothing of it is locked: what is saved makes a template of the shop's own.
  let editor = await editTemplate(page, "Призма");
  await expect(editor.getByRole("heading", { name: "Призма", exact: true })).toBeVisible();
  await expect(editor.locator("[data-own-note]")).toContainText(
    "При сохранении появится ваш шаблон «Призма — копия». Встроенный «Призма» останется как есть"
  );
  const save = editor.locator("[data-save]");
  await expect(save).toBeDisabled();
  await openStep(editor, "first_purchase");
  await expect(editor.locator("[data-own-note]")).toBeVisible();
  await card(editor.locator('[data-section="phone"]'), "center").click();
  await expect(save).toHaveText("Сохранить как мой шаблон");
  await save.click();

  // The shop shows classic: it still does, and the new template can be put there.
  const done = editor.locator("[data-own-saved] p");
  await expect(done).toHaveText(
    "Сохранено как «Призма — копия». В магазине по-прежнему «Классический»."
  );
  await expect(editor.getByRole("heading", { name: "Призма — копия" })).toBeVisible();
  await expect(save).toHaveText("Сохранить");
  await expect(save).toBeDisabled();
  expect((await storedLayout(page, "prism-copy"))?.window?.phone).toBe("center");
  await editor.locator("[data-own-activate]").click();
  await expect(done).toHaveText("Магазин теперь показывает «Призма — копия».");
  await expect(editor.locator("[data-own-activate], [data-own-restore]")).toHaveCount(0);
  // Later changes are saved into it, where it is.
  await card(editor.locator('[data-section="phone"]'), "sheet").click();
  await saveEditor(editor);
  expect((await storedLayout(page, "prism-copy"))?.window?.phone).toBe("sheet");
  await editor.getByRole("button", { name: BACK }).click();
  await expect(library.locator(".cb-card")).toHaveCount(8);
  await expect(library.locator('[data-layout-key="prism-copy"]')).toContainText("Активен");
  await expect(library.locator('[data-layout-key="prism"]')).toContainText("В комплекте");

  // The built-in has a version now: the owner says which one is meant.
  await library.getByRole("button", { name: "Настроить «Призма»", exact: true }).click();
  const ask = page.getByRole("dialog", { name: "Настроить «Призма»" });
  await expect(ask).toContainText("У вас уже есть свой шаблон на его основе — «Призма — копия»");
  await ask.getByRole("button", { name: "Открыть «Призма — копия»" }).click();
  editor = page.locator(".cb-editor-dialog");
  await expect(editor.getByRole("heading", { name: "Призма — копия" })).toBeVisible();
  await expect(editor.locator("[data-own-note], [data-own-saved]")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a template survives an export and import round trip", async ({ page }, testInfo) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const library = page.locator("[data-checkout-layouts]");
  const downloading = page.waitForEvent("download");
  await library.getByRole("button", { name: "Ещё действия с «Моя витрина»" }).click();
  await page.getByRole("button", { name: "Скачать «Моя витрина» в JSON" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("checkout-layout-my-showcase.json");
  const exported = JSON.parse(readFileSync(await download.path(), "utf-8"));
  expect(exported.window.phone).toBe("sheet");
  expect(exported.tariffs.standard.accent).toBe("#19e68c");

  const file = testInfo.outputPath("imported-layout.json");
  writeFileSync(file, JSON.stringify({ ...exported, name: { ru: "Из файла", en: "From file" } }));
  await library.locator('input[type="file"]').setInputFiles(file);
  await expect(library.getByRole("status")).toHaveText("Шаблон «Из файла» загружен");
  const imported = library.locator(".cb-card").filter({ hasText: "Из файла" });
  await expect(imported).toHaveCount(1);
  await imported.getByRole("button", { name: "Настроить «Из файла»" }).click();
  const editor = page.locator(".cb-editor-dialog");
  await expect(editor.locator('[data-tariff="standard"]')).toContainText("Стандарт");
  await openStep(editor, "first_purchase");
  await expect(card(editor.locator('[data-section="phone"]'), "sheet")).toHaveAttribute(
    "aria-pressed",
    "true"
  );
  await editor.getByRole("button", { name: BACK }).click();

  const broken = testInfo.outputPath("broken-layout.json");
  writeFileSync(broken, "{ not json");
  await library.locator('input[type="file"]').setInputFiles(broken);
  await expect(library.getByRole("alert")).toHaveText("Это не JSON-файл");

  await imported.getByRole("button", { name: "Ещё действия с «Из файла»" }).click();
  await page.getByRole("button", { name: "Удалить «Из файла»" }).click();
  await page.getByRole("button", { name: "Удалить шаблон" }).click();
  await expect(library.locator(".cb-card").filter({ hasText: "Из файла" })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("card actions fit every card width and keep the rest in a menu", async ({ page }) => {
  const errors = watchErrors(page);
  for (const width of [2560, 1920, 1440, 1280, 1024, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(url);
    const cards = page.locator("[data-checkout-layouts] .cb-card");
    await expect(cards).toHaveCount(7);
    const tune = cards.first().locator("[data-tune]");
    await expect(tune).toHaveText("Настроить");
    await expect(tune.locator("svg")).toBeVisible();
    const clipped = await cards.evaluateAll((items) =>
      items
        .filter((card) => {
          const row = card.querySelector<HTMLElement>(".cb-card-actions");
          if (!row) return true;
          const edge = card.getBoundingClientRect().right;
          const buttons = [...row.querySelectorAll("button")];
          return (
            row.scrollWidth > row.clientWidth + 1 ||
            buttons.some((button) => button.getBoundingClientRect().right > edge - 8)
          );
        })
        .map((card) => card.getAttribute("data-layout-key"))
    );
    expect(clipped, `clipped card actions at ${width}px`).toEqual([]);
    // One row of buttons on every card, with nothing pushed under it.
    const wrapped = await cards.evaluateAll((items) =>
      items
        .filter((card) => {
          const tops = [...card.querySelectorAll(".cb-card-actions button")].map((button) =>
            Math.round(button.getBoundingClientRect().top)
          );
          return new Set(tops).size > 1;
        })
        .map((card) => card.getAttribute("data-layout-key"))
    );
    expect(wrapped, `card actions in two rows at ${width}px`).toEqual([]);
    // Cards stay compact on a wide screen: more of them in a row, not wider ones.
    const widest = await cards.evaluateAll((items) =>
      Math.max(...items.map((card) => card.getBoundingClientRect().width))
    );
    expect(widest, `card width at ${width}px`).toBeLessThan(width > 1024 ? 380 : 460);
  }

  const library = page.locator("[data-checkout-layouts]");
  await library.getByRole("button", { name: "Ещё действия с «Витрина»" }).click();
  await expect(page.locator(".cb-card-menu").getByRole("button")).toHaveText([
    "Сделать копию",
    "Экспорт JSON",
  ]);
  await page.keyboard.press("Escape");
  await expect(library.getByRole("button", { name: "Ещё действия с «Витрина»" })).toBeFocused();
  await library.getByRole("button", { name: "Ещё действия с «Моя витрина»" }).click();
  await expect(page.locator(".cb-card-menu").getByRole("button")).toHaveText([
    "Сделать копию",
    "Экспорт JSON",
    "Удалить шаблон",
  ]);
  expect(errors).toEqual([]);
});

test("the editor keeps keyboard focus and its header in place", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  // The tabs go with the arrow keys.
  await tabOf(editor, "Окно").focus();
  await page.keyboard.press("ArrowRight");
  await expect(tabOf(editor, "Порядок")).toBeFocused();
  await expect(tabOf(editor, "Порядок")).toHaveAttribute("data-state", "active");

  const down = editor.getByRole("button", { name: "Опустить «Выбор тарифа»" });
  await down.focus();
  await page.keyboard.press("Enter");
  await expect(down).toBeFocused();
  await page.keyboard.press("Enter");
  expect((await order(editor)).slice(0, 4)).toEqual(["header", "periods", "addons", "tariffs"]);
  await expect(editor.locator(".cb-order [aria-live]")).toHaveText("Выбор тарифа: место 3 из 7");
  // At the end of the list the arrow that still works takes the focus.
  const last = editor.getByRole("button", { name: "Опустить «Оплата с баланса»" });
  await last.focus();
  await page.keyboard.press("Enter");
  await expect(last).toBeDisabled();
  await expect(editor.getByRole("button", { name: "Поднять «Оплата с баланса»" })).toBeFocused();

  await editor.getByRole("button", { name: "Скрыть «Промокод»" }).click();
  await expect(editor.locator('[data-add="promo"]')).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(editor.locator('[data-row][data-block="promo"] [data-open-look]')).toBeFocused();

  // An own text starts with its words and then takes its place.
  await editor.locator('[data-add="text"]').click();
  await expect(editor.locator('.cb-part[data-block="text"] .cb-part-head')).toBeFocused();
  await editor.getByRole("textbox", { name: "Текст, до 500 знаков (RU)" }).fill("Свои слова");
  await openTab(editor, "Порядок");
  expect((await order(editor)).slice(-2)).toEqual(["text", "summary"]);
  // The drag handle moves a row with the keyboard too.
  const handle = editor.locator('.ui-sortable-item:has([data-block="text"]) .ui-sortable-handle');
  await handle.focus();
  await page.keyboard.press("ArrowUp");
  await expect.poll(() => order(editor).then((rows) => rows.slice(-3)[0])).toBe("text");
  await expect(handle).toBeFocused();

  await openStep(editor, "template");
  // Hidden file inputs used to make the dialog itself scrollable.
  const picture = editor.locator('[data-tariff="standard"] input[type="file"]');
  await picture.setInputFiles({
    name: "tariff.svg",
    mimeType: "image/svg+xml",
    buffer: Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>'),
  });
  await expect(editor.locator('[data-tariff="standard"] .cb-look-head img')).toHaveCount(1);
  await expect(editor.locator('[data-tariff="standard"] [data-media-place] img')).toHaveCount(1);
  expect(await editor.evaluate((node) => node.scrollHeight - node.clientHeight)).toBeLessThan(2);
  await expect(editor.getByRole("button", { name: BACK })).toBeInViewport();

  await saveEditor(editor);
  await expect(editor.getByRole("button", { name: BACK })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(editor).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a rejected save points at the failed tariff", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  // The demo keeps templates in localStorage; a broken color stands in for a server refusal.
  await changeStored(page, (layout: { tariffs: Record<string, { accent: string }> }) => {
    layout.tariffs.plus.accent = "#12345";
  });
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await slide(editor, "Размер заголовка", "Огромный");
  await saveButton(editor).click();
  const alert = editor.locator(".cb-editor-alert");
  await expect(alert).toHaveText(
    "Шаблон не прошёл проверку: раздел «Картинки и цвета тарифов», поле tariffs.plus.accent"
  );
  await expect(alert).toBeFocused();
  await expect(alert).toBeInViewport();
  // The error opens the step that holds the field, and the tariff itself.
  await expect(editor.locator('.cb-rail-item[data-step="template"]')).toHaveAttribute(
    "aria-current",
    "page"
  );
  const plus = editor.locator('.cb-look[data-tariff="plus"]');
  await expect(plus).toHaveClass(/has-error/);
  await expect(plus.locator(".cb-look-head")).toHaveAttribute("aria-expanded", "true");
  // The section title is not hidden under the alert.
  const heading = editor.getByRole("heading", { name: "Картинки и цвета тарифов" });
  await expect(heading).toBeInViewport();
  await expect
    .poll(async () => {
      const [title, banner] = await Promise.all([heading.boundingBox(), alert.boundingBox()]);
      return Boolean(title && banner && title.y >= banner.y + banner.height);
    })
    .toBe(true);
  expect(errors).toEqual([]);
});

test("the preview stays beside the settings on a tablet", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 768 });
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  const settings = await editor.locator(".cb-editor-main").boundingBox();
  const aside = await editor.locator(".cb-editor-aside").boundingBox();
  expect(aside && settings && aside.x > settings.x + settings.width - 1).toBe(true);
  await expect(editor.locator(".cb-preview-note")).toBeInViewport();
  await expect(editor.getByRole("button", { name: "Предпросмотр" })).toHaveCount(0);
  // Only the settings scroll: the tabs and the preview keep their places.
  await editor.locator(".cb-editor-middle").evaluate((node) => node.scrollTo(0, 400));
  await expect(tabOf(editor, "Окно")).toBeInViewport();
  await expect(editor.locator(".cb-preview-devices")).toBeInViewport();
  expect((await editor.locator(".cb-editor-aside").boundingBox())?.y).toBe(aside?.y);
});

test("what was clicked stays in place while the columns change longer than usual", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto(url);
  // A busy renderer: the columns take their new widths long after the half second
  // the editor waits at least.
  await page.addStyleTag({
    content: `.cb-editor, .dialog-card.admin-dialog.cb-editor-dialog {
      transition-duration: 1600ms !important;
    }`,
  });
  const editor = await editTemplate(page, "Призма");
  await openStep(editor, "renewal");
  const pane = editor.locator(".cb-editor");
  const settings = editor.locator(".cb-editor-main");
  const choice = editor.getByRole("button", { name: "По центру", exact: true });
  await choice.scrollIntoViewIfNeeded();
  const before = (await choice.boundingBox())!.y;
  const wide = (await settings.boundingBox())!.width;
  await choice.click();
  await expect(pane).toHaveAttribute("data-preview", "wide");
  // The settings narrow all the way, and only then the place is measured.
  await expect
    .poll(async () => (await settings.boundingBox())!.width, { timeout: 5_000 })
    .toBeLessThan(wide - 100);
  await expect
    .poll(
      async () => {
        const first = (await settings.boundingBox())!.width;
        await page.waitForTimeout(150);
        return first - (await settings.boundingBox())!.width;
      },
      { timeout: 5_000 }
    )
    .toBe(0);
  await page.waitForTimeout(100);
  expect(Math.abs((await choice.boundingBox())!.y - before)).toBeLessThan(4);
  await expect(choice).toBeInViewport();
  expect(errors).toEqual([]);
});

test("a computer in the preview is large enough to read, and shows the real window", async ({
  page,
}) => {
  const errors = watchErrors(page);
  for (const [width, height, least] of [
    [1024, 768, 500],
    [1366, 768, 740],
    [1920, 1080, 1080],
  ]) {
    await page.setViewportSize({ width, height });
    await page.goto(url);
    const editor = await editTemplate(page, "Призма");
    await openStep(editor, "renewal");
    const pane = editor.locator(".cb-editor");
    const settings = editor.locator(".cb-editor-main");
    const before = (await settings.boundingBox())!.width;
    // A window picked for a computer turns the preview to it; what was clicked stays in sight.
    const choice = editor.getByRole("button", { name: "По центру", exact: true });
    if (width === 1366) {
      // Reproduce a late column resize even on a fast renderer.
      await page.addStyleTag({
        content: '.cb-editor[data-preview="wide"] { transition-delay: 550ms; }',
      });
    }
    await choice.click();
    await expect(pane).toHaveAttribute("data-preview", "wide");
    const frame = editor.locator(".cb-preview-desktop");
    await expect
      .poll(async () => (await frame.boundingBox())?.width, `${width}`)
      .toBeGreaterThan(least);
    await expect(choice).toBeInViewport({ ratio: 0.95 });
    expect((await settings.boundingBox())!.width).toBeGreaterThan(370);

    await editor.getByRole("button", { name: "Рисунок и заказ", exact: true }).click();
    // All of the window is in the frame, and its object takes the place it has in the shop.
    await expect
      .poll(async () => {
        const [card, box] = await Promise.all([
          frame.locator(".checkout .dialog-card, .dialog-card.checkout").first().boundingBox(),
          frame.boundingBox(),
        ]);
        return Boolean(card && box && card.y > box.y && card.y + card.height < box.y + box.height);
      })
      .toBe(true);
    await expect
      .poll(() =>
        frame.locator(".co-stage").evaluate((stage) => {
          const glass = stage.querySelector(".co-glass")!;
          return glass.getBoundingClientRect().width / stage.getBoundingClientRect().width;
        })
      )
      .toBeGreaterThan(0.6);

    await editor.getByRole("button", { name: "Развернуть на весь экран" }).click();
    await expect(pane).toHaveAttribute("data-preview", "large");
    await expect(settings).toBeHidden();
    await expect.poll(async () => (await frame.boundingBox())!.width).toBeGreaterThan(least + 100);
    // Tab goes round inside the large preview and never gets stuck on what is hidden.
    if (width === 1366) {
      const seen = new Set<string>();
      for (let count = 0; count < 40; count += 1) {
        await page.keyboard.press("Tab");
        seen.add(
          await page.evaluate(() => {
            const node = document.activeElement!;
            return node.matches("[data-preview-large]")
              ? "button"
              : node.closest(".cb-editor-aside")
                ? "inside"
                : "outside";
          })
        );
        if (count > 2 && seen.has("button")) break;
      }
      expect([...seen].sort()).toEqual(["button", "inside"]);
    }
    await page.keyboard.press("Escape");
    await expect(pane).toHaveAttribute("data-preview", "wide");
    await expect(editor.locator("[data-preview-large]")).toBeFocused();

    await editor.getByRole("button", { name: "Телефон", exact: true }).click();
    await expect(pane).not.toHaveAttribute("data-preview");
    await expect.poll(async () => (await settings.boundingBox())!.width).toBeCloseTo(before, 0);
  }
  expect(errors).toEqual([]);
});

test("the list of screens is icons beside a wide preview, with names for everyone", async ({
  page,
}) => {
  await page.goto(url);
  const editor = await editTemplate(page, "Призма");
  await editor.getByRole("button", { name: "Компьютер", exact: true }).click();
  const gift = editor.locator('.cb-rail-item[data-step="gift"]');
  await expect(gift).toHaveAttribute("title", /^Подарок/);
  await expect.poll(async () => (await gift.boundingBox())!.width).toBeLessThan(50);
  await expect(editor.getByRole("button", { name: /^Подарок/ })).toHaveCount(1);
  await gift.click();
  await expect(editor.locator(".cb-preview")).toHaveAttribute("data-scenario", "gift");
});

test("the preview starts every screen from its top", async ({ page }) => {
  await page.goto(url);
  const editor = await editTemplate(page, "Витрина");
  const top = () => editor.locator(".cb-preview .checkout .scroll-area__viewport").first();
  await openStep(editor, "first_purchase");
  await openPart(editor, "methods");
  await expect.poll(() => top().evaluate((node) => node.scrollTop)).toBeGreaterThan(0);
  await openStep(editor, "renewal");
  await expect.poll(() => top().evaluate((node) => node.scrollTop)).toBe(0);
});

test("on a phone the preview opens over the editor and nothing scrolls as a whole", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "gift");
  expect(await editor.evaluate((node) => node.scrollHeight - node.clientHeight)).toBeLessThan(2);
  const open = editor.getByRole("button", { name: "Предпросмотр" });
  await open.click();
  const over = page.locator(".cb-preview-over");
  await expect(over.locator(".cb-preview-phone")).toBeInViewport({ ratio: 0.95 });
  await expect(over.locator(".cb-preview")).toHaveAttribute("data-scenario", "gift");
  await page.keyboard.press("Escape");
  await expect(over).toHaveCount(0);
  await expect(editor).toBeVisible();
  await expect(open).toBeFocused();
});

test("a template cannot be saved without any name", async ({ page }) => {
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const names = editor.locator('[data-section="name"]');
  // The name is read in the admin only: one field, whatever the languages of the shop.
  const name = names.getByRole("textbox");
  await expect(name).toHaveCount(1);
  await expect(name).toHaveValue("Моя витрина");
  await name.fill("");
  await expect(names.getByRole("alert")).toHaveText(
    "Укажите название — без него шаблон не сохранить."
  );
  await expect(saveButton(editor)).toBeDisabled();
  await name.fill("Витрина к празднику");
  await expect(names.getByRole("alert")).toHaveCount(0);
  await expect(saveButton(editor)).toBeEnabled();
});

test("a new template is made from a base under one name", async ({ page }) => {
  await page.goto(url);
  await page.getByRole("button", { name: "Создать шаблон", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Создать шаблон" });
  const name = dialog.getByRole("textbox");
  await expect(name).toHaveCount(1);
  await expect(name).toHaveAttribute("placeholder", "Витрина — копия");
  await name.fill("Витрина к празднику");
  await dialog.locator('button[type="submit"]').click();
  const editor = page.locator(".cb-editor-dialog");
  await expect(editor.getByRole("heading", { name: "Витрина к празднику" })).toBeVisible();
  await expect(editor.locator('[data-section="name"]').getByRole("textbox")).toHaveValue(
    "Витрина к празднику"
  );
});

test("the preview dialog keeps the phone frame above its buttons", async ({ page }) => {
  for (const [width, height] of [
    [1440, 900],
    [1280, 800],
    [1024, 768],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await page.goto(url);
    await page
      .locator('[data-checkout-layouts] [data-layout-key="showcase"]')
      .getByRole("button", { name: "Посмотреть «Витрина»" })
      .click();
    const dialog = page.locator(".cb-preview-dialog");
    const frame = await dialog.locator(".cb-preview-phone").boundingBox();
    const footer = await dialog.locator(":scope > .dialog-footer").boundingBox();
    expect(frame && footer && frame.y + frame.height <= footer.y, `${width}×${height}`).toBe(true);
    await expect(dialog.locator(".cb-preview-note")).toBeInViewport();
    await page.keyboard.press("Escape");
  }
});

test("the preview pays like the Mini App: promo code and balance", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await page
    .locator('[data-checkout-layouts] [data-layout-key="compact"]')
    .getByRole("button", { name: "Посмотреть «Компактный»" })
    .click();
  const preview = page.locator(".cb-preview-dialog .checkout-layout-preview");
  const pay = preview.locator(".payment-submit-button");
  await expect(pay.locator('[aria-label="190 ₽"]')).toHaveCount(1);

  await preview.getByRole("button", { name: /Промокод/ }).click();
  await preview.getByPlaceholder("Введите промокод").fill("demo10");
  await preview.getByRole("button", { name: "Применить" }).click();
  await expect(preview).toContainText("Скидка 10%");
  await expect(pay.locator(".promo-price-pair b [aria-label='171 ₽']")).toHaveCount(1);

  await preview.getByRole("switch", { name: "Использовать баланс для оплаты" }).click();
  await expect(pay.locator(".promo-price-pair s")).toHaveText("171 ₽");
  await expect(pay.locator(".promo-price-pair b")).toHaveText("0 ₽");
  expect(errors).toEqual([]);
});

test("every screen has the same four tabs and only what acts on it", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const preview = editor.locator(".cb-preview");
  const steps: [string, string, string][] = [
    ["first_purchase", "Покупка", "Основа для остальных"],
    ["renewal", "Продление", "Как в «Покупке»"],
    ["tariff_change", "Смена тарифа", "Есть отличия"],
    ["addon", "Докупка", "Есть отличия"],
    ["balance_topup", "Пополнение", "Есть отличия"],
    ["gift", "Подарок", "Есть отличия"],
  ];
  await expect(editor.locator('[data-section="looks"]')).toBeVisible();
  await expect(editor.getByRole("tab")).toHaveCount(0);
  // The list of screens is the only screen switch: no chips in the preview.
  await expect(editor.locator(".cb-preview-chips")).toHaveCount(0);
  for (const [step, name, line] of steps) {
    await expect(editor.locator(`.cb-rail-item[data-step="${step}"]`)).toContainText(name);
    await expect(stepState(editor, step)).toHaveText(line);
    await openStep(editor, step);
    await expect(preview).toHaveAttribute("data-scenario", step);
    await expect(editor.getByRole("tab")).toHaveText([
      /^Окно/,
      /^Порядок/,
      /^Фон и постановка/,
      /^Поведение/,
    ]);
    // No screen waits for a switch: everything on it can be changed at once.
    await expect(editor.locator(".cb-editor-middle .cb-option:disabled")).toHaveCount(0);
  }
  await openTab(editor, "Поведение");
  await expect(editor.locator('[data-section="choice"]')).toBeVisible();
  await openStep(editor, "balance_topup");
  // Nothing to choose from the start, one window without steps.
  await expect(tabOf(editor, "Поведение")).toHaveAttribute("data-state", "active");
  await expect(editor.locator('[data-section="choice"]')).toHaveCount(0);
  await openTab(editor, "Окно");
  await expect(editor.getByText("Ход покупки")).toHaveCount(0);
  await openTab(editor, "Порядок");
  expect(await order(editor)).toEqual(["header", "amount", "methods", "summary"]);
  expect(errors).toEqual([]);
});

test("renewal's own price size leaves purchase as it is", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const price = editor.locator(".cb-preview .co-price-big").first();
  const fontSize = () => price.evaluate((node) => getComputedStyle(node).fontSize);
  const size = slider(editor, "Размер цен");

  await openStep(editor, "first_purchase");
  await setView(editor, "periods", "switch");
  await expect(price).toBeVisible();
  const purchaseSize = await fontSize();
  expect(purchaseSize).toBe("34px");

  // Nothing is switched off: the slider starts at purchase's value and simply moves.
  await openStep(editor, "renewal");
  await openTab(editor, "Окно");
  await expect(size).toHaveAttribute("aria-valuetext", "Крупный");
  await slide(editor, "Размер цен", "Мелкий");
  await expect.poll(fontSize).toBe("22px");
  await expect(stepState(editor, "renewal")).toHaveText("Есть отличия");
  await expect(editor.locator("[data-differs]")).toContainText("Отличается от «Покупки»");
  // Purchase's value again: no difference is left.
  await size.focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await expect(size).toHaveAttribute("aria-valuetext", "Крупный");
  await expect(stepState(editor, "renewal")).toHaveText("Как в «Покупке»");
  await expect(editor.locator("[data-differs]")).toHaveCount(0);
  await page.keyboard.press("Home");
  await expect(size).toHaveAttribute("aria-valuetext", "Мелкий");

  await openStep(editor, "first_purchase");
  await expect(size).toHaveAttribute("aria-valuetext", "Крупный");
  await expect.poll(fontSize).toBe(purchaseSize);

  await saveEditor(editor);
  const saved = await storedLayout(page, "my-showcase");
  expect(saved?.typography?.price).toBe("l");
  // One changed value is one stored field.
  expect(saved?.scenarios.renewal).toEqual({ typography: { price: "s" } });
  expect(errors).toEqual([]);
});

test("a window of its own stays when purchase changes, and goes back in one tap", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const preview = editor.locator(".cb-preview");
  const phone = editor.locator('[data-section="phone"]');

  await openStep(editor, "tariff_change");
  await expect(preview).toHaveAttribute("data-window", "sheet");
  // A tariff change can go step by step too.
  await expect(editor.getByRole("group", { name: "Ход покупки" })).toBeVisible();
  await card(phone, "page").click();
  await expect(tabOf(editor, "Окно").locator("[data-changed]")).toHaveCount(1);

  await openStep(editor, "first_purchase");
  await card(phone, "center").click();
  await expect(preview).toHaveAttribute("data-window", "center");
  // Renewal repeats purchase.
  await openStep(editor, "renewal");
  await expect(preview).toHaveAttribute("data-window", "center");

  await openStep(editor, "tariff_change");
  await expect(preview).toHaveAttribute("data-window", "page");
  await editor.locator("[data-restore]").click();
  await expect(preview).toHaveAttribute("data-window", "center");
  await expect(editor.locator("[data-replaced]")).toContainText("Снова как в «Покупке»");
  const undo = editor.getByRole("button", { name: "Отменить" });
  await expect(undo).toBeFocused();
  // The other tabs were left alone.
  await expect(tabOf(editor, "Фон и постановка").locator("[data-changed]")).toHaveCount(1);
  await undo.click();
  await expect(preview).toHaveAttribute("data-window", "page");
  await expect(tabOf(editor, "Окно")).toBeFocused();

  await saveEditor(editor);
  const saved = await storedLayout(page, "my-showcase");
  expect(saved?.window?.phone).toBe("center");
  expect(saved?.scenarios.tariff_change?.window).toEqual({ phone: "page" });
  expect(saved?.scenarios.renewal).toBeUndefined();
  expect(errors).toEqual([]);
});

test("tariff change keeps its own order after saving", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  let editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "tariff_change");
  await openTab(editor, "Порядок");
  expect(await order(editor)).toEqual([
    "header",
    "tariffs",
    "compare",
    "strategy",
    "methods",
    "summary",
  ]);

  await editor.getByRole("button", { name: "Поднять «Способ оплаты»" }).click();
  await editor.getByRole("button", { name: "Поднять «Способ оплаты»" }).click();
  const moved = ["tariffs", "methods", "compare", "strategy", "summary"];
  await expect.poll(() => order(editor)).toEqual(["header", ...moved]);
  // Every move is seen in the window.
  await expect.poll(() => drawn(editor)).toEqual(moved);

  await saveEditor(editor);
  const saved = await storedLayout(page, "my-showcase");
  const savedTypes = (saved?.scenarios.tariff_change?.blocks || []).map((block) => block.type);
  expect(savedTypes.indexOf("methods")).toBeLessThan(savedTypes.indexOf("compare"));
  // Purchase keeps its own order.
  const purchase = (saved?.blocks || []).map((block) => block.type);
  expect(purchase.indexOf("methods")).toBeGreaterThan(purchase.indexOf("periods"));

  await editor.getByRole("button", { name: BACK }).click();
  await page.reload();
  editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "tariff_change");
  await openTab(editor, "Порядок");
  await expect.poll(() => order(editor)).toEqual(["header", ...moved]);
  await expect.poll(() => drawn(editor)).toEqual(moved);
  expect(errors).toEqual([]);
});

test("the order goes by the steps of the window", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await segment(editor, "Ход покупки", "По шагам").click();
  await openTab(editor, "Порядок");
  await expect(editor.locator("[data-step-heading]")).toHaveText([
    "Шаг 1. Тариф",
    "Шаг 2. Срок",
    "Шаг 3. Оплата",
  ]);
  // What cannot move has no handle and no arrows: the header, the button, a step of one.
  const row = (block: string) => editor.locator(`.ui-sortable-item:has([data-block="${block}"])`);
  for (const block of ["header", "summary"]) await expect(row(block)).toHaveCount(0);
  await expect(row("tariffs").locator(".ui-sortable-handle, [data-move]")).toHaveCount(0);
  await expect(row("periods").locator(".ui-sortable-handle")).toHaveCount(1);

  // A row dragged far below its step stops at the end of the step.
  const handle = row("periods").locator(".ui-sortable-handle");
  const from = (await handle.boundingBox())!;
  const far = (await row("balance").boundingBox())!;
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(from.x + from.width / 2, far.y + far.height, { steps: 12 });
  await page.mouse.up();
  await expect
    .poll(() => order(editor).then((rows) => rows.slice(0, 5)))
    .toEqual(["header", "tariffs", "addons", "periods", "methods"]);

  // An own text goes to any step, and the preview opens the step it is on.
  await editor.locator('[data-add="text"]').click();
  await editor.getByRole("textbox", { name: "Текст, до 500 знаков (RU)" }).fill("Свои слова");
  await openTab(editor, "Порядок");
  const text = editor.locator('[data-block="text"] [data-move="up"]');
  const preview = editor.locator(".cb-preview .checkout-layout-preview");
  while (await text.isEnabled()) await text.click();
  await expect
    .poll(() => order(editor).then((rows) => rows.slice(0, 3)))
    .toEqual(["header", "text", "tariffs"]);
  await expect(preview.locator('[data-block="text"][data-focused]')).toContainText("Свои слова");
  await editor.locator('[data-row][data-block="methods"]').hover();
  await expect(preview.locator('[data-block="methods"][data-focused]')).toBeVisible();

  // The renewed tariff is not a choice: it stays on top of the first step.
  await openStep(editor, "renewal");
  await expect(row("tariffs")).toContainText("всегда первый");
  await expect(row("tariffs").locator(".ui-sortable-handle, [data-move]")).toHaveCount(0);
  await expect(editor.locator("[data-step-heading]").first()).toHaveText("Шаг 1. Срок");
  await openStep(editor, "addon");
  await expect(editor.locator("[data-step-heading]").first()).toHaveText("Шаг 1. Докупка");
  expect(errors).toEqual([]);
});

test("what was saved under the button stays there, and opening it changes nothing", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  await changeStored(
    page,
    (layout: { blocks: { type: string; view: string; text?: object }[] }) => {
      const summary = layout.blocks.findIndex((block) => block.type === "summary");
      const [button] = layout.blocks.splice(summary, 1);
      const header = layout.blocks.shift()!;
      layout.blocks.splice(1, 0, header);
      layout.blocks.push(
        { ...button, view: "inline" },
        { type: "text", view: "plain", text: { ru: "Мелким шрифтом" } }
      );
    }
  );
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Порядок");
  // A header saved in the middle is on top in the window, so it is on top here.
  const rows = await order(editor);
  expect([rows[0], ...rows.slice(-2)]).toEqual(["header", "summary", "text"]);
  await expect(editor.locator(".cb-order-after")).toContainText("Под кнопкой");
  await expect(state(editor)).toHaveText("");
  await expect(editor.locator('[data-add="text"]')).toBeVisible();
  await editor.getByRole("button", { name: "Поставить «Свой текст» над кнопкой оплаты" }).click();
  await expect(editor.locator(".cb-order-after")).toHaveCount(0);
  expect((await order(editor)).slice(-2)).toEqual(["text", "summary"]);
  await expect
    .poll(() => drawn(editor).then((list) => list.slice(-2)))
    .toEqual(["text", "summary"]);
  expect(errors).toEqual([]);
});

test("order and look differ and go back to purchase separately", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const dots = () =>
    editor
      .locator(".cb-tabs-trigger:has([data-changed])")
      .evaluateAll((tabs) => tabs.map((tab) => tab.firstChild?.textContent));
  await openStep(editor, "renewal");
  await openTab(editor, "Порядок");
  await editor.getByRole("button", { name: "Опустить «Промокод»" }).click();
  expect(await dots()).toEqual(["Порядок"]);
  await setView(editor, "periods", "cards");
  expect(await dots()).toEqual(["Порядок", "Фон и постановка"]);

  await openTab(editor, "Порядок");
  await editor.locator("[data-restore]").click();
  expect(await dots()).toEqual(["Фон и постановка"]);
  const periods = await openPart(editor, "periods");
  await expect(card(periods, "cards")).toHaveAttribute("aria-pressed", "true");
  // Purchase's other looks still come through.
  await openStep(editor, "first_purchase");
  await setView(editor, "methods", "list");
  await openStep(editor, "renewal");
  await expect(editor.locator('.cb-part[data-block="methods"]')).toContainText("Список");
  await expect(editor.locator('.cb-part[data-block="periods"]')).toContainText("Карточки");
  await editor.locator("[data-restore]").click();
  await expect(stepState(editor, "renewal")).toHaveText("Как в «Покупке»");
  await saveEditor(editor);
  expect((await storedLayout(page, "my-showcase"))?.scenarios.renewal).toBeUndefined();
  expect(errors).toEqual([]);
});

test("vibration is the theme's, a template's own stored one still answers", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  type Layout = {
    haptics?: string;
    scenarios: Record<string, Record<string, unknown> | undefined>;
  };
  await changeStored(page, (layout: Layout) => {
    layout.haptics = "off";
    layout.scenarios.gift = { ...layout.scenarios.gift, haptics: "medium" };
  });
  const editor = await editTemplate(page, "Моя витрина");
  const preview = editor.locator(".cb-preview");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Поведение");
  // The template editor no longer sets it: the theme does.
  await expect(slider(editor, "Вибрация")).toHaveCount(0);
  await expect(editor.locator('[data-section="theme-motion"]')).toBeVisible();
  await expect(preview).toHaveAttribute("data-haptics", "off");
  await openStep(editor, "gift");
  await expect(preview).toHaveAttribute("data-haptics", "medium");
  expect(errors).toEqual([]);
});

test("a rejected field opens its screen, tab and block", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  // A view of another screen stands in for a server refusal.
  type Layout = {
    blocks: { type: string; view: string }[];
    scenarios: Record<string, { blocks: { type: string; view: string }[] } | undefined>;
  };
  await changeStored(page, (layout: Layout) => {
    layout.scenarios.renewal = {
      blocks: layout.blocks.map((block) =>
        block.type === "tariffs" ? { ...block, view: "pair", current: undefined } : block
      ),
    };
  });
  let editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await slide(editor, "Размер заголовка", "Огромный");
  await saveButton(editor).click();
  const alert = editor.locator(".cb-editor-alert");
  await expect(alert).toHaveText(
    "Шаблон не прошёл проверку: экран «Продление», вкладка «Фон и постановка», поле scenarios.renewal.blocks.1.view"
  );
  const renewal = editor.locator('.cb-rail-item[data-step="renewal"]');
  await expect(renewal).toHaveAttribute("aria-current", "page");
  await expect(renewal).toHaveClass(/has-error/);
  const part = editor.locator('.cb-part[data-block="tariffs"]');
  await expect(part).toHaveClass(/has-error/);

  // The mark goes with the block and away with the fault, not with the next save.
  await openTab(editor, "Порядок");
  const wrong = editor.locator("[data-row].has-error");
  await expect(wrong).toHaveAttribute("data-block", "tariffs");
  await editor.getByRole("button", { name: "Опустить «Выбор срока»" }).click();
  await expect(wrong).toHaveAttribute("data-block", "tariffs");
  await expect(alert).toBeVisible();
  await setView(editor, "tariffs", "list");
  await expect(alert).toHaveCount(0);
  await expect(renewal).not.toHaveClass(/has-error/);
  await expect(part).not.toHaveClass(/has-error/);

  // On another screen than the one that is open: that one opens, and the block in it.
  await changeStored(page, (layout: Layout) => {
    delete layout.scenarios.renewal;
    layout.blocks.find((block) => block.type === "tariffs")!.view = "pair";
  });
  editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "gift");
  await slide(editor, "Размер заголовка", "Огромный");
  await saveButton(editor).click();
  await expect(alert).toHaveText(
    "Шаблон не прошёл проверку: экран «Покупка», вкладка «Фон и постановка», поле blocks.1.view"
  );
  await expect(part).toHaveClass(/has-error/);
  await expect(part.locator(".cb-part-body")).toBeInViewport();
  expect(errors).toEqual([]);
});

test("the preview draws the shop's own tariffs with the looks set for them", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const preview = editor.locator(".checkout-layout-preview");
  // The demo shop sells Стандарт, Plus, Premium and Family, not the demo checkout tariffs.
  const cards = preview.locator('.checkout-block[data-block="tariffs"] [role="radio"]');
  await expect(cards.filter({ hasText: "Plus" })).toHaveCount(1);
  await expect(cards.filter({ hasText: "Family" })).toHaveCount(1);
  await expect(cards.filter({ hasText: "Базовый" })).toHaveCount(0);

  // One tariff is open at a time.
  await editor.locator('[data-tariff="plus"] .cb-look-head').click();
  await expect(editor.locator(".cb-look-body")).toHaveCount(1);
  await editor.getByRole("textbox", { name: "Подпись тарифа «Plus» (RU)" }).fill("Хит сезона");
  const plus = cards.filter({ hasText: "Plus" });
  await expect(plus).toContainText("Хит сезона");
  await plus.click();
  await expect(plus).toHaveAttribute("aria-checked", "true");
  await expect(preview.locator(".checkout")).toContainText("Plus");
  // The library preview shows the same catalog.
  await editor.getByRole("button", { name: BACK }).click();
  await page.getByRole("button", { name: "Выйти без сохранения" }).click();
  await page
    .locator("[data-checkout-layouts]")
    .getByRole("button", { name: "Посмотреть «Витрина»" })
    .click();
  const library = page.locator(".cb-preview-dialog .checkout-layout-preview");
  await expect(library.locator('[role="radio"]').filter({ hasText: "Premium" })).toHaveCount(1);
  expect(errors).toEqual([]);
});

test("free text written for purchase stays on purchase", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const preview = editor.locator(".cb-preview .checkout-layout-preview");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Порядок");
  await editor.locator('[data-add="text"]').click();
  // Without words there is nothing to see yet, and the list says so.
  await openTab(editor, "Порядок");
  await expect(editor.locator('[data-row][data-block="text"]')).toContainText(
    "Не видно: текст ещё не написан"
  );
  await editor.locator('[data-block="text"] [data-open-look]').click();
  await editor
    .getByRole("textbox", { name: "Текст, до 500 знаков (RU)" })
    .fill("Только для покупки");
  await expect(preview).toContainText("Только для покупки");
  await openTab(editor, "Порядок");
  for (const step of ["renewal", "tariff_change", "addon", "balance_topup", "gift"]) {
    await openStep(editor, step);
    await expect(preview).toHaveAttribute("data-scenario", step);
    await expect(preview).not.toContainText("Только для покупки");
    expect(await order(editor)).not.toContain("text");
  }
  expect(errors).toEqual([]);
});

for (const width of [1440, 390]) {
  test(`the special style is chosen in even rows at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(url);
    const editor = await editTemplate(page, "Моя витрина");
    // A screen can be taken from a template; the window's style is no screen.
    await openStep(editor, "first_purchase");
    await expect(editor.locator("[data-take]")).toHaveCount(1);
    await openStep(editor, "style");
    await expect(editor.locator("[data-take]")).toHaveCount(0);

    const modes = editor.locator('[data-section="special-style"]');
    await expect(modes.locator(".cb-option .cb-sketch")).toHaveCount(2);
    const pause = await modes.evaluate(
      (node) =>
        node.querySelector(".cb-option")!.getBoundingClientRect().top -
        node.getBoundingClientRect().top
    );
    expect(pause).toBeGreaterThanOrEqual(12);

    await card(modes, "special").click();
    const add = editor.locator("[data-add]");
    while (await add.count()) await add.first().click();
    const controls = editor.locator(".cb-style-control");
    await expect(controls).toHaveCount(6);
    for (const control of await controls.all()) {
      const name = String(await control.getAttribute("data-style"));
      const tops = () =>
        control
          .locator(".cb-segment")
          .evaluateAll(
            (nodes) => new Set(nodes.map((node) => (node as HTMLElement).offsetTop)).size
          );
      await expect.poll(tops, name).toBe(1);
      for (const label of await control.locator(".cb-segment").allTextContents())
        expect(label.charAt(0), label).toBe(label.charAt(0).toUpperCase());
    }
  });
}

test("a screen takes its design from any other template", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const preview = editor.locator(".cb-preview");
  const line = stepState(editor, "addon");
  const addons = preview.locator('.checkout-block[data-block="addons"]');
  const dialog = page.locator(".cb-take-dialog");
  const take = editor.getByRole("button", { name: "Взять из шаблона" });
  await openStep(editor, "addon");
  // The showcase has add-on cards of its own; without them the screen repeats purchase.
  await expect(line).toHaveText("Есть отличия");
  await expect(addons).toHaveAttribute("data-view", "cards");
  await openTab(editor, "Фон и постановка");
  await editor.locator("[data-restore]").click();
  await expect(line).toHaveText("Как в «Покупке»");
  await expect(preview).toHaveAttribute("data-window", "sheet");
  await expect(addons).toHaveAttribute("data-view", "stepper");

  await take.click();
  await expect(dialog.locator(".cb-option")).toHaveCount(6);
  await card(dialog, "classic").click();
  await expect(dialog).toHaveCount(0);
  await expect(preview).toHaveAttribute("data-window", "center");
  await expect(addons).toHaveAttribute("data-view", "sliders");
  await expect(line).toHaveText("Есть отличия");
  await expect(editor.locator("[data-replaced]")).toContainText("Экран взят из «Классический»");
  const undo = editor.getByRole("button", { name: "Отменить" });
  await expect(undo).toBeFocused();

  await undo.click();
  await expect(preview).toHaveAttribute("data-window", "sheet");
  await expect(line).toHaveText("Как в «Покупке»");

  // The taken design stays editable; after a change it is no template's own any more.
  await take.click();
  await card(dialog, "classic").click();
  await take.click();
  await expect(card(dialog, "classic")).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Escape");
  await expect(take).toBeFocused();
  await openTab(editor, "Окно");
  await card(editor.locator('[data-section="phone"]'), "page").click();
  await expect(preview).toHaveAttribute("data-window", "page");
  await expect(undo).toHaveCount(0);
  await take.click();
  await expect(dialog.locator('.cb-option[aria-pressed="true"]')).toHaveCount(0);
  await page.keyboard.press("Escape");

  await openStep(editor, "first_purchase");
  await expect(preview).toHaveAttribute("data-window", "sheet");
  await expect(preview).toHaveAttribute("data-tariffs", "carousel");
  await saveEditor(editor);
  const saved = await storedLayout(page, "my-showcase");
  expect(saved?.scenarios.addon?.window?.phone).toBe("page");
  expect(saved?.scenarios.addon?.blocks?.find((block) => block.type === "addons")?.view).toBe(
    "sliders"
  );
  expect(errors).toEqual([]);
});

test("the description is edited in any template's editor, its block leads there", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const library = page.locator("[data-checkout-layouts]");
  // No card of its own beside the templates.
  await expect(library.getByRole("textbox")).toHaveCount(0);

  const editor = await editTemplate(page, "Моя витрина");
  const preview = editor.locator(".cb-preview .checkout-layout-preview");
  const section = editor.locator('[data-section="description"]');
  const enabled = section.getByRole("switch", { name: "Показывать описание" });
  const text = section.getByRole("textbox", { name: "Описание подписки (RU)" });
  await expect(enabled).toBeChecked();
  await expect(text).toHaveValue(/Покупая или продлевая подписку/);

  // The block shows the text and leads to its field; the editor and its changes stay.
  await openStep(editor, "first_purchase");
  await card(editor.locator('[data-section="phone"]'), "center").click();
  const part = await openPart(editor, "description");
  await expect(part).toContainText("Покупая или продлевая подписку");
  await expect(part.getByRole("textbox", { name: /Описание подписки/ })).toHaveCount(0);
  await part.locator("[data-edit-description]").click();
  await expect(editor.locator('.cb-rail-item[data-step="template"]')).toHaveAttribute(
    "aria-current",
    "page"
  );
  await expect(text).toBeFocused();
  await expect(text).toBeInViewport();
  await text.fill("Новый текст");
  await expect(preview).toContainText("Новый текст");

  // One Save for the template and the store's text.
  await saveEditor(editor);
  expect((await storedLayout(page, "my-showcase"))?.window?.phone).toBe("center");
  await openStep(editor, "gift");
  await expect(editor.locator('.cb-part[data-block="description"]')).toHaveCount(0);

  // A template without the block says where the text is still seen.
  const note = section.locator("[data-description-note]");
  await openStep(editor, "template");
  await expect(note).toHaveCount(0);
  await openStep(editor, "first_purchase");
  await openTab(editor, "Порядок");
  await editor.getByRole("button", { name: "Скрыть «Описание подписки»" }).click();
  await openStep(editor, "template");
  await expect(note).toContainText("только в боте");
  await editor.getByRole("button", { name: BACK }).click();
  await page.getByRole("button", { name: "Выйти без сохранения", exact: true }).click();

  // The shared text is changed from a built-in as well, and saved where it is.
  await editTemplate(page, "Витрина");
  await expect(text).toHaveValue("Новый текст");
  await enabled.click();
  await expect(text).toBeDisabled();
  await expect(note).toContainText("Описание выключено");
  await expect(preview).not.toContainText("Новый текст");
  await saveEditor(editor);
  await editor.getByRole("button", { name: BACK }).click();
  await expect(editor).toHaveCount(0);

  await editTemplate(page, "Классический");
  await expect(enabled).not.toBeChecked();
  await editor.getByRole("button", { name: BACK }).click();
  await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Порядок");
  const row = editor.locator('[data-row][data-block="description"]');
  await expect(row).toContainText("Не видно: описание выключено или на этом языке нет текста");
  // Nobody sees it now, so moving it would change nothing.
  await expect(row.locator("[data-move]")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("the editor saves and drops only its own store settings", async ({ page }) => {
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const text = editor.getByRole("textbox", { name: "Описание подписки (RU)" });
  await text.fill("Черновик");
  await editor.getByRole("button", { name: "Назад к оформлению покупки" }).click();
  const confirm = page.getByRole("dialog", { name: "Выйти без сохранения?" });
  await confirm.getByRole("button", { name: "Остаться" }).click();
  await expect(text).toHaveValue("Черновик");
  await editor.getByRole("button", { name: "Назад к оформлению покупки" }).click();
  await confirm.getByRole("button", { name: "Выйти без сохранения", exact: true }).click();

  await editTemplate(page, "Моя витрина");
  await expect(text).not.toHaveValue("Черновик");
  await text.fill("Готово");
  await saveEditor(editor);
  await editor.getByRole("button", { name: "Назад к оформлению покупки" }).click();
  await page.reload();
  await editTemplate(page, "Моя витрина");
  await expect(text).toHaveValue("Готово");
});

test("settings search reveals the tariff slider switch on a short phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 460 });
  await page.goto("/demo/runtime/admin/settings");
  await page.locator(".admin-settings-search-input").fill("ползунки");
  await page
    .getByRole("option")
    .filter({ hasText: "WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT" })
    .click();
  const editor = page.locator('.cb-editor[data-layout="classic"][data-step="first_purchase"]');
  const row = editor.locator(
    '[data-settings-anchor="settings-field:WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT"]'
  );
  await expect(row).toBeFocused();
  const sliders = row.getByRole("switch", { name: "Ползунки сразу открыты" });
  await expect(sliders).toBeInViewport({ ratio: 1 });
  await expect(sliders).not.toBeChecked();
  await sliders.click();
  await expect(sliders).toBeChecked();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Выйти без сохранения", exact: true }).click();
  await page.reload();
  await expect(page.locator("[data-checkout-layouts]")).toBeVisible();
  await expect(page.locator(".cb-editor")).toHaveCount(0);
});

test("classic keeps its store settings and saves the rest as the shop's own", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const library = page.locator("[data-checkout-layouts]");
  // «Appearance» has no settings of its own besides the editors.
  await expect(page.locator(".appearance-preferences-trigger")).toHaveCount(0);

  const editor = await editTemplate(page, "Классический");
  const shop = editor.locator('[data-section="classic"]');
  const dropdown = segment(shop, "Способ оплаты", "Выпадающий список");
  const buttons = segment(shop, "Способ оплаты", "Отдельные кнопки");
  const sliders = shop.getByRole("switch", { name: "Ползунки сразу открыты" });
  const digits = shop.getByRole("switch", { name: "Плавная смена цифр" });
  const back = editor.getByRole("button", { name: BACK });
  const save = editor.locator("[data-save]");
  await expect(editor.locator("[data-own-note]")).toContainText(
    "сохраняются прямо в «Классическом»"
  );
  await expect(editor.locator('[data-section="looks"]')).toHaveCount(0);
  await openStep(editor, "first_purchase");
  await expect(shop).toContainText("Настройки магазина");
  await expect(shop).toContainText("они всегда открываются в нём");
  await expect(shop.locator(".cb-row")).toHaveCount(3);
  await expect(editor.getByRole("tab")).toHaveCount(4);
  await expect(dropdown).toHaveAttribute("aria-pressed", "true");
  await expect(sliders).not.toBeChecked();
  await expect(digits).toBeChecked();
  await expect(save).toBeDisabled();

  // The preview follows at once, on every screen.
  await buttons.click();
  await sliders.click();
  await digits.click();
  await expect(save).toHaveText("Сохранить");
  const preview = editor.locator(".checkout-layout-preview");
  const rolling = () =>
    preview
      .locator("number-flow-svelte")
      .first()
      .evaluate((node) => (node as unknown as { animated: boolean }).animated);
  await expect(preview.locator(".checkout-tariff-card")).toHaveClass(/is-editing/);
  expect(await rolling()).toBe(false);
  await openStep(editor, "renewal");
  await expect(preview).toHaveAttribute("data-scenario", "renewal");
  await expect(preview.locator(".checkout-tariff-card")).toHaveClass(/is-editing/);
  await expect(editor).toContainText("Повторяет «Покупку»");

  // Leaving drops everything; the store settings alone are saved in classic itself.
  await back.click();
  await page.getByRole("button", { name: "Выйти без сохранения", exact: true }).click();
  await editTemplate(page, "Классический");
  await openStep(editor, "first_purchase");
  await expect(dropdown).toHaveAttribute("aria-pressed", "true");
  await expect(sliders).not.toBeChecked();
  await expect(digits).toBeChecked();
  expect(await rolling()).toBe(true);
  await buttons.click();
  await sliders.click();
  await digits.click();
  await saveEditor(editor);
  await expect(save).toBeDisabled();
  await expect(library.locator(".cb-card")).toHaveCount(7);

  // Anything else makes a template of the shop's own, which starts from what classic shows.
  await card(editor.locator('[data-section="phone"]'), "sheet").click();
  await expect(save).toHaveText("Сохранить как мой шаблон");
  await save.click();
  const done = editor.locator("[data-own-saved] p");
  await expect(done).toHaveText(
    "Сохранено как «Классический — копия». Магазин теперь показывает его вместо «Классический»."
  );
  await expect(editor.getByRole("heading", { name: "Классический — копия" })).toBeVisible();
  const saved = await storedLayout(page, "classic-copy");
  expect(saved?.window?.phone).toBe("sheet");
  expect(saved?.blocks?.find((block) => block.type === "methods")?.view).toBe("grid");
  expect(saved?.blocks?.find((block) => block.type === "addons")?.expanded).toBe(true);
  expect(saved?.animate_values).toBe(false);
  // Its own settings are in its tabs now, and the shop can go back to classic.
  await expect(editor.locator('[data-section="classic"]')).toHaveCount(0);
  await editor.locator("[data-own-restore]").click();
  await expect(done).toHaveText(
    "Магазин снова показывает «Классический». Шаблон «Классический — копия» остался в библиотеке."
  );

  // Classic kept what was saved in it.
  await page.reload();
  await expect(library.locator('[data-layout-key="classic"]')).toContainText("Активен");
  await editTemplate(page, "Классический");
  await openStep(editor, "first_purchase");
  await expect(buttons).toHaveAttribute("aria-pressed", "true");
  await expect(sliders).toBeChecked();
  await expect(digits).not.toBeChecked();
  await back.click();
  await library.getByRole("button", { name: "Ещё действия с «Классический»" }).click();
  await expect(page.locator(".cb-card-menu").getByRole("button")).toHaveText([
    "Сделать копию",
    "Экспорт JSON",
  ]);
  expect(errors).toEqual([]);
});

test("rolling digits are a template's stored choice until the theme says", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  type Layout = {
    animate_values?: boolean;
    scenarios: Record<string, Record<string, unknown> | undefined>;
  };
  await changeStored(page, (layout: Layout) => {
    layout.animate_values = false;
    layout.scenarios.renewal = { ...layout.scenarios.renewal, animate_values: true };
  });
  const editor = await editTemplate(page, "Моя витрина");
  const rolling = () =>
    editor
      .locator(".checkout-layout-preview number-flow-svelte")
      .first()
      .evaluate((node) => (node as unknown as { animated: boolean }).animated);
  await openStep(editor, "first_purchase");
  await openTab(editor, "Поведение");
  await expect(editor.getByRole("switch", { name: "Плавная смена цифр" })).toHaveCount(0);
  await expect.poll(rolling).toBe(false);
  await openStep(editor, "renewal");
  await expect.poll(rolling).toBe(true);
  expect(errors).toEqual([]);
});

test("a tariff block offers only what its view draws on the screen", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const facts = () =>
    editor
      .locator(".cb-part-body [data-fact]")
      .evaluateAll((chips) => chips.map((chip) => (chip as HTMLElement).dataset.fact));
  const picture = editor.getByRole("group", { name: "Картинка", exact: true });
  const pressed = picture.locator('[aria-pressed="true"]');
  const all = ["description", "traffic", "devices", "premium", "from_price", "label", "corner"];

  await openStep(editor, "first_purchase");
  const part = await openPart(editor, "tariffs");
  await expect.poll(facts).toEqual(all);
  await expect(picture.getByRole("button")).toHaveText(["Нет", "Внутри", "Выступает"]);
  await expect(pressed).toHaveText("Выступает");
  await picture.getByRole("button", { name: "Нет" }).click();
  await expect(pressed).toHaveText("Нет");
  await picture.getByRole("button", { name: "Выступает" }).click();

  await setView(editor, "tariffs", "list");
  await expect.poll(facts).toEqual(all);
  // A row has no edge to rise over.
  await expect(picture.getByRole("button")).toHaveText(["Нет", "Внутри"]);
  await expect(pressed).toHaveText("Внутри");
  await setView(editor, "tariffs", "tabs");
  await expect.poll(facts).toEqual(["description"]);
  await expect(picture).toHaveCount(0);
  await part.getByRole("button", { name: "Описание", exact: true }).click();
  await saveEditor(editor);
  // What tabs do not show stays stored and returns with a view that shows it.
  const saved = await storedLayout(page, "my-showcase");
  const stored = saved?.blocks?.find((block) => block.type === "tariffs");
  expect(stored?.show).toEqual(["image", "traffic", "devices", "from_price", "label"]);

  await openTab(editor, "Поведение");
  const preselect = editor.getByRole("combobox", { name: "Что выбрано сразу" });
  await expect(preselect).toBeVisible();
  await expect(editor.getByText("Без прошлых оплат — тариф по умолчанию")).toBeVisible();
  await openStep(editor, "tariff_change");
  await setView(editor, "tariffs", "grid");
  await expect.poll(facts).toEqual(all.filter((fact) => fact !== "from_price"));
  await openTab(editor, "Поведение");
  await expect(preselect).toHaveCount(0);
  await expect(editor.getByRole("switch", { name: "Пропускать шаг без выбора" })).toHaveCount(1);
  expect(errors).toEqual([]);
});

test("the best value badge tells when no tariff sells its period", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  await changeStored(page, (layout: { blocks: { type: string; badge?: unknown }[] }) => {
    layout.blocks.find((block) => block.type === "periods")!.badge = 9;
  });
  const editor = await editTemplate(page, "Моя витрина");
  const hint = editor.getByText("Такого срока нет ни у одного тарифа");
  await openStep(editor, "first_purchase");
  await openPart(editor, "periods");
  const badge = editor.getByRole("combobox", { name: "Выгодный срок" });
  await expect(badge).toContainText("9 мес.");
  await expect(hint).toBeVisible();
  await badge.click();
  // The shop's own periods plus the stored one.
  await expect(page.getByRole("option")).toHaveText([
    "Самый дешёвый за месяц",
    "Не выделять",
    "1 мес.",
    "3 мес.",
    "6 мес.",
    "9 мес.",
    "12 мес.",
  ]);
  await page.getByRole("option", { name: "12 мес." }).click();
  await expect(hint).toHaveCount(0);
  expect(errors).toEqual([]);
});

for (const enabled of [true, false]) {
  test(`a hidden balance block ${enabled ? "warns" : "is silent"} when balance payment is ${
    enabled ? "on" : "off"
  }`, async ({ page }) => {
    await changeSettings(page, {
      USER_BALANCE_ENABLED: enabled,
      PARTNER_BALANCE_PAYMENT_ENABLED: enabled,
    });
    // The plain demo switches partner balance payment on at every start; this mode does not.
    await page.goto(`${url}&mock=partner-referral-enabled`);
    const editor = await editTemplate(page, "Моя витрина");
    const warning = editor.locator("[data-balance-note]");
    await openStep(editor, "first_purchase");
    await openTab(editor, "Порядок");
    await expect(warning).toHaveCount(0);
    await editor.getByRole("button", { name: "Скрыть «Оплата с баланса»" }).click();
    const add = editor.locator('[data-add="balance"]');
    await expect(add).toBeVisible();
    await expect(warning).toHaveCount(enabled ? 1 : 0);
    await add.click();
    await expect(warning).toHaveCount(0);
  });
}

test("tariff looks follow a renamed tariff and include one sold by link", async ({ page }) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/demo/runtime/admin/tariffs");
  const dialog = page.locator(".dialog-card.admin-tariff-dialog");
  const changeTariff = async (key: string, change: () => Promise<void>) => {
    await page
      .locator(".admin-tariff-card")
      .filter({ has: page.locator("code", { hasText: new RegExp(`^${key}$`) }) })
      .locator('[data-admin-action="open-tariff-editor"]')
      .click();
    await expect(dialog).toBeVisible();
    await change();
    await dialog.locator(".admin-dialog-actions").getByRole("button").last().click();
    await expect(dialog).toBeHidden();
  };
  const enabled = dialog.getByRole("switch", { name: "Тариф включён", exact: true });
  await changeTariff("plus", () =>
    dialog.getByPlaceholder("standard", { exact: true }).fill("plus-2")
  );
  await changeTariff("family", async () => {
    await enabled.click();
    await dialog.getByRole("switch", { name: "Доступ по приватной ссылке" }).click();
  });
  await changeTariff("premium", () => enabled.click());

  await page.locator('[data-admin-section="appearance"]').click();
  const editor = await editTemplate(page, "Моя витрина");
  const plus = editor.locator('.cb-look[data-tariff="plus-2"]');
  await plus.locator(".cb-look-head").click();
  await expect(plus.getByRole("textbox", { name: /Метка в углу/ })).toHaveValue("P");
  await openStep(editor, "first_purchase");
  const tariffs = await openPart(editor, "tariffs");
  await tariffs.getByRole("button", { name: "Метка в углу", exact: true }).click();
  await openStep(editor, "template");
  const shown = editor
    .locator('.checkout-layout-preview .checkout-block[data-block="tariffs"] [role="radio"]')
    .filter({ hasText: "Plus" });
  await expect(shown.locator(".co-tariff-corner").first()).toHaveText("P");
  await expect(editor.locator('.cb-look[data-tariff="family"]')).toContainText("Только по ссылке");
  await expect(plus).not.toContainText("Только по ссылке");
  await expect(editor.locator('.cb-look[data-tariff="premium"]')).toHaveCount(0);

  await plus.locator(".cb-look-head").click();
  await plus.getByRole("textbox", { name: "Подпись тарифа «Plus» (RU)" }).fill("Хит");
  await expect(shown).toContainText("Хит");
  await saveEditor(editor);
  const saved = await storedLayout(page, "my-showcase");
  expect(saved?.tariffs["plus-2"]).toEqual({
    accent: "#5aa9ff",
    corner: "P",
    label: { ru: "Хит" },
  });
  expect(saved?.tariffs.plus).toBeUndefined();
  // A look of a tariff that is not sold now waits for it untouched.
  expect(saved?.tariffs.premium?.accent).toBe("#b18cff");
  expect(errors).toEqual([]);
});

test("payment settings open the editor of the template customers see", async ({ page }) => {
  await page.goto("/demo/runtime/admin/settings/payments/checkout");
  await expect(page.getByText("Описание подписки и вид способов оплаты")).toBeVisible();
  await page.getByRole("button", { name: "Открыть редактор" }).click();
  const editor = page.locator(".cb-editor-dialog");
  await expect(editor.getByRole("heading", { name: "Классический" })).toBeVisible();
  await expect(editor.locator('[data-section="description"]')).toBeVisible();
  await editor.getByRole("button", { name: "Назад к оформлению покупки" }).click();
  await expect(page.locator("[data-checkout-layouts]")).toBeInViewport();

  // Once: coming back to the section later opens nothing.
  await page.getByRole("button", { name: "Дашборд" }).click();
  await page.getByRole("button", { name: "Внешний вид" }).click();
  await expect(page.locator("[data-checkout-layouts] .cb-card")).toHaveCount(7);
  await expect(editor).toHaveCount(0);
});

test("the window is lit and split in two columns only where that works", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const preview = editor.locator(".cb-preview");
  const desktop = editor.locator('[data-section="desktop"]');
  const names = desktop.locator(".cb-option strong");
  const wideHint = editor.getByText("Две колонки показывают всё сразу");
  const light = segment(editor, "Фон окна", "Свет");

  await openStep(editor, "first_purchase");
  await openTab(editor, "Фон и постановка");
  await expect(light).toHaveAttribute("aria-pressed", "true");
  await expect(preview).toHaveAttribute("data-backdrop", "tariff");
  await openTab(editor, "Окно");
  await expect(wideHint).toHaveCount(0);
  await expect(names).toHaveText([
    "Шторка",
    "По центру",
    "Во весь экран",
    "Две колонки",
    "Рисунок и заказ",
  ]);
  await card(desktop, "wide").click();
  await expect(wideHint).toBeVisible();
  // The preview turns to the device the window was picked for.
  await expect(preview).toHaveAttribute("data-device", "desktop");
  await expect(preview).toHaveAttribute("data-window", "wide");

  // A top-up has no second column and no tariff to take the colour from.
  await openStep(editor, "balance_topup");
  await openTab(editor, "Окно");
  await expect(names).toHaveText(["Шторка", "По центру", "Во весь экран", "Рисунок и заказ"]);
  await expect(card(desktop, "center")).toHaveAttribute("aria-pressed", "true");
  await expect(preview).toHaveAttribute("data-window", "center");
  await openTab(editor, "Фон и постановка");
  await expect(editor.getByText("В цвет темы: тарифа на этом экране нет")).toBeVisible();

  // A gift without the light; the others keep repeating purchase.
  await openStep(editor, "gift");
  await openTab(editor, "Фон и постановка");
  await segment(editor, "Фон окна", "Нет").click();
  await expect(preview).toHaveAttribute("data-backdrop", "none");
  await openStep(editor, "renewal");
  await expect(preview).toHaveAttribute("data-backdrop", "tariff");
  await saveEditor(editor);
  const saved = await storedLayout(page, "my-showcase");
  expect([saved?.window?.desktop, saved?.backdrop]).toEqual(["wide", "tariff"]);
  expect(saved?.scenarios.gift?.window).toBeUndefined();
  expect(saved?.scenarios.gift?.backdrop).toBe("none");
  expect(saved?.scenarios.renewal).toBeUndefined();

  // Back to purchase in one step: the light is the tab of the background.
  await openStep(editor, "gift");
  await openTab(editor, "Фон и постановка");
  await editor.locator("[data-restore]").click();
  await expect(preview).toHaveAttribute("data-backdrop", "tariff");
  await expect(preview).toHaveAttribute("data-window", "wide");
  expect(errors).toEqual([]);
});

test("each part offers the views and options of its own screen", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Моя витрина");
  const option = (name: string) => editor.getByRole("switch", { name, exact: true });
  const figures = editor.getByRole("group", { name: "Лимиты", exact: true });
  const ribbon = option("Лента с бантом");
  const result = option("Показывать, что получится");
  const current = editor.getByRole("group", { name: "Ваш тариф", exact: true });
  const chips = editor.locator(".cb-part-body [data-fact]");

  await openStep(editor, "first_purchase");
  expect(await offeredViews(editor, "tariffs")).toEqual([
    "Карусель карточек",
    "Карточки сеткой",
    "Список",
    "Вкладки",
    "Плакат",
  ]);
  await expect(figures.locator('[aria-pressed="true"]')).toHaveText("Крупно");
  await expect(ribbon).toHaveCount(0);
  await expect(current).toHaveCount(0);
  await setView(editor, "tariffs", "list");
  await expect(figures).toHaveCount(0);
  await setView(editor, "tariffs", "grid");
  await expect(figures.locator('[aria-pressed="true"]')).toHaveText("Крупно");
  expect(await offeredViews(editor, "addons")).toEqual(["Ползунки", "Шаги «− 0 +»"]);
  expect(await offeredViews(editor, "header")).toContain("По центру");
  expect(await offeredViews(editor, "methods")).toContain("Плитки");
  expect(await offeredViews(editor, "summary")).toContain("Строка с итогом");
  // "Hidden" is not a look: a promo code out of the window is taken out in "Order".
  expect(await offeredViews(editor, "promo")).toEqual(["Поле", "Строкой в группе"]);
  // Words above a part are written in both languages at once; the header is a caption itself.
  const caption = editor.getByRole("textbox", { name: /^Подпись над блоком/ });
  await expect(caption).toHaveCount(2);
  await caption.first().fill("Есть код?");
  await expect(editor.locator('.cb-preview [data-block="promo"]')).toContainText("Есть код?");
  await openPart(editor, "header");
  await expect(caption).toHaveCount(0);

  // Renewal shows the customer's own tariff: the rest is about a card on sale.
  await openStep(editor, "renewal");
  const own = await openPart(editor, "tariffs");
  await expect(current.getByRole("button")).toHaveText(["Нет", "Строкой", "Карточкой", "Плакатом"]);
  await expect(current.locator('[aria-pressed="true"]')).toHaveText("Карточкой");
  await expect(chips).toHaveCount(0);
  await expect(own.locator(".cb-option")).toHaveCount(0);
  await expect(figures).toHaveCount(0);
  // The limits are on the tariff's card: a block of them is not seen.
  await openTab(editor, "Порядок");
  await editor.locator('[data-add="limits"]').click();
  const limits = editor.locator('[data-row][data-block="limits"]');
  await expect(limits).toContainText("Не видно: лимиты уже на карточке тарифа");
  await openPart(editor, "tariffs");
  await current.getByRole("button", { name: "Нет" }).click();
  await expect(editor.getByText("только если его тариф снят с продажи")).toBeVisible();
  await expect(figures.locator('[aria-pressed="true"]')).toHaveText("Крупно");
  await openTab(editor, "Порядок");
  await expect(limits).not.toContainText("Не видно");
  await expect(editor.locator('[data-row][data-block="tariffs"]')).toContainText(
    "Не видно, пока тариф покупателя продаётся"
  );
  await openPart(editor, "tariffs");
  await current.getByRole("button", { name: "Строкой" }).click();

  await openStep(editor, "tariff_change");
  expect(await offeredViews(editor, "tariffs")).toContain("Две карты");
  await expect(figures).toHaveCount(0);
  await expect(segment(editor, "Картинка", "Выступает")).toHaveAttribute("aria-pressed", "true");
  expect(await offeredViews(editor, "compare")).toContain("Что изменится");
  expect(await offeredViews(editor, "strategy")).toContain("Плитки");
  // Two cards are never skipped, so there is no such choice with them.
  const skip = option("Пропускать шаг без выбора");
  await openTab(editor, "Поведение");
  await expect(skip).toHaveCount(0);
  await setView(editor, "tariffs", "list");
  await openTab(editor, "Поведение");
  await expect(skip).toBeEnabled();
  await setView(editor, "tariffs", "pair");

  await openStep(editor, "addon");
  expect(await offeredViews(editor, "addons")).toEqual([
    "Список пакетов",
    "Шаги «− 0 +»",
    "Карточки",
    "Полоса",
  ]);
  await expect(result).toBeChecked();
  await result.click();

  // The blocks of one screen are required there: moved, never hidden.
  await openStep(editor, "balance_topup");
  expect(await offeredViews(editor, "amount")).toEqual(["Поле", "Крупно", "Полоса"]);
  await openTab(editor, "Порядок");
  await expect(editor.getByRole("button", { name: "Скрыть «Сумма»" })).toHaveCount(0);
  await openStep(editor, "gift");
  await expect(editor.getByRole("button", { name: "Скрыть «Получатель»" })).toHaveCount(0);
  await editor.getByRole("button", { name: "Опустить «Получатель»" }).click();
  expect(await offeredViews(editor, "delivery")).toEqual(["Строкой", "Плитками", "Полоса"]);
  await openPart(editor, "tariffs");
  // The ribbon takes the place of the caption.
  const label = editor.locator('.cb-part-body [data-fact="label"]');
  await expect(ribbon).toBeChecked();
  await expect(label).toHaveCount(0);
  await ribbon.click();
  await expect(label).toHaveAttribute("aria-pressed", "true");
  await setView(editor, "tariffs", "tabs");
  await expect(ribbon).toHaveCount(0);

  await saveEditor(editor);
  const saved = await storedLayout(page, "my-showcase");
  const block = (screen: string, type: string) =>
    saved?.scenarios[screen]?.blocks?.find((item) => item.type === type);
  expect(block("renewal", "tariffs")?.current).toBe("row");
  expect(saved?.blocks?.find((item) => item.type === "tariffs")?.current).toBe("card");
  expect(block("tariff_change", "tariffs")?.view).toBe("pair");
  expect(block("addon", "addons")?.result).toBeUndefined();
  expect(block("gift", "tariffs")?.ribbon).toBeUndefined();
  const gift = saved?.scenarios.gift?.blocks?.map((item) => item.type) || [];
  expect(gift.indexOf("delivery")).toBe(gift.indexOf("addons") + 1);
  expect(errors).toEqual([]);
});

test("a compact copy takes the showcase's pieces and keeps them through a file", async ({
  page,
}, testInfo) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const library = page.locator("[data-checkout-layouts]");
  let editor = await copyTemplate(page, "Компактный");
  await openStep(editor, "first_purchase");
  // The mix of the mockup: light, the best value period large, the total in a bar.
  await openTab(editor, "Фон и постановка");
  await segment(editor, "Фон окна", "Свет").click();
  await setView(editor, "summary", "bar");
  await setView(editor, "periods", "featured");
  await expect(editor.getByRole("combobox", { name: "Выгодный срок" })).toContainText(
    "Самый дешёвый за месяц"
  );
  await expect(editor.getByText("Этот срок показан крупно")).toBeVisible();
  const preview = editor.locator(".cb-preview");
  const view = (block: string) =>
    preview.locator(`.checkout-block[data-block="${block}"]`).getAttribute("data-view");
  const check = async () => {
    await expect(preview).toHaveAttribute("data-window", "sheet");
    await expect(preview).toHaveAttribute("data-backdrop", "tariff");
    await expect(preview).toHaveAttribute("data-tariffs", "tabs");
    expect(await view("periods")).toBe("featured");
    expect(await view("methods")).toBe("row");
    expect(await view("summary")).toBe("bar");
  };
  await check();
  // Renewal follows along with its current tariff; it takes the card from the showcase.
  await openStep(editor, "renewal");
  await expect(preview).toHaveAttribute("data-backdrop", "tariff");
  await editor.getByRole("button", { name: "Взять из шаблона" }).click();
  await card(page.locator(".cb-take-dialog"), "showcase").click();
  await openPart(editor, "tariffs");
  await expect(segment(editor, "Ваш тариф", "Карточкой")).toHaveAttribute("aria-pressed", "true");
  await saveEditor(editor);

  await page.reload();
  editor = await editTemplate(page, "Компактный — копия");
  await openStep(editor, "first_purchase");
  await check();
  const downloading = page.waitForEvent("download");
  await editor.getByRole("button", { name: "Экспорт JSON" }).click();
  const exported = JSON.parse(readFileSync(await (await downloading).path(), "utf-8"));
  await editor.getByRole("button", { name: BACK }).click();

  const file = testInfo.outputPath("mix.json");
  writeFileSync(file, JSON.stringify({ ...exported, name: { ru: "Смесь", en: "Mix" } }));
  await library.locator('input[type="file"]').setInputFiles(file);
  await expect(library.getByRole("status")).toHaveText("Шаблон «Смесь» загружен");
  editor = await editTemplate(page, "Смесь");
  await openStep(editor, "first_purchase");
  await check();
  await expect(state(editor)).toHaveText("");
  const stored = (await page.evaluate(
    (storage) => JSON.parse(localStorage.getItem(storage) || "{}"),
    STORAGE_KEY
  )) as StoredLayouts;
  const [mine, imported] = stored.items.slice(-2).map(({ layout }) => {
    const { key: _key, name: _name, ...look } = layout as StoredLayout & Record<string, unknown>;
    return look;
  });
  expect(imported).toEqual(mine);
  expect(mine.scenarios.renewal?.blocks?.find((block) => block.type === "tariffs")?.current).toBe(
    "card"
  );
  expect(errors).toEqual([]);
});

test("a template saved before the new blocks opens whole and unchanged", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  type Screen = { blocks?: { type: string }[] };
  await changeStored(page, (layout: { backdrop?: string; scenarios: Record<string, Screen> }) => {
    delete layout.backdrop;
    for (const screen of Object.values(layout.scenarios)) {
      screen.blocks = screen.blocks?.filter((block) => !/amount|delivery/.test(block.type));
    }
  });
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "balance_topup");
  await openTab(editor, "Порядок");
  expect(await order(editor)).toEqual(["header", "amount", "methods", "summary"]);
  await openStep(editor, "gift");
  expect((await order(editor)).slice(2, 5)).toEqual(["periods", "delivery", "addons"]);
  await expect(editor.locator(".cb-preview")).toHaveAttribute("data-backdrop", "none");
  await expect(state(editor)).toHaveText("");
  await setView(editor, "delivery", "tiles");
  await saveEditor(editor);
  const saved = await storedLayout(page, "my-showcase");
  expect(saved?.scenarios.gift?.blocks?.find((block) => block.type === "delivery")?.view).toBe(
    "tiles"
  );
  expect(errors).toEqual([]);
});

for (const [template, width] of [
  ["showcase", 390],
  ["showcase", 320],
  ["poster", 390],
  ["poster", 320],
] as const) {
  test(`every tab of ${template} fits a ${width} px phone and a finger`, async ({ page }) => {
    const errors = watchErrors(page);
    await page.setViewportSize({ width, height: 844 });
    await page.goto(url);
    if (template === "poster") {
      await copyTemplate(page, "Афиша");
    }
    const editor =
      template === "poster"
        ? page.locator(".cb-editor-dialog")
        : await editTemplate(page, "Моя витрина");
    await expect(editor.locator(".cb-editor")).toBeVisible();
    // Nothing is cut off or wider than the screen, and every control takes a finger.
    const problems = () =>
      editor.evaluate((root) => {
        const found: string[] = [];
        const middle = root.querySelector<HTMLElement>(".cb-editor-middle")!;
        if (middle.scrollWidth > middle.clientWidth) found.push("the settings scroll sideways");
        const edge = root.getBoundingClientRect().right;
        const seen = (node: HTMLElement) =>
          node.getClientRects().length > 0 && !node.closest("[aria-hidden='true'], .cb-rail");
        for (const node of root.querySelectorAll<HTMLElement>(
          ".cb-segment, .cb-row-name strong, .cb-order-name strong, .admin-select-value, " +
            ".cb-option strong, .cb-tabs-trigger, .cb-steps-labels button, .admin-btn"
        )) {
          const box = node.getBoundingClientRect();
          if (node.scrollWidth > node.clientWidth + 1 || box.right > edge + 1)
            found.push(`cut: ${node.textContent?.trim()}`);
        }
        for (const node of root.querySelectorAll<HTMLElement>(
          ".cb-editor-head button, .cb-editor-middle button, .cb-editor-middle input, textarea"
        )) {
          // The switch takes a finger around it; a hidden file field takes none.
          if (!seen(node) || node.matches(".admin-switch-root, [type='file']")) continue;
          const { width: w, height: h } = node.getBoundingClientRect();
          if (h < 43.5 || w < 43.5)
            found.push(
              `small: ${node.className} ${node.textContent?.trim()} ${Math.round(w)}×${Math.round(h)}`
            );
        }
        return [...new Set(found)];
      });
    expect(await problems(), "template").toEqual([]);
    await openMedia(editor.locator(".cb-look").first(), "pictures");
    await expect(mediaWindow(page).locator(".cb-picture-choice").first()).toBeVisible();
    await closeMedia(page);
    expect(await problems(), "the set of pictures").toEqual([]);
    for (const [step, block] of [
      ["first_purchase", "tariffs"],
      ["first_purchase", "periods"],
      ["renewal", "tariffs"],
      ["tariff_change", "tariffs"],
      ["addon", "addons"],
      ["balance_topup", "amount"],
      ["gift", "tariffs"],
    ]) {
      await openStep(editor, step);
      for (const tab of ["Окно", "Порядок", "Поведение"] as const) {
        await openTab(editor, tab);
        expect(await problems(), `${step}: ${tab}`).toEqual([]);
      }
      await openPart(editor, block);
      expect(await problems(), `${step}: ${block}`).toEqual([]);
    }
    expect(errors).toEqual([]);
  });
}
