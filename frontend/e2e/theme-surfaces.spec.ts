import { expect, test, type Frame, type Page } from "@playwright/test";

// The frame and the corners of a theme reach every surface that is a card (the cards,
// the tiles, the groups of settings, the banners, the tickets), and never a button of
// an icon (close, edit, delete, QR): docs/features/theme-contract.md.

const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";
const SURFACES = [
  '[data-part-base="card"]',
  '[data-part="tile"]',
  '[data-part="settings.group"]',
  '[data-part="home.banner"]',
  '[data-part="support.ticket"]',
  // The way to the admin panel stands among the groups of Settings, in its own colour.
  ".settings-row-admin",
].join(", ");
const ICONS = '[data-part-base="button"]:is(.btn-square, .btn-square-sm, .btn-icon)';
const SCREENS: [string, string][] = [
  ["home", "home"],
  ["invite", "bonuses"],
  ["devices", "devices"],
  ["support", "support"],
  ["settings", "settings"],
];

async function frameOf(page: Page): Promise<Frame> {
  const handle = await page.locator(".theme-preview-frame").last().elementHandle();
  const frame = await handle?.contentFrame();
  if (!frame) throw new Error("no preview frame");
  return frame;
}

/** Visible surfaces and buttons of an icon with their frame and corner. */
function measure(frame: Frame) {
  return frame.evaluate(
    ({ surfaces, icons }) => {
      const shown = (node: Element) => {
        const box = node.getBoundingClientRect();
        const css = getComputedStyle(node);
        return box.width > 0 && box.height > 0 && css.visibility !== "hidden";
      };
      const describe = (node: Element) => {
        const css = getComputedStyle(node);
        return {
          name: node.getAttribute("data-part") || String(node.className).slice(0, 40),
          border: css.borderTopWidth,
          radius: css.borderTopLeftRadius,
          shadow: css.boxShadow,
        };
      };
      return {
        surfaces: [...document.querySelectorAll(surfaces)].filter(shown).map(describe),
        icons: [...document.querySelectorAll(icons)].filter(shown).map(describe),
      };
    },
    { surfaces: SURFACES, icons: ICONS }
  );
}

test("a frame of 2 px and corners of 32 reach every card and no button of an icon", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  await page.locator('.cb-rail-item[data-step="shape"]').click();
  // Every role at its end: 32 px (the buttons and pills «Round»).
  const radius = page.locator('[data-section="radius"] .cb-steps');
  for (let index = 0; index < (await radius.count()); index++) {
    await radius.nth(index).locator('[role="slider"]').focus();
    await page.keyboard.press("End");
  }
  const border = page.locator('[data-section="border"] .cb-steps').first();
  await border.locator(".cb-steps-labels button").filter({ hasText: /^2$/ }).click();
  const frame = await frameOf(page);
  await expect(frame.locator("html")).toHaveCSS("--theme-border-width", "2px");
  for (const [screen, step] of SCREENS) {
    await page.locator(`.cb-rail-item[data-step="${step}"]`).click();
    await expect(frame.locator("html")).toHaveAttribute("data-screen", screen);
    await frame.waitForTimeout(700);
    const { surfaces, icons } = await measure(frame);
    expect(surfaces.length, `${screen}: surfaces`).toBeGreaterThan(0);
    for (const surface of surfaces) {
      expect(surface.border, `${screen}: ${surface.name} frame`).toBe("2px");
      expect(surface.radius, `${screen}: ${surface.name} corner`).toBe("32px");
    }
    for (const icon of icons) {
      expect(icon.border, `${screen}: ${icon.name} frame`).not.toBe("2px");
      expect(icon.shadow, `${screen}: ${icon.name} shadow`).toBe("none");
    }
  }
});
