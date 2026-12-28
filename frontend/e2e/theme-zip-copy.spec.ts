import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { strToU8, zipSync } from "fflate";

// A theme installed from a ZIP with the editor's settings (builder.json) is customized
// as a copy: the original stays as it is and keeps its updates.
const library = "/demo/runtime/app/?screen=admin&admin_section=appearance";

function neonZip(): Buffer {
  const settings = {
    schema_version: 1,
    theme_api: 2,
    based_on: "dark",
    name: "Neon",
    custom_css: true,
    style: { density: "compact" },
  };
  return Buffer.from(
    zipSync({
      "neon/theme.json": strToU8(
        JSON.stringify({
          key: "neon",
          names: { ru: "Neon", en: "Neon" },
          enabled: true,
          css_file: "style.css",
        })
      ),
      "neon/builder.json": strToU8(JSON.stringify(settings)),
      "neon/style.css": strToU8(
        ".app-shell { outline: 3px solid rgb(255, 0, 170); --neon-mark: url(icons/dot.svg); }"
      ),
      "neon/icons/dot.svg": strToU8(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 2"><circle cx="1" cy="1" r="1"/></svg>'
      ),
      "neon/theme-package.json": strToU8(
        JSON.stringify({ schema_version: 2, version: "1.0.0", compatibility: { theme_api: 2 } })
      ),
    })
  );
}

async function installNeon(page: Page) {
  await page.goto(library);
  const panel = page.locator(".appearance-library");
  await panel.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "neon.zip",
    mimeType: "application/zip",
    buffer: neonZip(),
  });
  await expect(dialog.locator(".import-candidate")).toHaveCount(1);
  await dialog.getByRole("button", { name: /Установить/ }).click();
  await expect(dialog).toBeHidden();
}

test("a ZIP with settings is customized as a copy, the original stays", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await installNeon(page);

  const original = page.locator('[data-theme-key="neon"]');
  await expect(original).toContainText("ZIP · neon.zip");
  await original.getByRole("button", { name: "Настроить копию темы «Neon»" }).click();

  const editor = page.locator(".cb-editor");
  await expect(editor).toBeVisible();
  const copy = await editor.getAttribute("data-theme-editor");
  expect(copy).not.toBe("neon");
  await expect(page.locator(".cb-editor-dialog, .cb-editor").first()).toContainText(
    "Моя версия «Neon»"
  );
  await page.keyboard.press("Escape");
  await expect(page.locator(`[data-theme-key="${copy}"]`)).toContainText(
    "Копия темы «Neon» в редакторе"
  );
  // The original keeps its source and offers a copy again.
  await expect(original).toContainText("ZIP · neon.zip");
  await expect(original.locator("[data-theme-copy]")).toHaveCount(1);
});

// An author's package: a short theme.json, rules under the theme's key, a script.
function authorZip(): Buffer {
  const json = (value: unknown) => strToU8(JSON.stringify(value));
  return Buffer.from(
    zipSync({
      "aurora/theme.json": json({
        key: "aurora",
        names: { ru: "Аврора", en: "Aurora" },
        css_file: "aurora.css",
      }),
      "aurora/builder.json": json({
        based_on: "dark",
        name: "Аврора",
        custom_css: true,
        style: { variants: { dark: { tokens: { bg: "#102030" } } } },
        screens: { cabinet: { nav: { phone: { format: "seg" } } } },
      }),
      "aurora/aurora.css": strToU8(
        '.theme-key-aurora [data-part="home.subscription"] { outline: 3px solid rgb(0, 200, 255); }'
      ),
      "aurora/effects/main.js": strToU8("export const mount = () => ({ dispose() {} });"),
      "aurora/theme-package.json": json({
        schema_version: 2,
        version: "1.4.0",
        author: { name: "Author" },
        license: "MIT",
        compatibility: { theme_api: 2 },
        effects: {
          api_version: 1,
          runtime: "trusted-dom",
          entry: "effects/main.js",
          targets: ["shell.background"],
        },
      }),
    })
  );
}

test("an author's theme shows its settings, and its copy keeps the CSS under a new key", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(library);
  await page
    .locator(".appearance-library")
    .getByRole("button", { name: "Добавить темы", exact: true })
    .click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "aurora.zip",
    mimeType: "application/zip",
    buffer: authorZip(),
  });
  await dialog.getByRole("button", { name: /Установить/ }).click();
  await expect(dialog).toBeHidden();
  const card = page.locator('[data-theme-key="aurora"]');

  const [preview] = await Promise.all([
    page.context().waitForEvent("page"),
    card.getByRole("button", { name: /^Посмотреть/ }).click(),
  ]);
  await preview.waitForLoadState();
  const shell = preview.locator(".app-shell");
  await expect(shell).toHaveAttribute("data-nav", "seg");
  await expect
    .poll(() => shell.evaluate((node) => getComputedStyle(node).getPropertyValue("--bg").trim()))
    .toBe("#102030");
  await preview.close();

  await card.getByRole("button", { name: "Настроить копию темы «Аврора»" }).click();
  const editor = page.locator(".cb-editor");
  // The key is the name in Latin, and the owner sees it.
  await expect(editor).toHaveAttribute("data-theme-editor", "moya-versiya-avrora");
  await expect(page.locator("[data-theme-key-line]")).toContainText("moya-versiya-avrora");
  // The script came along, switched off, and the window says so.
  await expect(page.locator('[data-section="script"]')).toHaveAttribute("data-script", "off");
  await expect(page.locator('[data-section="script"]')).toContainText("скопирован, но выключен");
  const drawn = page
    .frameLocator(".theme-preview-frame")
    .locator('[data-part="home.subscription"]');
  await expect(drawn).toHaveCSS("outline-color", "rgb(0, 200, 255)");

  await page.locator('.cb-rail-item[data-step="css"]').click();
  await expect(page.locator("[data-contract-link]")).toHaveAttribute("href", /theme-contract/);
  expect(await page.locator("textarea.theme-css").first().inputValue()).toContain(
    ".theme-key-moya-versiya-avrora "
  );
  await page.keyboard.press("Escape");
  const copy = page.locator('[data-theme-key="moya-versiya-avrora"]');
  await expect(copy).toContainText("1.4.0");
  await expect(copy.getByRole("button", { name: "JavaScript выключен" })).toBeVisible();
});

test("the demo draws an installed theme with its own style sheet", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await installNeon(page);
  const card = page.locator('[data-theme-key="neon"]');
  await card.getByRole("button", { name: "Активировать" }).click();
  await expect(card.getByRole("button", { name: "Выбрана" })).toBeVisible();
  // Into the cabinet without a reload: the demo keeps the library until then.
  await page.getByRole("button", { name: "Кабинет пользователя" }).click();
  const shell = page.locator(".app-shell");
  await expect(shell).toBeVisible();
  await expect
    .poll(() => shell.evaluate((node) => getComputedStyle(node).outlineColor))
    .toBe("rgb(255, 0, 170)");
  const sheet = page.locator('link[rel="stylesheet"][href^="blob:"]');
  await expect(sheet).toHaveCount(1);
});

test("the preview tab of an installed ZIP draws its sheet after the admin page is gone", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await installNeon(page);
  const card = page.locator('[data-theme-key="neon"]');
  // «Посмотреть» opens the cabinet in a tab of its own: the admin document that installed
  // the theme is not there to serve the sheet, and here it is closed altogether.
  const [preview] = await Promise.all([
    page.context().waitForEvent("page"),
    card.getByRole("button", { name: /^Посмотреть/ }).click(),
  ]);
  await preview.waitForLoadState();
  expect(new URL(preview.url()).searchParams.get("theme_preview")).toBe("neon");
  await page.close();
  await preview.reload();
  const shell = preview.locator(".app-shell");
  await expect(shell).toBeVisible();
  await expect
    .poll(() => shell.evaluate((node) => getComputedStyle(node).outlineColor))
    .toBe("rgb(255, 0, 170)");
  // A relative url() of the sheet points at the package's own file.
  const mark = await shell.evaluate((node) =>
    getComputedStyle(node).getPropertyValue("--neon-mark")
  );
  expect(mark).toContain("data:image/svg+xml");
  // The address is made by the preview's own document and answers there.
  const href = await preview.locator('link[rel="stylesheet"][href^="blob:"]').getAttribute("href");
  expect(href).toBeTruthy();
  const text = await preview.evaluate(async (url) => (await fetch(url)).text(), href || "");
  expect(text).toContain("@layer theme.custom");
});

// The starter of the repository: its own font by the role of headings, a description.
const STARTER = "../examples/themes/starter/";
function starterZip(): Buffer {
  const files = [
    "theme.json",
    "theme-package.json",
    "builder.json",
    "style.css",
    "fonts/Spectral.woff2",
    "fonts/LICENSE.md",
    "LICENSE",
  ];
  return Buffer.from(
    zipSync(
      Object.fromEntries(
        files.map((name) => [`starter/${name}`, new Uint8Array(readFileSync(STARTER + name))])
      )
    )
  );
}

test("the editor's preview has the files of the theme's CSS, the copy its description", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(library);
  const panel = page.locator(".appearance-library");
  await panel.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "starter.zip",
    mimeType: "application/zip",
    buffer: starterZip(),
  });
  await dialog.getByRole("button", { name: /Установить/ }).click();
  await expect(dialog).toBeHidden();

  const lost: string[] = [];
  page.on("response", (answer) => {
    if (answer.status() === 404) lost.push(answer.url());
  });
  await page.locator('[data-theme-key="starter"] [data-theme-copy]').click();
  const editor = page.locator(".cb-editor");
  await expect(editor).toBeVisible();
  const key = await editor.getAttribute("data-theme-editor");

  // The name of the shop and, by the role, the headings; the font comes from the package.
  const shell = page.frameLocator(".theme-preview-frame").locator(".app-shell");
  await expect(shell.locator("h1").first()).toHaveCSS("font-family", /Starter Serif/);
  await expect
    .poll(() =>
      shell.evaluate((node) => {
        const heading = node.appendChild(document.createElement("h2"));
        const family = getComputedStyle(heading).fontFamily;
        heading.remove();
        return family;
      })
    )
    .toContain("Starter Serif");
  await expect
    .poll(() =>
      shell.evaluate(() =>
        [...document.fonts].filter((font) => /Starter/.test(font.family)).map((font) => font.status)
      )
    )
    .toEqual(["loaded"]);
  expect(lost.filter((url) => /Spectral/.test(url))).toEqual([]);

  // The description of the package is in the field, and opening it changes nothing.
  const about = page.locator('[data-section="description"] textarea');
  await page.locator('.cb-rail-item[data-step="about"]').click();
  await expect(about).toHaveValue(/^Заготовка своей темы/);
  const save = page.getByRole("button", { name: "Сохранить", exact: true }).first();
  await expect(save).toBeDisabled();
  // Emptied, it stays empty.
  await about.fill("");
  await save.click();
  await expect(save).toBeDisabled();
  await expect(about).toHaveValue("");
  await page.keyboard.press("Escape");
  await page
    .locator(`[data-theme-key="${key}"]`)
    .getByRole("button", { name: /^Настроить/ })
    .click();
  await page.locator('.cb-rail-item[data-step="about"]').click();
  await expect(about).toHaveValue("");
});
