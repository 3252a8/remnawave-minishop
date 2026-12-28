import { readFileSync } from "node:fs";
import { test, expect, type Locator, type Page } from "@playwright/test";
import { strToU8, zipSync } from "fflate";

// The editor for an author's work: «Check» of the own CSS, one section taken from another
// theme, the colours the editor did not have, and the owner's old colours over a theme that
// got settings.
const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";
const SAMPLE = JSON.parse(
  readFileSync("src/lib/webapp/mockApi/themeCssCheck.generated.json", "utf-8")
) as { css: string };

const shell = (page: Page) => page.frameLocator(".theme-preview-frame").locator(".app-shell");
const variable = (node: Locator, name: string) =>
  node.evaluate((el, key) => getComputedStyle(el).getPropertyValue(key).trim(), name);

async function create(page: Page, base: string) {
  await page.goto(url);
  await page.locator(".appearance-library [data-theme-create]").click();
  const dialog = page.locator(".theme-create-dialog");
  await dialog.locator(`.cb-option[data-value="${base}"]`).click();
  await dialog.locator("[data-theme-name]").fill("Mine");
  await dialog.locator("[data-create]").click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-theme-editor", "mine");
}
async function section(page: Page, step: string) {
  await page.locator(`.cb-rail-item[data-step="${step}"]`).click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", step);
}
async function take(page: Page, from: string) {
  await page.locator("[data-take]").click();
  await page.locator(`.cb-take-dialog .cb-option[data-value="${from}"]`).click();
  await expect(page.locator(".cb-take-dialog")).toBeHidden();
}

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
]) {
  test(`«Check» names what to mend by its line ${viewport.width}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await create(page, "dark");
    await section(page, "css");
    const card = page.locator('[data-section="css"]');
    const text = card.locator("textarea");
    await expect(card.locator("[data-css-check]")).toBeDisabled();
    await text.fill(SAMPLE.css);
    await card.locator("[data-css-check]").click();
    const issues = card.locator("[data-css-issues] li");
    await expect(issues).toHaveCount(4);
    await expect(card.locator("[data-css-result]")).toHaveText("4 замечания");
    // What does nothing goes first; the advice after it.
    await expect(issues.nth(0)).toContainText("Похоже, нужно");
    await expect(issues.nth(0)).toHaveClass(/is-error/);
    await expect(issues.nth(2)).not.toHaveClass(/is-error/);
    await issues.nth(0).getByRole("button").click();
    const selected = () =>
      text.evaluate((el: HTMLTextAreaElement) =>
        el.value.slice(el.selectionStart, el.selectionEnd)
      );
    expect(await selected()).toBe('[data-part="home.subscripton"] {');
    await expect(text).toBeFocused();
    await text.fill("a {}");
    await expect(card.locator("[data-css-result]")).toContainText("Текст изменён");
    expect(await card.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  });
}

for (const [base, scheme] of ["dark", "windows95", "ascii"].flatMap((key) => [
  [key, "dark"],
  [key, "light"],
]))
  test(`every sample of «Colours» is the colour the cabinet draws: ${base}, ${scheme}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await create(page, base);
    await section(page, "colors");
    const name = scheme === "dark" ? "Тёмная" : "Светлая";
    await page
      .locator('[data-section="scheme"]')
      .getByRole("button", { name, exact: true })
      .click();
    await expect(shell(page)).toHaveClass(new RegExp(`theme-${scheme}`));
    // Nothing is touched: the samples as they stand after opening. Borders are rgba(), the
    // grounds of messages color-mix(): both were black.
    const wrong = async () => {
      const samples = await page
        .locator('[data-section^="colors-"]:not([data-section="colors-admin"]) [data-token]')
        .evaluateAll((rows) =>
          rows.map((row) => [
            row.getAttribute("data-token")!,
            row.querySelector("input")!.value.toLowerCase(),
          ])
        );
      expect(samples.length).toBeGreaterThan(30);
      const drawn = await shell(page).evaluate((el, names) => {
        const probe = el.appendChild(document.createElement("span"));
        const canvas = document.createElement("canvas").getContext("2d", {
          willReadFrequently: true,
        })!;
        const read = (color: string) => {
          canvas.clearRect(0, 0, 1, 1);
          canvas.fillStyle = color;
          canvas.fillRect(0, 0, 1, 1);
          return [...canvas.getImageData(0, 0, 1, 1).data];
        };
        const out = names.map(([token, sample]) => {
          probe.style.color = `var(--${token.replaceAll("_", "-")})`;
          return { token, sample, want: read(getComputedStyle(probe).color), got: read(sample) };
        });
        probe.remove();
        return out;
      }, samples);
      // A pixel of a faint colour keeps few levels: its channels are compared by what shows.
      return drawn
        .filter(({ want, got }) =>
          want.some((value, at) => {
            const share = at === 3 ? 1 : want[3] / 255;
            return Math.abs(value - got[at]) * share > 2;
          })
        )
        .map(({ token, sample, want }) => `${token}: ${sample} for ${want.join(" ")}`);
    };
    await expect.poll(wrong).toEqual([]);
    if (base !== "dark" || scheme !== "light") return;
    // An accent chosen for the dark scheme alone is drawn in the light one too, and shown.
    const schemes = page.locator('[data-section="scheme"]');
    await schemes.getByRole("button", { name: "Тёмная", exact: true }).click();
    await page.locator('.cb-option[data-value="ocean"]').click();
    await schemes.getByRole("button", { name: "Светлая", exact: true }).click();
    await expect(shell(page)).toHaveClass(/theme-light/);
    await expect.poll(wrong).toEqual([]);
  });

test("one section is taken from another theme", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await create(page, "dark");
  await section(page, "nav");
  await page.locator('.cb-option[data-value="bar"]').first().click();
  await expect(shell(page)).toHaveAttribute("data-nav", "bar");

  // The colours of a theme with another base, both schemes; the menu stays.
  await section(page, "colors");
  await take(page, "windows95");
  await expect(page.locator(".cb-editor-state")).toBeVisible();
  await expect.poll(() => variable(shell(page), "--panel")).toBe("#2d2d2d");
  await expect(shell(page)).toHaveAttribute("data-nav", "bar");
  // The menu of the other theme is the core's.
  await section(page, "nav");
  await take(page, "ascii");
  await expect(shell(page)).not.toHaveAttribute("data-nav", /./);
  expect(await variable(shell(page), "--panel")).toBe("#2d2d2d");
});

test("the admin's colours, the separator and the shadows of windows", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await create(page, "dark");
  await section(page, "colors");
  const admin = page.locator('[data-section="colors-admin"]');
  await expect(admin.locator(".cb-row")).toHaveCount(11);
  await section(page, "type");
  await page.locator('[data-section="type-separator"] button').filter({ hasText: "|" }).click();
  await expect.poll(() => variable(shell(page), "--separator")).toBe('"|"');
  await section(page, "shape");
  await page
    .locator('[data-section="floating-shadows"] .cb-row')
    .first()
    .getByRole("button", { name: "Резкая" })
    .click();
  await expect.poll(() => variable(shell(page), "--shadow-strong")).toContain("4px 4px 0");
  // A section is taken back with its own values only.
  await page.locator("[data-restore]").click();
  await expect.poll(() => variable(shell(page), "--shadow-strong")).not.toContain("4px 4px 0");
  await expect.poll(() => variable(shell(page), "--separator")).toBe('"|"');
});

test("colours set before a theme got settings are dropped from its card", async ({ page }) => {
  await page.goto(url);
  const descriptor = {
    key: "reef",
    names: { ru: "Риф" },
    tokens: { color_scheme: "dark", radius: "12px" },
    variants: { dark: { bg: "#101820" } },
  };
  const upload = async (version: string, more: Record<string, string>) => {
    const files = {
      "reef/theme.json": JSON.stringify(descriptor),
      "reef/theme-package.json": JSON.stringify({ version }),
      ...more,
    };
    const zip = zipSync(
      Object.fromEntries(Object.entries(files).map(([name, text]) => [name, strToU8(text)]))
    );
    await page
      .locator(".appearance-library")
      .getByRole("button", { name: "Добавить темы", exact: true })
      .click();
    const dialog = page.locator(".appearance-import-dialog");
    await dialog.locator('input[type="file"]').setInputFiles({
      name: "reef.zip",
      mimeType: "application/zip",
      buffer: Buffer.from(zip),
    });
    if (version !== "1.0.0") {
      await dialog.getByLabel("Если тема уже установлена").click();
      await page.getByRole("option", { name: "Обновить, сохранив мои настройки" }).click();
    }
    await dialog.getByRole("button", { name: /^Установить/ }).click();
    await expect(dialog).toBeHidden();
  };
  await upload("1.0.0", {});
  const card = page.locator('[data-theme-key="reef"]');
  await card.locator("[data-theme-look-open]").click();
  await page.locator('[data-theme-look] [data-step="type"]').click();
  await page.locator('[data-section="look-shape"]').getByRole("slider").first().focus();
  await page.keyboard.press("End");
  await page.locator(".cb-editor-dialog [data-save]").click();
  await expect(page.locator(".cb-editor-state")).toHaveText("Сохранено");
  await page.locator("[data-editor-back]").click();
  const menu = card.getByRole("button", { name: /^Ещё о теме/ });
  await menu.click();
  await expect(page.locator("[data-theme-look-reset]")).toHaveCount(0);
  await page.keyboard.press("Escape");

  await upload("2.0.0", { "reef/builder.json": JSON.stringify({ based_on: "dark" }) });
  await menu.click();
  await page.locator("[data-theme-look-reset]").click();
  const confirm = page.getByRole("dialog", { name: "Сбросить свои цвета и логотип" });
  await expect(confirm).toContainText("Риф");
  await confirm.getByRole("button", { name: "Сбросить", exact: true }).click();
  await expect(confirm).toBeHidden();
  await menu.click();
  await expect(page.locator("[data-theme-look-reset]")).toHaveCount(0);
});
