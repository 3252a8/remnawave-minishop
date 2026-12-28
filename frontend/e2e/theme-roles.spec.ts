import { expect, test, type Page } from "@playwright/test";
import { strToU8, zipSync } from "fflate";

// One sheet, two contracts. A theme of the older format changes the colours and the corners
// of a window alone and names variables of its own as the roles are named: the core reads
// what it always read. The same sheet of contract 2 gives the roles.
const SHEET = `
:root, .app-shell { --radius: 9px; --radius-control: 3px; --font-display: "Probe Serif", serif; }
.dialog { --panel: rgb(10, 20, 30); --bg: rgb(10, 20, 30); --radius: 14px; }
`;

function zip(api: 1 | 2): Buffer {
  const json = (value: unknown) => strToU8(JSON.stringify(value));
  return Buffer.from(
    zipSync({
      "probe/theme.json": json({
        key: "probe",
        names: { ru: "Проба", en: "Probe" },
        css_file: "style.css",
        tokens: { bg: "#101820", panel: "#182430", radius: "9px" },
      }),
      "probe/style.css": strToU8(SHEET),
      "probe/theme-package.json": json({
        schema_version: 1,
        version: "1.0.0",
        compatibility: { theme_api: api },
      }),
    })
  );
}

/** The cabinet's «Devices» in the theme, with the window of a device's name open. */
async function devices(page: Page, api: 1 | 2): Promise<Page> {
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  const panel = page.locator(".appearance-library");
  await panel.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog
    .locator('input[type="file"]')
    .setInputFiles({ name: "probe.zip", mimeType: "application/zip", buffer: zip(api) });
  await dialog.getByRole("button", { name: /Установить/ }).click();
  await expect(dialog).toBeHidden();
  const [cabinet] = await Promise.all([
    page.context().waitForEvent("page"),
    page
      .locator('[data-theme-key="probe"]')
      .getByRole("button", { name: /^Посмотреть/ })
      .click(),
  ]);
  await cabinet.goto("/demo/runtime/devices?mock=devices&theme_preview=probe");
  await expect(cabinet.locator(".app-shell")).toHaveCSS("--radius-control", "3px");
  return cabinet;
}

for (const api of [1, 2] as const) {
  test(`a window changed by a theme of contract ${api}`, async ({ page }) => {
    const cabinet = await devices(page, api);
    const [button, serif] = api === 1 ? ["9px", false] : ["3px", true];
    await expect(cabinet.locator(".app-shell .btn").first()).toHaveCSS("border-radius", button);
    const heading = cabinet.locator(".screen-heading h1").first();
    const family = await heading.evaluate((node) => getComputedStyle(node).fontFamily);
    expect(family.includes("Probe Serif")).toBe(serif);

    await cabinet.locator(".device-card button").first().click();
    const window = cabinet.locator(".dialog-card");
    await expect(window).toBeVisible();
    if (api === 1) {
      // The window's own values reach its surface, its buttons and its fields.
      await expect(window).toHaveCSS("background-color", /10, 20, 30|0\.039\d* 0\.078\d* 0\.117/);
      await expect(window.locator(".btn:not(.btn-square)").first()).toHaveCSS(
        "border-radius",
        "14px"
      );
    } else {
      await expect(window.locator(".btn:not(.btn-square)").first()).toHaveCSS(
        "border-radius",
        "3px"
      );
    }
  });
}
