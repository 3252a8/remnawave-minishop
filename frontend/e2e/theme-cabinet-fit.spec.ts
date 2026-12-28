import { expect, test } from "@playwright/test";
import {
  brokenWords,
  drawDraft,
  openPreview,
  textContrast,
  type Draft,
} from "./theme-cabinet-preview";

// Settings that are right one by one and met badly together: what a search over random
// themes found on the screens of the cabinet.

const PHONE = { width: 390, height: 844 };
const TABLET = { width: 768, height: 1024 };
const DESKTOP = { width: 1440, height: 900 };

const EVERY_BLOCK = [
  "subscription",
  "traffic",
  "premium_traffic",
  "devices",
  "balance",
  "server_status",
  "actions",
].map((type) => ({ type }));

for (const size of [PHONE, DESKTOP])
  test(`the logo hidden or moved: a long home at ${size.width} scrolls to its first block`, async ({
    page,
  }) => {
    await openPreview(page, size);
    for (const blocks of [
      [{ type: "logo", hidden: true }, ...EVERY_BLOCK, { type: "hero", variant: "glass" }],
      [...EVERY_BLOCK, { type: "hero", variant: "glass" }, { type: "logo" }],
    ]) {
      const app = await drawDraft(page, { screens: { cabinet: { home: { blocks } } } });
      const first = app.locator('.home-cell[data-block="subscription"]');
      await expect(first).toBeVisible();
      // Not above the top of what scrolls.
      await expect
        .poll(() =>
          first.evaluate(
            (cell) =>
              cell.getBoundingClientRect().top +
              document.documentElement.scrollTop +
              cell.closest(".phone-screen")!.scrollTop
          )
        )
        .toBeGreaterThanOrEqual(0);
    }
  });

test("a tablet lays the blocks out as a phone: its column is as narrow", async ({ page }) => {
  await openPreview(page, TABLET);
  const third = (types: string[]) => ({ blocks: types.map((type) => ({ type, width: 2 })) });
  const cabinet = {
    bonuses: third(["gifts", "codes", "referrals"]),
    support: third(["start", "help", "list"]),
    settings: third(["profile", "account", "general"]),
  };
  for (const screen of ["invite", "support", "settings"] as const) {
    const app = await drawDraft(page, { screens: { cabinet } }, { screen });
    const cells = app.locator(".screen-cell");
    await expect(cells.first()).toBeVisible();
    // A block may be drawn anew while they are measured: its data has come.
    await expect(async () => {
      const row = (await app.locator(".screen-grid").boundingBox())!;
      for (const cell of await cells.filter({ visible: true }).all())
        expect((await cell.boundingBox())?.width).toBeCloseTo(row.width, 0);
    }).toPass({ timeout: 10_000 });
    await expect.poll(() => app.locator(".screen-grid").evaluate(brokenWords)).toEqual([]);
  }
  // Half of the row is the theme's word there too.
  const halves = ["gifts", "codes"].map((type) => ({ type, phone_width: 3 }));
  const app = await drawDraft(
    page,
    { screens: { cabinet: { bonuses: { blocks: halves } } } },
    { screen: "invite" }
  );
  await expect
    .poll(async () => (await app.locator('[data-block="gifts"]').boundingBox())!.width)
    .toBeLessThan(230);
});

test("the main button reads on the shop's colour in every fill, and on Windows 95", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  const button = '.action-stack .btn-primary, [data-part="home.actions"] .btn-primary';
  for (const variant of ["light", "dark"])
    for (const fill of ["gradient", "flat", "raised", "soft", "outline"]) {
      const app = await drawDraft(page, { style: { buttons: { fill } } }, { variant });
      await expect(app.locator(`html[data-button-fill="${fill}"]`)).toHaveCount(1);
      await expect
        .poll(() => app.locator(button).first().evaluate(textContrast), {
          message: `${variant} ${fill}`,
        })
        .toBeGreaterThanOrEqual(4.5);
    }
  // A palette of the editor: a light accent with a dark text over it.
  const tokens = { accent: "#eaf6ff", accent_contrast: "#04080c" };
  const app = await drawDraft(page, { based_on: "windows95", style: { tokens } });
  await expect(app.locator('html[data-look-surface="win95"]')).toHaveCount(1);
  await expect
    .poll(() => app.locator(button).first().evaluate(textContrast))
    .toBeGreaterThanOrEqual(4.5);
});

test("a material over Windows 95 leaves the subscription's text readable", async ({ page }) => {
  await openPreview(page, PHONE);
  // So does the theme's own colour of a subscription that ends soon.
  const styles = [
    { material: { kind: "solid" } },
    { material: { kind: "tint" } },
    { material: { kind: "outline" } },
    { progress: { thresholds: { expiring: 48 } } },
  ];
  for (const variant of ["light", "dark"])
    for (const style of styles) {
      const kind = style.material?.kind ?? "expiring";
      const customer = style.material ? "" : "expiring";
      const app = await drawDraft(page, { based_on: "windows95", style }, { variant, customer });
      const state = style.material ? `[data-material="${kind}"]` : '[data-sub="expiring"]';
      await expect(app.locator(`html${state}`)).toHaveCount(1);
      const texts = app.locator(".home-bottom .status-card :is(h2, p, .auto-renew-copy > *)");
      await expect(texts.first()).toBeVisible();
      for (const text of await texts.all())
        expect(await text.evaluate(textContrast), `${variant} ${kind}`).toBeGreaterThan(4.5);
    }
});

test("a line of «Bonuses» on Windows 95 stays inside its card", async ({ page }) => {
  await openPreview(page, { width: 320, height: 640 });
  const blocks = ["gifts", "codes"].map((type) => ({ type, variant: "line" }));
  const app = await drawDraft(
    page,
    { based_on: "windows95", screens: { cabinet: { bonuses: { blocks } } } },
    { screen: "invite" }
  );
  const field = app.locator(".code-line-row");
  await expect(field).toBeVisible();
  const room = await field.evaluate((row) => {
    const [own, card] = [row, row.closest(".card")!].map((node) => node.getBoundingClientRect());
    return Math.min(own.left - card.left, card.right - own.right);
  });
  expect(room).toBeGreaterThanOrEqual(5);
});

test("«Outline» over a drawn page has a ground under its words", async ({ page }) => {
  await openPreview(page, PHONE);
  const ground = (kind: string) =>
    drawDraft(page, { style: { material: { kind: "outline" }, background: { kind } } }).then(
      async (app) => {
        await expect(app.locator(`html[data-look-background="${kind}"]`)).toHaveCount(1);
        return app
          .locator(".home-bottom .status-card")
          .evaluate((card) => getComputedStyle(card).backgroundColor);
      }
    );
  expect(await ground("shapes")).not.toBe("rgba(0, 0, 0, 0)");
  expect(await ground("light")).toBe("rgba(0, 0, 0, 0)");
});

test("the shop's name reads on shapes of its own colour", async ({ page }) => {
  await openPreview(page, PHONE);
  for (const variant of ["light", "dark"]) {
    const draft = { style: { background: { kind: "shapes" } } };
    const app = await drawDraft(page, draft, { variant });
    await expect(app.locator('html[data-look-background="shapes"]')).toHaveCount(1);
    const name = app.locator(".home-brand h1");
    await expect.poll(() => name.evaluate(textContrast), { message: variant }).toBeGreaterThan(4.5);
    expect(await name.evaluate((h1) => getComputedStyle(h1).textShadow)).not.toBe("none");
  }
});

test("the shop's name keeps its words whole, large or in a narrow place", async ({ page }) => {
  await openPreview(page, PHONE);
  const home = (logo: object) => ({
    screens: { cabinet: { home: { blocks: [{ type: "subscription" }, logo] } } },
  });
  const name = async (draft: Draft) => {
    const app = await drawDraft(page, draft);
    const title = app.locator(".home-brand h1");
    await expect(title).toBeVisible();
    // The longest word of a real shop.
    await title.evaluate((h1) => {
      h1.textContent = "Connections";
      h1.parentElement!.style.setProperty("--brand-word", "11");
    });
    return title;
  };
  for (const based_on of ["dark", "windows95"] as const)
    for (const logo of [{ type: "logo", variant: "big" }, { type: "logo" }]) {
      const title = await name({ based_on, ...home(logo) });
      expect(await title.evaluate(brokenWords), `${based_on}`).toEqual([]);
    }
  await page.setViewportSize(DESKTOP);
  const title = await name(home({ type: "logo", variant: "big", width: 2 }));
  expect(await title.evaluate(brokenWords)).toEqual([]);
});

test("a name of two lines on a full computer screen leaves the mark its half", async ({ page }) => {
  await openPreview(page, { width: 1024, height: 768 });
  const blocks = [{ type: "logo" }, ...EVERY_BLOCK];
  const app = await drawDraft(page, { screens: { cabinet: { home: { blocks } } } });
  await app.locator(".home-brand h1").evaluate((h1) => {
    h1.textContent = "Северное Сияние Коммуникации";
    h1.style.maxWidth = "360px";
  });
  const mark = (await app.locator(".home-brand .brand-mark").boundingBox())!;
  const title = (await app.locator(".home-brand h1").boundingBox())!;
  const bottom = (await app.locator(".home-bottom").boundingBox())!;
  expect(mark.y).toBeGreaterThanOrEqual(0);
  expect(mark.height).toBeGreaterThan(80);
  expect(title.y + title.height).toBeLessThanOrEqual(bottom.y);
});

test("a home taller than the phone ends over the menu on every base", async ({ page }) => {
  await openPreview(page, { width: 320, height: 640 });
  const blocks = [{ type: "logo" }, ...EVERY_BLOCK];
  for (const based_on of ["dark", "windows95", "ascii"] as const) {
    const app = await drawDraft(page, { based_on, screens: { cabinet: { home: { blocks } } } });
    const surface = { dark: "", windows95: "win95", ascii: "ascii" }[based_on];
    if (surface) await expect(app.locator(`html[data-look-surface="${surface}"]`)).toHaveCount(1);
    // The sheet of the base has drawn the blocks: Windows 95 puts them on a window of its own.
    if (based_on === "windows95")
      await expect(app.locator(".home-bottom")).toHaveCSS("padding-left", "10px");
    // The devices come after the first frame: the home is taller than the screen with them.
    await expect(app.locator('[data-part="home.devices"]')).toBeAttached();
    const home = app.locator(".home-bottom");
    await expect
      .poll(
        () =>
          home.evaluate((bottom) => {
            const scroller = bottom.closest(".phone-screen")!;
            scroller.scrollTo({ top: 1e6, behavior: "instant" });
            const menu = document.querySelector(".bottom-nav")!.getBoundingClientRect();
            const cells = [...bottom.children].map((cell) => cell.getBoundingClientRect().bottom);
            return scroller.scrollTop > 0 && menu.top > Math.max(...cells);
          }),
        { message: based_on }
      )
      .toBe(true);
  }
});

test("every view of the subscription reads on every base", async ({ page }) => {
  await openPreview(page, PHONE);
  for (const based_on of ["windows95", "ascii"] as const)
    for (const variant of ["light", "dark"])
      for (const view of ["compact", "scale", "plate", "line", "ticket", "ring"]) {
        const blocks = [{ type: "subscription", variant: view }];
        const app = await drawDraft(
          page,
          { based_on, screens: { cabinet: { home: { blocks } } } },
          { variant }
        );
        await expect(app.locator(`html[data-home-view="${view}"]`)).toHaveCount(1);
        const card = app.locator('.home-cell[data-block="subscription"]');
        await expect(card.getByText("Стандарт").first()).toBeVisible();
        for (const text of await card.locator(":is(b, strong, small, h2, p):visible").all())
          expect
            .soft(await text.evaluate(textContrast), `${based_on} ${variant} ${view}`)
            .toBeGreaterThan(4.5);
      }
});
