import { test, expect, type Locator, type Page } from "@playwright/test";

// What the theme editor shows is what the theme draws, and two steps there and back leave
// the theme as it was: found by random sequences of an owner's steps.
const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

async function create(page: Page, base: string) {
  await page.goto(url);
  await page.locator(".appearance-library [data-theme-create]").click();
  const dialog = page.locator(".theme-create-dialog");
  await dialog.locator(`.cb-option[data-value="${base}"]`).click();
  await dialog.locator("[data-theme-name]").fill("Mine");
  await dialog.locator("[data-create]").click();
  await expect(page.locator(".cb-editor")).toBeVisible();
}
async function section(page: Page, step: string) {
  await page.locator(`.cb-rail-item[data-step="${step}"]`).click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", step);
}
const differs = (page: Page) => page.locator("[data-differs]");
const undo = (page: Page) => page.locator("[data-section-undo]");
const option = (page: Page, group: string, value: string) =>
  page.locator(`[data-section="${group}"] .cb-option[data-value="${value}"]`);
const slider = (page: Page, group: string, name: string | RegExp) =>
  page.locator(`[data-section="${group}"]`).getByRole("slider", { name });
const press = async (control: Locator, ...keys: string[]) => {
  await control.focus();
  for (const key of keys) await control.page().keyboard.press(key);
};
const frame = (page: Page) => page.frameLocator(".theme-preview-frame");
const token = (page: Page, name: string) =>
  frame(page)
    .locator(".app-shell")
    .evaluate((node, name) => getComputedStyle(node).getPropertyValue(name).trim(), name);

test.describe("the theme editor", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("a step there and back leaves no difference", async ({ page }) => {
    await create(page, "dark");
    const accent = await token(page, "--accent");
    await section(page, "colors");
    const ocean = option(page, "palette", "ocean");
    await ocean.scrollIntoViewIfNeeded();
    const position = () => ocean.evaluate((node) => Math.round(node.getBoundingClientRect().top));
    const before = await position();
    await ocean.click();
    await expect(differs(page)).toHaveCount(1);
    await expect(differs(page)).toBeInViewport();
    expect(await position()).toBe(before);
    await option(page, "palette", "own").click();
    await expect(differs(page)).toHaveCount(0);
    expect(await position()).toBe(before);
    await expect.poll(() => token(page, "--accent")).toBe(accent);
    // The colours only one palette names do not stay under the next one.
    await option(page, "palette", "paper").click();
    await option(page, "palette", "ocean").click();
    await expect(page.locator('[data-token="accent_contrast"] input').first()).not.toHaveValue(
      "#04080c"
    );
    await option(page, "palette", "own").click();
    await expect(differs(page)).toHaveCount(0);

    await section(page, "shape");
    await press(slider(page, "radius", "Плитки выбора, px"), "ArrowRight", "ArrowLeft");
    await expect(differs(page)).toHaveCount(0);
    await section(page, "buttons");
    await option(page, "button-fill", "outline").click();
    await option(page, "button-fill", "gradient").click();
    await expect(differs(page)).toHaveCount(0);
    await section(page, "progress");
    await press(slider(page, "progress-form", /заканчивается/), "ArrowRight", "ArrowLeft");
    await expect(differs(page)).toHaveCount(0);

    await section(page, "nav");
    const row = page.locator('[data-section="nav-items"] .cb-blocks-row[data-block="devices"]');
    await row.locator('[data-move="down"]').click();
    await expect(differs(page)).toHaveCount(1);
    await row.locator('[data-move="up"]').click();
    await expect(differs(page)).toHaveCount(0);
    // The menu of a computer is a choice: no list of blocks went with it.
    await option(page, "nav-desktop", "topbar").click();
    await option(page, "nav-desktop", "column").click();
    await expect(differs(page)).toHaveCount(0);
    await expect(undo(page)).toHaveCount(0);
  });

  test("the sliders stand where Windows 95 draws", async ({ page }) => {
    await create(page, "windows95");
    const card = frame(page).locator('[data-part="home.subscription"]').first();
    await section(page, "shape");
    for (const role of ["Карточки и окна, px", "Плитки выбора, px"])
      await expect(slider(page, "radius", role)).toHaveAttribute("aria-valuetext", "0");
    await expect(slider(page, "border", "Толщина, px")).toHaveAttribute("aria-valuetext", "2");
    // 8 px, the core's own, is a choice here like any other.
    await expect(card).toHaveCSS("border-top-left-radius", "0px");
    await press(slider(page, "radius", "Карточки и окна, px"), "ArrowRight", "ArrowRight");
    await expect(card).toHaveCSS("border-top-left-radius", "8px");
    // «Round» is the last stop there too, written out: the section goes on working.
    await press(slider(page, "radius", "Метки и полосы"), "End");
    await expect(slider(page, "radius", "Метки и полосы")).toHaveAttribute(
      "aria-valuetext",
      "Круглые"
    );
    await expect(frame(page).locator('[data-part="progress"]').first()).toHaveCSS(
      "border-top-left-radius",
      "999px"
    );
    // The tiles without corners of their own take those of the fields.
    await press(slider(page, "radius", "Поля и переключатели, px"), "End");
    await expect(slider(page, "radius", "Плитки выбора, px")).toHaveAttribute(
      "aria-valuetext",
      "32"
    );
    await section(page, "buttons");
    await expect(slider(page, "button-form", "Высота, px")).toHaveAttribute("aria-valuetext", "34");
    await section(page, "progress");
    await expect(slider(page, "progress-form", "Толщина, px")).toHaveAttribute(
      "aria-valuetext",
      "14"
    );
  });

  test("a palette over Windows 95 is written over in the colour that reads on it", async ({
    page,
  }) => {
    await create(page, "windows95");
    await section(page, "colors");
    const shown = page.locator('[data-token="accent_contrast"] input').first();
    await expect(shown).toHaveValue(/^#fff/i);
    for (const palette of ["ocean", "rose"]) {
      await option(page, "palette", palette).click();
      await expect.poll(() => token(page, "--accent-contrast")).toBe("#03100a");
      await expect(shown).toHaveValue(/^#03100a/i);
    }
    // The open tab of «Support» is painted with the accent.
    await section(page, "support");
    await expect(
      frame(page).locator('.support-status-tabs-trigger[data-state="active"]')
    ).toHaveCSS("color", "rgb(3, 16, 10)");
    await section(page, "colors");
    // The base's white stays a choice there, after another colour of the owner's as well.
    await page.locator('[data-token="accent_contrast"] .ui-color-trigger').click();
    const typed = page.locator(".ui-color-hex input");
    for (const ink of ["#f0f0f0", "#ffffff"]) {
      await typed.fill(ink);
      await typed.press("Enter");
      await expect.poll(() => token(page, "--accent-contrast")).toBe(ink);
    }
  });

  test("the slider of the shade goes on listening after the sample window opens", async ({
    page,
  }) => {
    await create(page, "dark");
    await section(page, "dialogs");
    const shade = slider(page, "dialogs-shade", "Затемнение");
    await press(shade, "Home");
    await expect(frame(page).getByRole("dialog")).toBeVisible();
    await expect(shade).toBeFocused();
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await expect(shade).toHaveAttribute("aria-valuetext", "8 %");
  });
});
