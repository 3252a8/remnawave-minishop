import { expect, test, type FrameLocator } from "@playwright/test";
import { drawDraft, openPreview, type Draft } from "./theme-cabinet-preview";

// Windows 95 and ASCII draw a whole look of their own, with rules no setting could pass: in a
// theme built on them the settings of the editor act as over the default one.
const PHONE = { width: 390, height: 844 };
const TABLET = { width: 768, height: 1024 };

const css = (app: FrameLocator, selector: string, property: string) =>
  app
    .locator(selector)
    .first()
    .evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);

for (const based_on of ["windows95", "ascii"] as const) {
  const themed = (style: object, nav?: object): Draft => ({
    based_on,
    style,
    ...(nav ? { screens: { cabinet: { nav: { phone: nav } } } } : {}),
  });

  test(`${based_on}: the corners, the mark of the menu and the accent act`, async ({ page }) => {
    await openPreview(page, PHONE);
    const card = '[data-part="home.subscription"]';
    const button = ".action-stack .btn-primary";
    let app = await drawDraft(page, themed({}));
    expect(await css(app, card, "border-top-left-radius")).toBe("0px");
    const own = await css(app, button, "background-color");
    // One role alone: the others stay as square as the base draws them.
    app = await drawDraft(page, themed({ shape: { radius: { card: 20 } } }));
    await expect.poll(() => css(app, card, "border-top-left-radius")).toBe("20px");
    expect(await css(app, button, "border-top-left-radius")).toBe("0px");
    expect(await css(app, '[data-part="progress"]', "border-top-left-radius")).toBe("0px");
    app = await drawDraft(page, themed({ shape: { radius: { control: 12, pill: 999 } } }));
    await expect.poll(() => css(app, button, "border-top-left-radius")).toBe("12px");
    expect(await css(app, '[data-part="progress"]', "border-top-left-radius")).toBe("999px");

    app = await drawDraft(page, themed({}, { active: "line" }));
    const current = '.bottom-nav button[aria-current="page"]';
    await expect.poll(() => css(app, current, "background-image")).toContain("linear-gradient");

    const tokens = { accent: "#ffb3c8" };
    app = await drawDraft(page, themed({ variants: { dark: { tokens } } }));
    await expect.poll(() => css(app, button, "background-color")).toBe("rgb(255, 179, 200)");
    expect(await css(app, button, "background-color")).not.toBe(own);
    // Dark on a light accent: the white of Windows 95 would not read, the black of ASCII does.
    const ink = based_on === "ascii" ? "rgb(0, 0, 0)" : "rgb(3, 16, 10)";
    await expect.poll(() => css(app, button, "color")).toBe(ink);
  });
}

test("Windows 95: a chosen background takes the place of the wallpaper", async ({ page }) => {
  await openPreview(page, PHONE);
  const draw = (kind?: string) =>
    drawDraft(page, { based_on: "windows95", style: kind ? { background: { kind } } : {} });
  const image = (app: FrameLocator) => css(app, ".home-screen", "background-image");
  await expect.poll(async () => image(await draw())).toContain("harbor-");
  for (const kind of ["dots", "shapes", "plain"])
    await expect.poll(async () => image(await draw(kind))).toBe("none");
});

test("Windows 95: the round buttons and the button of the menu keep their pictures", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  const app = await drawDraft(page, {
    based_on: "windows95",
    style: {},
    screens: {
      cabinet: {
        nav: { phone: { format: "fab" } },
        home: { buttons: { layout: "icons" } },
      },
    },
  });
  for (const button of [".btn-primary", ".btn-secondary"])
    await expect
      .poll(() => css(app, `.action-stack ${button} svg`, "background-image"))
      .toContain("windows95/icons/");
  // The glyph is a mask of the text's colour: black, it was lost on the blue.
  expect(await css(app, ".nav-fab-toggle svg", "mask-image")).toContain("menu.png");
  expect(await css(app, ".nav-fab-toggle svg", "background-color")).toBe("rgb(255, 255, 255)");
});

test("ASCII: the font of the menu, the text and the cards are the theme's", async ({ page }) => {
  await openPreview(page, PHONE);
  const app = await drawDraft(page, {
    based_on: "ascii",
    style: {
      type: { menu: "serif" },
      variants: { dark: { tokens: { text: "#ffe9c4", panel: "#101c2c" } } },
    },
  });
  await expect
    .poll(() => css(app, '[data-part="nav.item"]:not(.active)', "font-family"))
    .toContain("Georgia");
  await expect
    .poll(() => css(app, '[data-part="nav.item"]:not(.active)', "color"))
    .toBe("rgb(255, 233, 196)");
  await expect.poll(() => css(app, ".btn-secondary", "background-color")).toBe("rgb(16, 28, 44)");
});

test("Windows 95: the last button of a long home stands above the menu, the name is whole", async ({
  page,
}) => {
  for (const size of [PHONE, TABLET]) {
    await openPreview(page, size);
    const app = await drawDraft(page, { based_on: "windows95", style: { spacing: { gap: 30 } } });
    const last = app.locator(".home-bottom .btn.wide").last();
    await expect(app.locator(".home-bottom")).toHaveCSS("row-gap", "30px");
    // Scrolled to its end.
    await expect
      .poll(async () => {
        for (const scroller of [".phone-screen", "html"])
          await app.locator(scroller).evaluate((node) => node.scrollTo(0, 1e6));
        const menu = (await app.locator(".bottom-nav").boundingBox())!;
        const button = (await last.boundingBox())!;
        return menu.y - button.y - button.height;
      })
      .toBeGreaterThanOrEqual(0);
    const name = app.locator(".home-brand h1");
    await name.evaluate((node) => (node.textContent = "Северное Сияние Коммуникации"));
    const lines = await name.evaluate((node) => {
      const range = document.createRange();
      const text = node.firstChild!;
      range.setStart(text, text.textContent!.indexOf("Коммуникации"));
      range.setEnd(text, text.textContent!.length);
      return range.getClientRects().length;
    });
    expect(lines, `${size.width} px`).toBe(1);
  }
});

test("ASCII: an icon is seen on every fill of the menu and of the round buttons", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  const stroke = (app: FrameLocator, selector: string) => css(app, `${selector} svg`, "stroke");
  const draw = (cabinet: object) =>
    drawDraft(page, { based_on: "ascii", style: {}, screens: { cabinet } });
  const black = "rgb(0, 0, 0)";
  // Over the white of the fill the icon is black, on the black of the page it is not.
  let app = await draw({
    nav: { phone: { format: "fab" } },
    home: { buttons: { layout: "icons" } },
  });
  await expect.poll(() => stroke(app, ".nav-fab-toggle")).toBe(black);
  await expect.poll(() => stroke(app, ".action-stack .btn-primary")).toBe(black);
  app = await draw({ nav: { phone: { active: "pill" } } });
  await expect.poll(() => stroke(app, ".bottom-nav button.active")).toBe(black);
  for (const active of ["line", "tint"]) {
    app = await draw({ nav: { phone: { active } } });
    await expect.poll(() => stroke(app, ".bottom-nav button.active")).not.toBe(black);
  }
});

test("ASCII: the accent of a theme draws the bars, the name and the state of the subscription", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  const bar = '.progress[data-part="progress"]:not(.premium-progress) > span';
  const state = ".home-bottom .sub-status";
  const parts: [string, string][] = [
    [bar, "background-image"],
    [state, "color"],
    [".home-brand h1", "color"],
  ];
  const tokens = { accent: "#38bdf8" };
  const variants = { dark: { tokens }, light: { tokens } };
  for (const variant of ["dark", "light"] as const) {
    const plain = await drawDraft(page, { based_on: "ascii", style: {} }, { variant });
    const base = [];
    for (const [part, property] of parts) base.push(await css(plain, part, property));
    const app = await drawDraft(page, { based_on: "ascii", style: { variants } }, { variant });
    await expect.poll(() => css(app, bar, "background-image")).toContain("rgb(56, 189, 248)");
    for (const [index, [part, property]] of parts.entries())
      expect(await css(app, part, property), `${variant} ${part}`).not.toBe(base[index]);
    // On paper the words take a darker shade of a light accent: it would not read there.
    if (variant === "light") expect(await css(app, state, "color")).not.toBe("rgb(56, 189, 248)");
    else expect(await css(app, state, "color")).toBe("rgb(56, 189, 248)");
  }
});
