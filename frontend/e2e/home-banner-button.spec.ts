import { expect, test } from "@playwright/test";

test("a banner button opens checkout with its promo code applied", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/demo/runtime/admin/appearance");
  await page.getByRole("button", { name: "Создать баннер" }).first().click();
  const editor = page.getByRole("dialog").last();

  // The template fills the texts and the button label and picks the action.
  await editor.getByRole("combobox", { name: "Шаблон" }).click();
  await page.getByRole("option", { name: "Код активации для подписки" }).click();
  await expect(editor.getByRole("combobox", { name: "Действие" })).toContainText(
    "Оплата с кодом активации"
  );
  await expect(editor.getByRole("textbox", { name: "Текст кнопки" })).toHaveValue("Применить");
  await editor.getByRole("tab", { name: /Английский/ }).click();
  await expect(editor.getByRole("textbox", { name: "Текст кнопки" })).toHaveValue("Apply");
  await editor.getByRole("tab", { name: /Русский/ }).click();

  // A label is required in every language that has a title.
  await editor.getByRole("textbox", { name: "Текст кнопки" }).fill("");
  const codeField = editor.getByRole("combobox", { name: "Код активации" });
  await codeField.fill("Welcome7");
  await editor.getByText("Показывать в кабинете").click();
  await editor.getByRole("button", { name: "Сохранить" }).click();
  await expect(editor.getByRole("alert")).toContainText("Введите текст кнопки");
  await expect(codeField).toHaveValue("Welcome7");
  await editor.getByRole("textbox", { name: "Текст кнопки" }).fill("Применить");
  await editor.getByRole("button", { name: "Сохранить" }).click();
  await expect(editor).toBeHidden();
  await expect(page.getByText("с кнопкой").first()).toBeVisible();

  await page.goto("/demo/runtime/home");
  const banner = page
    .locator("article.announcement")
    .filter({ hasText: "Код активации для подписки" });
  await expect(banner).toBeVisible();
  const button = banner.getByRole("button", { name: "Применить" });
  await expect(button).toBeVisible();
  // The banner keeps its dismiss control; the button sits under the text.
  await expect(banner.getByRole("button", { name: "Скрыть" })).toBeVisible();
  await button.click();
  const promo = page.getByPlaceholder("Введите промокод");
  await expect(promo).toHaveValue("WELCOME7");
  expect(errors).toEqual([]);
});
