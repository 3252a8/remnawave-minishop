import { expect, test, type FrameLocator } from "@playwright/test";
import { drawDraft, openPreview, type Draft } from "./theme-cabinet-preview";

// A setting of a theme reaches everything it names: what stands side by side in the cabinet
// has one type, one corner, one height. Found by looking at whole themes, screen by screen.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 900 };
const TOPUP = "app/?mock=devices-topup&";

const css = (app: FrameLocator, selector: string, property: string) =>
  app
    .locator(selector)
    .first()
    .evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);
const box = async (app: FrameLocator, selector: string) =>
  (await app.locator(selector).first().boundingBox())!;
const dark = (tokens: object): Draft => ({ style: { variants: { dark: { tokens } } } });

test("the shop's name has the theme's type of names on every screen and in the menu", async ({
  page,
}) => {
  const style = { type: { display: "serif" } };
  await openPreview(page, PHONE);
  let app = await drawDraft(page, { style }, { screen: "devices" });
  await expect.poll(() => css(app, ".brand-row strong", "font-family")).toContain("Georgia");
  await openPreview(page, DESKTOP);
  app = await drawDraft(page, { style });
  await expect.poll(() => css(app, ".rail-brand strong", "font-family")).toContain("Georgia");
  const cabinet = { nav: { desktop: { format: "topbar" } } };
  app = await drawDraft(page, { style, screens: { cabinet } });
  await expect.poll(() => css(app, ".nav-topbar-brand strong", "font-family")).toContain("Georgia");
  // Without a type of names it is the logo's, in the bar as in the column.
  app = await drawDraft(page, { screens: { cabinet } });
  await expect.poll(() => css(app, ".nav-topbar-brand strong", "font-family")).toContain("Mono");
});

test("the knob of a switch is seen on an accent close to white", async ({ page }) => {
  await openPreview(page, PHONE);
  const knob = '.notification-preferences__thumb[data-state="checked"]';
  const app = await drawDraft(page, {});
  await expect.poll(() => css(app, knob, "background-color")).toMatch(/255, 255, 255|oklch\(1 0/);
  for (const accent of ["#e5e7eb", "#eaf6ff", "#f4f0ff"]) {
    const light = await drawDraft(page, dark({ accent }));
    await expect.poll(() => css(light, knob, "background-color"), accent).toMatch(/oklch\(0\.25/);
  }
});

test("a height of the buttons keeps the buttons of an icon square, a row of one height", async ({
  page,
}) => {
  const style = { buttons: { height: 56, shadow: { x: 3, y: 3, blur: 0 } } };
  await openPreview(page, PHONE);
  let app = await drawDraft(page, { style });
  const plus = await box(app, ".home-balance-topup");
  expect(plus.height).toBeCloseTo(plus.width, 0);
  app = await drawDraft(page, { style }, { screen: "invite" });
  await expect(app.locator(".copy-link-field").first()).toBeVisible();
  const copy = await box(app, ".copy-link-field .btn:not(.btn-square)");
  const code = await box(app, ".copy-link-field .btn-square");
  expect(copy.height).toBeCloseTo(56, 0);
  expect(code.height).toBeCloseTo(copy.height, 0);
  expect(code.y).toBeCloseTo(copy.y, 0);

  await openPreview(page, DESKTOP);
  app = await drawDraft(page, { style }, { screen: "devices" });
  await expect(app.locator(".device-disconnect-button").first()).toBeVisible();
  const key = await box(app, ".device-disconnect-button");
  expect(key.height).toBeCloseTo(key.width, 0);
});

test("ASCII: the key of a device and the cross of a window stand in their corners", async ({
  page,
}) => {
  await openPreview(page, DESKTOP);
  const app = await drawDraft(page, { based_on: "ascii" }, { screen: "devices" });
  await expect(app.locator(".device-disconnect-button").first()).toBeVisible();
  const card = await box(app, ".device-card");
  const key = await box(app, ".device-disconnect-button");
  expect(card.x + card.width - key.x - key.width).toBeLessThan(24);
  expect(key.y - card.y).toBeLessThan(24);
  // The header of «A subscription as a gift» places the cross itself too.
  await page.setViewportSize(PHONE);
  await page.goto("/demo/runtime/invite?mock=ascii");
  await page.getByRole("button", { name: "Подарить" }).first().click();
  const head = page.locator(".gift-checkout-dialog > .dialog-head");
  await expect(head).toBeVisible();
  const [title, cross] = [head.locator("h2"), head.locator(".dialog-close-button")];
  expect((await cross.boundingBox())!.x).toBeGreaterThan((await title.boundingBox())!.x + 100);
});

test("a size of the icons is the drawing's in «Icons in a row», not the circle's", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  const home = { buttons: { layout: "icons" } };
  for (const size of [14, 28]) {
    const style = { icons: { size } };
    const app = await drawDraft(page, { style, screens: { cabinet: { home } } });
    const icon = app.locator('.action-stack[data-layout="icons"] > .btn svg').first();
    const drawn = () =>
      icon.evaluate((node) => {
        const { width, paddingLeft, borderLeftWidth } = getComputedStyle(node);
        const inside =
          parseFloat(width) - 2 * (parseFloat(paddingLeft) + parseFloat(borderLeftWidth));
        return [parseFloat(width), inside];
      });
    await expect.poll(drawn).toEqual([52, size]);
  }
});

test("the corners by roles reach the parts without a card of their own", async ({ page }) => {
  await openPreview(page, PHONE);
  const style = { shape: { radius: { card: 26, control: 4, tile: 18 } } };
  const home = { blocks: [{ type: "hero", variant: "glass" }] };
  let app = await drawDraft(page, { style, screens: { cabinet: { home } } });
  await expect.poll(() => css(app, ".home-hero-frame", "border-top-left-radius")).toBe("26px");
  const bonuses = { blocks: [{ type: "referrals", variant: "offer" }] };
  app = await drawDraft(page, { style, screens: { cabinet: { bonuses } } }, { screen: "invite" });
  await expect.poll(() => css(app, ".referral-offer", "border-top-left-radius")).toBe("26px");
  await expect
    .poll(() => css(app, ".referral-offer .link-actions > .btn", "border-top-left-radius"))
    .toBe("4px");
  app = await drawDraft(page, { style }, { screen: "settings" });
  await expect
    .poll(() => css(app, ".settings-profile-balance", "border-top-left-radius"))
    .toBe("2px");
});

test("«List» of devices is one card: the border, the material and the shadow are its own", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  const devices = { blocks: [{ type: "list", variant: "list" }] };
  const style = {
    shape: { border: { width: 3, color: "text" }, shadow: { x: 4, y: 4, blur: 0 } },
    material: { kind: "tint" },
  };
  const app = await drawDraft(
    page,
    { style, screens: { cabinet: { devices } } },
    { screen: "devices" }
  );
  const list = '[data-variant="list"] .devices-rows-card';
  await expect.poll(() => css(app, list, "border-top-width")).toBe("3px");
  expect(await css(app, list, "box-shadow")).not.toBe("none");
  expect(await css(app, list, "background-color")).toBe(
    await css(app, '[data-part="devices.summary"]', "background-color")
  );
  expect(await css(app, `${list} .devices-row`, "border-left-width")).toBe("0px");
  expect(await css(app, `${list} .devices-row`, "box-shadow")).toBe("none");
});

test("the free places of the shelf have a ground over a drawn page", async ({ page }) => {
  await openPreview(page, PHONE, TOPUP);
  const devices = { blocks: [{ type: "topup" }, { type: "list", variant: "shelf" }] };
  const shapes = { style: { background: { kind: "shapes" } }, screens: { cabinet: { devices } } };
  const app = await drawDraft(page, shapes, { screen: "devices" });
  await expect
    .poll(() => css(app, ".devices-tile.is-free", "background-color"))
    .toMatch(/0\.84\)$/);
});

test("glass: the rows of «Settings» do not stand out of the corners of their group", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  for (const kind of ["glass", "crystal"]) {
    const app = await drawDraft(page, { style: { material: { kind } } }, { screen: "settings" });
    const row = '[data-part="settings.group"] > .settings-row';
    await expect.poll(() => css(app, row, "background-color")).toBe("rgba(0, 0, 0, 0)");
    expect(await css(app, row, "box-shadow")).toBe("none");
  }
});

test("four sections without a menu stand two by two", async ({ page }) => {
  await openPreview(page, PHONE);
  const items = [{ id: "partner", hidden: true }];
  const nav = { phone: { format: "launcher" }, items };
  const app = await drawDraft(page, { screens: { cabinet: { nav } } });
  const tiles = app.locator(".home-sections > button");
  await expect(tiles).toHaveCount(4);
  const tops = await tiles.evaluateAll((all) =>
    all.map((tile) => tile.getBoundingClientRect().top)
  );
  expect(new Set(tops.map(Math.round)).size).toBe(2);
  expect(Math.round(tops[2])).toBe(Math.round(tops[3]));
});

test("the cards of Windows 95 and ASCII by night take the theme's colour of cards", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  const tokens = { panel: "#3a1030" };
  const parts = { windows95: '[data-part="home.traffic"]', ascii: ".home-bottom .status-card" };
  for (const based_on of ["windows95", "ascii"] as const) {
    const part = parts[based_on];
    const own = await css(await drawDraft(page, { based_on }), part, "background-color");
    const app = await drawDraft(page, { ...dark(tokens), based_on });
    await expect.poll(() => css(app, part, "background-color"), based_on).not.toBe(own);
  }
});

test("light glass: a button and a request on a light card have an edge", async ({ page }) => {
  await openPreview(page, PHONE);
  const variant = "light";
  for (const kind of ["glass", "crystal"]) {
    const style = { material: { kind } };
    let app = await drawDraft(page, { style }, { screen: "invite", variant });
    const white = /255, 255, 255|srgb 1 1 1/;
    await expect
      .poll(() => css(app, ".copy-link-field .btn", "border-top-color"))
      .not.toMatch(white);
    app = await drawDraft(page, { style }, { screen: "support", variant });
    const ticket = '[data-part="support.ticket"]';
    await expect.poll(() => css(app, ticket, "border-top-color")).not.toMatch(white);
  }
});

test("Windows 95 and ASCII: the form of a request has no frame closed on its words", async ({
  page,
}) => {
  for (const theme of ["windows95", "ascii"]) {
    await page.setViewportSize(PHONE);
    await page.goto(`/demo/runtime/support/new?mock=${theme}`);
    const panel = page.locator(".support-create-panel");
    await expect(panel).toBeVisible();
    await expect(panel).toHaveCSS("border-top-width", "0px");
  }
});

test("the corners of tiles reach the rows of the purchase windows", async ({ page }) => {
  const style = { shape: { radius: { tile: 0 } } };
  await openPreview(page, PHONE, "app/?mock=theme-home&");
  const app = await drawDraft(page, { style });
  await app.locator('.wide[data-webapp-action="open-regular-topup"]').click();
  await expect(app.locator(".dialog-card .option-row").first()).toHaveCSS(
    "border-top-left-radius",
    "0px"
  );
});

test("Windows 95: the step of the partner's tour reads on its caption", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const address = "/demo/runtime/partner?partner_scenario=active_populated&mock=windows95";
  for (const mode of ["light", "dark"]) {
    await page.addInitScript((m) => localStorage.setItem("rw_webapp_theme_mode_v1", m), mode);
    await page.goto(address);
    await page.getByRole("button", { name: "Как это работает" }).click();
    await expect(page.locator(".partner-tour-step")).toHaveCSS("color", "rgb(255, 255, 255)");
  }
});
