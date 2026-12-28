import { expect, test, type Frame, type Page } from "@playwright/test";

// The menu of the cabinet in the theme editor's preview: a section opened from the
// frame stays open, its item marked, without an empty frame or a jump, and an edit in
// the editor's section does not take it back.

const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

type Row = { t: number; screen: string; current: string; text: number };

async function frameOf(page: Page): Promise<Frame> {
  const handle = await page.locator(".theme-preview-frame").last().elementHandle();
  const frame = await handle?.contentFrame();
  if (!frame) throw new Error("no preview frame");
  return frame;
}

/** Every animation frame of the cabinet in the preview, and its layout shifts. */
async function record(frame: Frame) {
  await frame.evaluate(() => {
    const w = window as unknown as { __nav: { rows: Row[]; cls: number } };
    w.__nav = { rows: [], cls: 0 };
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries() as (PerformanceEntry & {
        value: number;
        hadRecentInput: boolean;
      })[])
        if (!entry.hadRecentInput) w.__nav.cls += entry.value;
    }).observe({ type: "layout-shift" });
    const tick = () => {
      const shell = document.querySelector(".app-shell");
      w.__nav.rows.push({
        t: performance.now(),
        screen: document.documentElement.getAttribute("data-screen") || "",
        current:
          document
            .querySelector('[data-nav-item][aria-current="page"]')
            ?.getAttribute("data-nav-item") || "",
        text: (shell?.querySelector("main")?.textContent || "").trim().length,
      });
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}

async function rows(frame: Frame, since: number) {
  return frame.evaluate(
    (from) =>
      (window as unknown as { __nav: { rows: Row[] } }).__nav.rows.filter((row) => row.t >= from),
    since
  );
}

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
])
  test(`the preview's menu opens a section and keeps it at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    if (viewport.width < 700) await page.locator("[data-open-preview]").click();
    const frame = await frameOf(page);
    await frame.locator('[data-nav-item="home"][aria-current="page"]').waitFor();
    await frame.waitForTimeout(1500);
    await record(frame);
    // Bonuses, devices and settings (the support's chunk loads on demand in the core).
    for (const item of ["invite", "devices", "settings", "home"]) {
      const since = await frame.evaluate(() => performance.now());
      await frame.locator(`[data-nav-item="${item}"]`).first().click();
      await expect(frame.locator("html")).toHaveAttribute("data-screen", item);
      // A while later it is still open: no return to the editor's screen.
      await frame.waitForTimeout(900);
      await expect(frame.locator("html")).toHaveAttribute("data-screen", item);
      await expect(
        frame.locator(`[data-nav-item="${item}"][aria-current="page"]`).first()
      ).toBeAttached();
      const shown = (await rows(frame, since)).filter((row) => row.screen === item);
      // Once the section is drawn, it stays: no other screen, no empty frame after it.
      const first = shown.findIndex((row) => row.text > 20);
      expect(first, `${item} drawn`).toBeGreaterThanOrEqual(0);
      const after = (await rows(frame, shown[first].t)).slice(0, 60);
      expect(
        after.every((row) => row.screen === item && row.text > 20),
        `${item} held`
      ).toBe(true);
    }
    const cls = await frame.evaluate(
      () => (window as unknown as { __nav: { cls: number } }).__nav.cls
    );
    expect(cls).toBeLessThan(0.01);
  });

test("an edit in the editor's section leaves the section opened in the preview", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  const frame = await frameOf(page);
  await frame.locator('[data-nav-item="home"][aria-current="page"]').waitFor();
  // Bonuses opened in the frame.
  await frame.locator('[data-nav-item="invite"]').first().click();
  await expect(frame.locator("html")).toHaveAttribute("data-screen", "invite");
  // A colour edited in the editor: the frame stays on Bonuses.
  await page.locator('.cb-rail-item[data-step="colors"]').click();
  await page.locator('[data-section="palette"] .cb-option').nth(2).click();
  await frame.waitForTimeout(600);
  await expect(frame.locator("html")).toHaveAttribute("data-screen", "invite");
  await expect(
    frame.locator('[data-nav-item="invite"][aria-current="page"]').first()
  ).toBeAttached();
  // Another section of the editor shows its own screen.
  await page.locator('.cb-rail-item[data-step="devices"]').click();
  await expect(frame.locator("html")).toHaveAttribute("data-screen", "devices");
});
