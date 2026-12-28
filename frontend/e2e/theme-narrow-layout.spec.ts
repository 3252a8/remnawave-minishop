import { expect, test, type FrameLocator, type Page } from "@playwright/test";
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import { DEFAULT_DARK_THEME } from "../src/lib/webapp/previewMock/themes";

// A theme's composition on a narrow width: rows that do not fit are rebuilt, not squeezed,
// and a caption takes another line instead of an ellipsis. The cabinet is drawn through
// the editor's preview channel (`?preview=builder`) with the draft of a theme.

const HOST = "/demo/runtime/r5-host.html";
const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1440, height: 900 };

type Settings = Record<string, unknown>;

function put(builder: Record<string, unknown>, path: string, value: unknown) {
  const keys = path.split(".");
  let node = builder;
  for (const key of keys.slice(0, -1)) {
    node[key] = (node[key] as Record<string, unknown>) || {};
    node = node[key] as Record<string, unknown>;
  }
  node[keys[keys.length - 1]] = value;
}

async function show(
  page: Page,
  settings: Settings,
  { size = PHONE, screen = "home", address = "app/?" } = {}
): Promise<FrameLocator> {
  const src = `/demo/runtime/${address}${address.endsWith("?") ? "" : "&"}preview=builder`;
  await page.setViewportSize(size);
  await page.route(`**${HOST}`, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0">
<iframe src="${src}" style="border:0;width:${size.width}px;height:${size.height}px;display:block"></iframe>
<script>window.ready=false;addEventListener("message",(e)=>{if(e.data&&e.data.type==="minishop:builder-preview-ready")window.ready=true;});</script></body></html>`,
    })
  );
  await page.goto(HOST);
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
  const builder: Record<string, unknown> = { schema_version: 1, theme_api: 2, based_on: "dark" };
  for (const [path, value] of Object.entries(settings)) put(builder, path, value);
  const entry = builderThemeEntry("narrow", builder as never, DEFAULT_DARK_THEME);
  await page.evaluate(
    (data) => document.querySelector("iframe")!.contentWindow!.postMessage(data, location.origin),
    {
      type: "minishop:builder-preview",
      key: "narrow",
      catalog: { default_theme: "narrow", themes: [DEFAULT_DARK_THEME, entry] },
      css: "",
      variant: "dark",
      screen,
    }
  );
  const app = page.frameLocator("iframe");
  await expect(app.locator(".app-shell")).toBeVisible();
  await expect(app.locator("html[data-look-pending]")).toHaveCount(0);
  return app;
}

/** Narrower than any phone the usual rows are laid out for. */
const NARROW = { width: 334, height: 844 };
const CAPS = { "style.buttons.caps": true };
const ALL_BUTTONS = ["install", "pay", "change_tariff", "topup", "support"].map((type) => ({
  type,
}));

test.describe("a theme's rows on a narrow width", () => {
  test("half a row of traffic keeps its caption over the figures", async ({ page }) => {
    const app = await show(
      page,
      {
        "screens.cabinet.home.blocks": [
          { type: "subscription" },
          { type: "traffic", width: 3 },
          { type: "premium_traffic", width: 3 },
        ],
      },
      { size: NARROW }
    );
    for (const block of ["traffic", "premium_traffic"]) {
      const cell = app.locator(`.home-cell[data-block="${block}"]`);
      const caption = cell.locator(".home-meter-title");
      await expect(caption).toBeVisible();
      const fit = await caption.evaluate((node) => ({
        // Its words: the question mark beside them has a wider place for a finger.
        whole: [...node.childNodes]
          .filter((child) => child.nodeType === Node.TEXT_NODE && child.textContent?.trim())
          .every((words) => {
            const range = document.createRange();
            range.selectNodeContents(words);
            const [text, box] = [range, node].map((it) => it.getBoundingClientRect());
            return text.left >= box.left - 1 && text.right <= box.right + 1;
          }),
        text: node.textContent?.trim() ?? "",
        under:
          node.getBoundingClientRect().bottom <=
          node.parentElement!.querySelector(".home-meter-value")!.getBoundingClientRect().top + 1,
      }));
      expect(fit.whole, block).toBe(true);
      expect(fit.text.length, block).toBeGreaterThan(5);
      expect(fit.under, block).toBe(true);
    }
  });

  test("the promo code's button goes under the field when both do not fit", async ({ page }) => {
    const row = async (app: FrameLocator) => {
      const promo = app.locator(".promo-apply-row:has(> .btn)").first();
      await expect(promo).toBeVisible();
      // Both at once: what is above the row may still be coming.
      return promo.evaluate((node) => {
        const box = (selector: string) => {
          const { x, y, width, height } = node.querySelector(selector)!.getBoundingClientRect();
          return { x, y, width, height };
        };
        return { field: box(".promo-code-input-wrap"), button: box(":scope > .btn") };
      });
    };
    // The core's own: side by side, as before.
    let app = await show(page, {}, { screen: "invite" });
    let { field, button } = await row(app);
    expect(Math.abs(field.y - button.y)).toBeLessThan(8);
    // Capitals on a narrow phone: the field keeps the whole row.
    app = await show(page, CAPS, { screen: "invite", size: NARROW });
    ({ field, button } = await row(app));
    expect(button.y).toBeGreaterThanOrEqual(field.y + field.height);
    expect(field.width).toBeGreaterThan(220);
    expect(Math.abs(button.width - field.width)).toBeLessThan(2);
  });

  test("the tariff and its end take two lines instead of an ellipsis", async ({ page }) => {
    const app = await show(page, {}, { size: { width: 304, height: 780 } });
    const tariff = app.locator(".sub-status .current-tariff-line");
    await expect(tariff).toBeVisible();
    expect(await tariff.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
    await expect(tariff).toContainText("Стандарт");
  });

  test("a pair of buttons in capitals is a column on a phone and a pair on a computer", async ({
    page,
  }) => {
    const settings = {
      ...CAPS,
      "screens.cabinet.home.buttons.layout": "pair",
      "screens.cabinet.home.buttons.items": ALL_BUTTONS,
    };
    const lefts = async (app: FrameLocator) => {
      await expect(app.locator(".action-stack > .btn").first()).toBeVisible();
      return app
        .locator(".action-stack > .btn")
        .evaluateAll((nodes) => [
          ...new Set(nodes.map((n) => Math.round(n.getBoundingClientRect().left))),
        ]);
    };
    let app = await show(page, settings);
    expect(await lefts(app)).toHaveLength(1);
    app = await show(page, settings, { size: DESKTOP });
    expect(await lefts(app)).toHaveLength(2);
    // Without capitals the phone keeps the pair.
    app = await show(page, { ...settings, "style.buttons.caps": false });
    expect(await lefts(app)).toHaveLength(2);
  });

  test("«Buy devices» in half a row spans its half", async ({ page }) => {
    const app = await show(
      page,
      {
        "screens.cabinet.devices.blocks": [
          { type: "summary", width: 3 },
          { type: "topup", width: 3 },
          { type: "list" },
        ],
      },
      { size: DESKTOP, screen: "devices", address: "devices?mock=devices" }
    );
    const cell = await app.locator('.screen-cell[data-block="topup"]').boundingBox();
    const button = await app.locator('.screen-cell[data-block="topup"] .btn').boundingBox();
    expect(Math.abs(button!.width - cell!.width)).toBeLessThan(2);
    // Level with the middle of the summary beside it, not at the top.
    expect(button!.y).toBeGreaterThan(cell!.y + 8);
  });

  test("the mark of the logo keeps half its size on a computer's tall home", async ({ page }) => {
    // The sections as tiles over the blocks, capitals, glass, a border and a shadow.
    const app = await show(
      page,
      {
        ...CAPS,
        "style.material": { kind: "glass", blur: 12 },
        "style.shape.border": { width: 2, color: "accent" },
        "style.shape.shadow": { x: 0, y: 6, blur: 18, alpha: 35, color: "text" },
        "style.shape.radius": { card: 32, control: 32, button: 32, tile: 32, pill: 999 },
        "style.buttons.shadow": "card",
        "screens.cabinet.nav.phone.format": "launcher",
        "screens.cabinet.nav.desktop.format": "launcher",
        "screens.cabinet.home.buttons.layout": "tiles",
        "screens.cabinet.home.buttons.items": ALL_BUTTONS,
        "screens.cabinet.home.blocks": [
          { type: "logo" },
          { type: "banners" },
          { type: "subscription" },
          { type: "traffic", width: 3 },
          { type: "premium_traffic", width: 3 },
        ],
      },
      { size: DESKTOP }
    );
    // Once the tiles of the sections are drawn the home is at its tallest.
    await expect(app.locator(".home-sections")).toBeVisible();
    await page.waitForTimeout(800);
    const mark = await app.locator(".home-brand .brand-mark").first().boundingBox();
    expect(mark!.height).toBeGreaterThanOrEqual(100);
  });
});
