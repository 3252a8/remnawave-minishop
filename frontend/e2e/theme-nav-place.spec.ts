import { expect, test, type FrameLocator, type Page } from "@playwright/test";
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import { DEFAULT_DARK_THEME } from "../src/lib/webapp/previewMock/themes";

// The edge the menu of a phone stands at (`screens.cabinet.nav.phone.place`): at both
// edges nothing of the screens is under the menu, the short notices stand clear of it
// and a ticket of the support has no menu at all. Drawn through the editor's preview
// channel (`?preview=builder`) with the draft of a theme.

const HOST = "/demo/runtime/nav-place-host.html";
const PHONE = { width: 390, height: 844 };
const MENU = ".bottom-nav, .nav-seg, .nav-sheet-toggle";

test.use({ actionTimeout: 10_000 });

async function show(
  page: Page,
  cabinet: Record<string, unknown>,
  { screen = "home", address = "app/?", toast = 0 } = {}
): Promise<FrameLocator> {
  await page.setViewportSize(PHONE);
  await page.route(`**${HOST}`, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0">
<iframe src="/demo/runtime/${address}preview=builder" style="border:0;width:390px;height:844px;display:block"></iframe>
<script>window.ready=false;addEventListener("message",(e)=>{if(e.data&&e.data.type==="minishop:builder-preview-ready")window.ready=true;});</script></body></html>`,
    })
  );
  await page.goto(HOST);
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
  const builder = { schema_version: 1, theme_api: 2, based_on: "dark", screens: { cabinet } };
  const entry = builderThemeEntry("place", builder as never, DEFAULT_DARK_THEME);
  await page.evaluate(
    (data) => document.querySelector("iframe")!.contentWindow!.postMessage(data, location.origin),
    {
      type: "minishop:builder-preview",
      key: "place",
      catalog: { default_theme: "place", themes: [DEFAULT_DARK_THEME, entry] },
      css: "",
      variant: "dark",
      screen,
      toast_sample: toast,
    }
  );
  const app = page.frameLocator("iframe");
  await expect(app.locator(".app-shell")).toBeVisible();
  await expect(app.locator("html[data-look-pending]")).toHaveCount(0);
  return app;
}

/** The words and pictures of the screen that the menu lies over now. */
const covered = (app: FrameLocator) =>
  app.locator("html").evaluate((root, part) => {
    const menu = root.querySelector(part)!.getBoundingClientRect();
    return [...root.querySelectorAll<HTMLElement>(".phone-screen main *, .app-header *")]
      .filter((node) => !node.children.length && !node.closest(part))
      .filter((node) => {
        const box = node.getBoundingClientRect();
        return (
          box.width > 1 &&
          box.height > 1 &&
          box.left < menu.right - 1 &&
          box.right > menu.left + 1 &&
          box.top < menu.bottom - 1 &&
          box.bottom > menu.top + 1
        );
      })
      .map((node) => node.outerHTML.slice(0, 120));
  }, MENU);

const toEnd = (app: FrameLocator) =>
  app.locator("html").evaluate(() => {
    window.scrollTo(0, document.documentElement.scrollHeight);
    for (const node of document.querySelectorAll<HTMLElement>(".phone-screen, .phone-screen *"))
      if (/auto|scroll/.test(getComputedStyle(node).overflowY)) node.scrollTop = node.scrollHeight;
  });

for (const format of ["bar", "island", "seg", "sheet"])
  for (const place of ["bottom", "top"]) {
    // The sheet has no edge to choose: its button is always at the bottom.
    if (format === "sheet" && place === "top") continue;
    const nav = { phone: { format, ...(format === "sheet" ? {} : { place }) } };

    test(`${format} at the ${place} covers nothing of the screens`, async ({ page }) => {
      for (const [screen, address] of [
        ["home", "app/?mock=theme-home&"],
        ["devices", "devices?mock=devices&"],
        ["invite", "app/?"],
        ["settings", "app/?"],
      ]) {
        const app = await show(page, { nav }, { screen, address });
        await expect(app.locator(MENU)).toBeVisible();
        // On top the start of the screen is clear, at the bottom its end.
        // The lists come with the data of the screen, so the end is looked for again.
        await expect
          .poll(async () => {
            if (place === "bottom") await toEnd(app);
            return covered(app);
          }, screen)
          .toEqual([]);
      }
    });

    test(`${format} at the ${place}: the notices are clear of it, a ticket has no menu`, async ({
      page,
    }) => {
      for (const toasts of ["top-center", "bottom-right"]) {
        const app = await show(page, { nav, dialogs: { toasts } }, { toast: 1 });
        const toast = app.locator("[data-sonner-toast]").first();
        await expect(toast).toBeVisible();
        const menu = (await app.locator(MENU).boundingBox())!;
        await expect
          .poll(async () => {
            const box = (await toast.boundingBox())!;
            return box.y >= menu.y + menu.height || box.y + box.height <= menu.y;
          }, toasts)
          .toBe(true);
      }
      const app = await show(page, { nav }, { screen: "support" });
      await app.locator(".ticket-card").first().click();
      await expect(app.locator(".support-ticket-screen .ticket-composer")).toBeVisible();
      await expect(app.locator(MENU)).toBeHidden();
    });
  }
