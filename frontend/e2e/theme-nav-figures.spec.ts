import { expect, test } from "@playwright/test";
import { drawDraft, openPreview } from "./theme-cabinet-preview";

// Glass figures of the media library as icons of the menu (`style.icons.set`): every format
// draws them in their own colours, an item without one keeps the core's icon.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 800 };
const FIGURE = /\/checkout-art\/glass\/gift-small\.webp\?v=[0-9a-f]{8}/;
const FAINT = "0.7";

const draft = (phone: object, desktop = "column") => ({
  style: { icons: { set: { home: "builtin:gift", devices: "builtin:gift" } } },
  screens: { cabinet: { nav: { phone, desktop: { format: desktop } } } },
});

test("every format of the menu draws the figure whole and in its own colours", async ({ page }) => {
  for (const [size, phone, desktop, open] of [
    [PHONE, {}, "column", false],
    [PHONE, { format: "bar" }, "column", false],
    [PHONE, { format: "seg" }, "column", false],
    [PHONE, { format: "sheet" }, "column", true],
    [PHONE, { format: "fab" }, "column", true],
    [PHONE, { format: "launcher" }, "column", false],
    [DESKTOP, {}, "column", false],
    [DESKTOP, {}, "topbar", false],
    [DESKTOP, {}, "launcher", false],
  ] as const) {
    await openPreview(page, size);
    const app = await drawDraft(page, draft(phone, desktop));
    if (open) {
      const toggle = app.locator('[data-part="nav.toggle"]');
      // The button of the sheet stands for the open section, its icon too.
      if ("format" in phone && phone.format === "sheet")
        await expect(toggle.locator("svg").first()).toHaveCSS("background-image", FIGURE);
      await toggle.click();
    }
    const icon = app.locator('[data-nav-item="devices"] svg').first();
    await expect(icon).toHaveCSS("background-image", FIGURE);
    await expect(icon).toHaveCSS("background-color", / 0\)$/);
    await expect(icon.locator("> *").first()).toHaveCSS("opacity", "0");
    const core = app.locator('[data-nav-item="settings"] svg').first();
    await expect(core).toHaveCSS("background-image", "none");
    await expect(core.locator("> *").first()).toHaveCSS("opacity", "1");
  }
});

test("the first frame's masks do not cover the chosen theme's icons", async ({ page }) => {
  await page.route("**/demo/runtime/app/**", async (route) => {
    if (route.request().resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const body = (await response.text()).replace(
      "</head>",
      `<style id="webapp-initial-theme">
        .app-shell { --icon-home: url("old.svg"); --icon-home-on: 1;
                     --icon-settings: url("old.svg"); --icon-settings-on: 1; }
      </style></head>`
    );
    await route.fulfill({ response, body });
  });
  await openPreview(page, PHONE);
  const app = await drawDraft(page, draft({}));
  const icon = (item: string) => app.locator(`[data-nav-item="${item}"] svg`).first();
  await expect(icon("home")).toHaveCSS("background-image", FIGURE);
  await expect(icon("home")).not.toHaveCSS("mask-image", /old\.svg/);
  await expect(icon("settings").locator("> *").first()).toHaveCSS("opacity", "1");
});

test("without the names the other figures step back from the open section's", async ({ page }) => {
  await openPreview(page, PHONE);
  for (const [phone, faint] of [
    [{}, "1"],
    [{ labels: "none" }, FAINT],
    [{ format: "seg" }, FAINT],
    [{ format: "seg", labels: "always" }, "1"],
  ] as const) {
    const app = await drawDraft(page, draft(phone));
    const icon = (item: string) => app.locator(`[data-nav-item="${item}"] svg`).first();
    await expect(icon("devices")).toHaveCSS("opacity", faint);
    await expect(icon("home")).toHaveCSS("opacity", "1");
    // The core's icons tell the open section by their colour, as before.
    await expect(icon("settings")).toHaveCSS("opacity", "1");
  }
});
