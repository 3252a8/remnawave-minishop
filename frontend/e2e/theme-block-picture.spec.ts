import { expect, test, type Locator, type Page } from "@playwright/test";
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import { DEFAULT_DARK_THEME } from "../src/lib/webapp/previewMock/themes";
import { drawDraft, openPreview, still } from "./theme-cabinet-preview";
import { wordContrasts } from "./word-contrast";

// «Picture in the block»: a figure or a picture on a block's card, on the side and in the size
// chosen whatever the card holds. It stands under the content, quiet under its words, moves
// nothing and takes no tap. The editor offers it under «Outline» on every screen.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1440, height: 1000 };
type Picture = Record<string, unknown>;

/** The cabinet in the editor's preview channel; the function sends another draft. */
async function cabinet(page: Page, screen: string, { size = DESKTOP, mock = "theme-home" } = {}) {
  await page.setViewportSize(size);
  await page.route("**/picture-host.html", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0">
<iframe src="/demo/runtime/app/?preview=builder&mock=${mock}" style="border:0;width:${size.width}px;height:${size.height}px;display:block"></iframe>
<script>window.ready=false;addEventListener("message",(e)=>{if(e.data&&e.data.type==="minishop:builder-preview-ready")window.ready=true;});</script></body></html>`,
    })
  );
  await page.goto("/demo/runtime/picture-host.html");
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
  const app = page.frameLocator("iframe");
  return {
    app,
    async show(cabinet: Record<string, unknown>, variant = "dark", style = {}) {
      const builder = {
        schema_version: 1,
        theme_api: 2,
        based_on: "dark",
        style,
        screens: { cabinet },
      };
      const entry = builderThemeEntry("picture", builder as never, DEFAULT_DARK_THEME);
      await page.evaluate(
        (data) =>
          document.querySelector("iframe")!.contentWindow!.postMessage(data, location.origin),
        {
          type: "minishop:builder-preview",
          key: "picture",
          catalog: { default_theme: "picture", themes: [DEFAULT_DARK_THEME, entry] },
          css: "",
          variant,
          screen,
        }
      );
      await expect(app.locator(".app-shell")).toBeVisible();
    },
  };
}

/** Where the drawn part of the figure is: from the left of its frame, and its size. */
const place = (card: Locator) =>
  card.evaluate((node) => {
    const value = node.style.getPropertyValue("--block-picture-place");
    const [left, top, width, height] = value.match(/-?[\d.]+/g)!.map(Number);
    const { clientWidth, clientHeight } = node;
    return { left, top, width, height, room: clientWidth, high: clientHeight };
  });

type Case = [screen: string, tab: string, block: Record<string, unknown>];
const PLUGIN = "plugin.demo.banner";
const CASES: Case[] = [
  ["home", "home", { type: "banners" }],
  ["home", "home", { type: PLUGIN }],
  ["home", "home", { type: "subscription" }],
  ["home", "home", { type: "subscription", variant: "ring" }],
  ["home", "home", { type: "subscription", variant: "compact" }],
  ["home", "home", { type: "subscription", variant: "poster" }],
  ["home", "home", { type: "traffic", variant: "num" }],
  ["home", "home", { type: "balance", phone_width: 3, width: 3 }],
  ["bonuses", "invite", { type: "gifts", variant: "line" }],
  ["bonuses", "invite", { type: "codes", variant: "ticket" }],
  ["bonuses", "invite", { type: "plugin.demo.entry" }],
  ["settings", "settings", { type: "profile" }],
  ["settings", "settings", { type: "account" }],
  ["settings", "settings", { type: "general" }],
  ["support", "support", { type: "start" }],
  ["support", "support", { type: "help" }],
  ["support", "support", { type: "list" }],
  ["devices", "devices", { type: "summary" }],
  ["devices", "devices", { type: "summary", variant: "line" }],
];
const GLASS = {
  material: { kind: "glass" },
  background: { kind: "shapes", params: { design: "spheres" } },
};

for (const size of [PHONE, DESKTOP])
  test(`every block has its figure, on the side and in the size chosen · ${size.width}`, async ({
    page,
  }) => {
    test.setTimeout(180_000);
    for (const [screen, tab, block] of CASES) {
      const { app, show } = await cabinet(page, tab, { size });
      const type = String(block.type);
      const name = `${screen}/${type}/${block.variant ?? ""}`;
      const cell = app.locator(`:is(.home-cell, .screen-cell)[data-block="${type}"]`);
      await show({ [screen]: { blocks: [block] } });
      await expect(cell, name).toBeVisible();
      const height = async () => Math.round((await cell.boundingBox())!.height);
      await expect.poll(height, { message: name }).toBeGreaterThan(40);
      await page.waitForTimeout(400);
      const before = await height();
      const card = cell.locator('[data-block-picture="figure"]').first();
      const draw = async (picture: Picture) => {
        const had = (await card.count()) ? await card.getAttribute("style") : null;
        await show({
          [screen]: { blocks: [{ ...block, picture: { source: "builtin:cup", ...picture } }] },
        });
        await expect(card, name).toBeVisible();
        await expect(card, name).not.toHaveAttribute("style", had ?? "");
        return place(card);
      };
      await expect(cell.locator("[data-block-picture]")).toHaveCount(0);
      const seen: number[] = [];
      for (const px of [64, 128, 208, 320]) {
        const { left, width, room } = await draw({ side: "right", size: px });
        // From its left edge to the right one of the card: a larger one takes more of it.
        expect(left + width, `${name} ${px}`).toBeGreaterThan(room - 14);
        seen.push(room - left);
        if (px === 64) expect(Math.max(width, 0), name).toBeGreaterThan(50);
      }
      seen.slice(1).forEach((share, at) =>
        // A card narrower than the figure is taken whole: there the figure itself grows.
        expect(share >= seen[at] + 30 || share >= size.width / 2 - 24, `${name} ${seen}`).toBe(true)
      );
      const other = await draw({ side: "left", size: 128 });
      expect(other.left, name).toBeLessThan(14);
      expect(await height(), name).toBe(before);
    }
  });

for (const [look, style] of Object.entries({ solid: {}, glass: GLASS }))
  for (const scheme of ["dark", "light"])
    test(`the words over a picture read: ${look}, ${scheme}`, async ({ page }) => {
      test.setTimeout(150_000);
      const { app, show } = await cabinet(page, "home", { size: { width: 390, height: 1500 } });
      const types = ["banners", PLUGIN, "subscription", "traffic", "premium_traffic", "balance"];
      const cells = "[data-block]:not([data-block=logo]):not([data-block=actions])";
      const draw = async (picture?: Picture) => {
        const blocks = types.map((type) => ({ type, ...(picture ? { picture } : {}) }));
        await show({ home: { blocks: [...blocks, { type: "actions" }] } }, scheme, style);
        await expect(app.locator("[data-block-picture]")).toHaveCount(picture ? types.length : 0);
        await page.waitForTimeout(700);
        return wordContrasts(page, app, cells);
      };
      const plain = new Map((await draw()).map((word) => [word.key, word]));
      expect(plain.size).toBeGreaterThan(10);
      for (const picture of [
        { source: "builtin:music", side: "right", size: 160 },
        { source: "builtin:spark", side: "left", size: 320 },
        { source: "builtin:sun", side: "left", size: 320, strength: 100 },
      ])
        for (const { key, contrast, needed } of await draw(picture)) {
          const was = plain.get(key)?.contrast ?? needed;
          expect(contrast, `${picture.source}: ${key}, was ${was}`).toBeGreaterThan(
            Math.min(needed, was) - 0.2
          );
        }
    });

test("a flat picture is a band from its side, with a file for each scheme", async ({ page }) => {
  const { app, show } = await cabinet(page, "home");
  const picture = { source: "builtin:wave" };
  await show({ home: { blocks: [{ type: "traffic", variant: "num", picture }] } });
  const card = app.locator('[data-part="home.traffic"]');
  await expect(card).toHaveAttribute("data-block-picture", "flat");
  const layer = () =>
    card.evaluate((node) => {
      const style = getComputedStyle(node, "::before");
      return [
        /checkout-art\/screen\/wave-(\w+)/.exec(style.backgroundImage)?.[1],
        style.maskImage.startsWith("url("),
        style.pointerEvents,
        style.opacity,
      ].join(" ");
    });
  await expect.poll(layer).toBe("dark true none 0.7");
  // The other scheme has a file of its own.
  await show({ home: { blocks: [{ type: "traffic", variant: "num", picture }] } }, "light");
  await expect.poll(layer).toBe("light true none 0.7");
});

test("each card of a block has the picture, what stands beside the block has none", async ({
  page,
}) => {
  const { app, show } = await cabinet(page, "settings", { size: PHONE });
  const picture = { source: "builtin:cup" };
  await show({ settings: { blocks: [{ type: "profile", picture }] } });
  const profile = app.locator('[data-block="profile"]');
  await expect(profile.locator('[data-part="settings.profile"]')).toHaveAttribute(
    "data-block-picture",
    "figure"
  );
  // The way to the admin panel stands under the profile in its cell.
  await expect(profile.locator(".settings-row-admin")).toBeVisible();
  await expect(profile.locator("[data-block-picture]")).toHaveCount(1);
  await show({ support: { blocks: [{ type: "list", variant: "statuses", picture }] } });
  await app.locator("nav").getByText("Поддержка").first().click();
  await expect(app.locator('[data-block="list"] [data-block-picture]')).toHaveCount(3);
});

test("on a poster the picture stands over its scene, under its words", async ({ page }) => {
  const { app, show } = await cabinet(page, "home", { size: PHONE });
  const picture = { source: "builtin:cup", size: 208 };
  await show({ home: { blocks: [{ type: "subscription", variant: "poster", picture }] } });
  // The print covers the card whole: under it nothing would be seen.
  const print = app.locator('.home-print[data-block-picture="figure"]');
  await expect(print).toBeVisible();
  const layer = (selector: string, pseudo?: string) =>
    print.evaluate(
      (node, [inner, part]) => {
        const at = inner ? node.querySelector(inner)! : node;
        return getComputedStyle(at, part || undefined).zIndex;
      },
      [selector, pseudo ?? ""]
    );
  expect(Number(await layer(".home-print-picture"))).toBeLessThan(
    Number(await layer("", "::before"))
  );
});

test("on Windows 95 the picture covers its card, and a card keeps its caption", async ({
  page,
}) => {
  await openPreview(page, { width: 390, height: 1600 });
  const types = {
    home: ["subscription", "traffic", "balance"],
    support: ["start", "list"],
    devices: ["summary"],
  };
  for (const [screen, blocks] of Object.entries(types)) {
    const draw = (picture?: Picture) => {
      const list = blocks.map((type) => (picture ? { type, picture } : { type }));
      const cabinet = { [screen]: { blocks: list } };
      const draft = { based_on: "windows95" as const, screens: { cabinet } };
      return drawDraft(page, draft, { screen: screen as "home" });
    };
    const app = await draw();
    await app.locator(".app-shell").evaluate(still);
    const height = () =>
      app
        .locator(":is(.home-cell, .screen-cell)")
        .evaluateAll((cells) => cells.map((cell) => cell.clientHeight));
    const before = await height();
    await draw({ source: "builtin:cup" });
    const cards = app.locator('[data-block-picture="figure"]');
    await expect(cards, screen).toHaveCount(blocks.length);
    // The base draws the captions of its cards, 20 px high, by the layer of the picture.
    for (const card of await cards.all())
      expect(
        await card.evaluate((node) => {
          const layer = node.hasAttribute("data-picture-layer") ? "::after" : "::before";
          const style = getComputedStyle(node, layer);
          return (
            node.clientHeight - parseFloat(style.height) + Math.abs(parseFloat(style.marginTop))
          );
        }),
        screen
      ).toBeCloseTo(0, 0);
    expect(await height(), screen).toEqual(before);
  }
});

test("the words of a conversation read over the picture wherever it is scrolled", async ({
  page,
}) => {
  await openPreview(page, { width: 390, height: 1200 });
  const picture = { source: "builtin:music", size: 320 };
  const cabinet = { support: { blocks: [{ type: "chat", picture }] } };
  const app = await drawDraft(
    page,
    { style: { material: { kind: "glass" } }, screens: { cabinet } },
    { screen: "support" }
  );
  await expect(app.locator('[data-block="chat"] [data-block-picture]')).toHaveCount(1);
  await app.locator(".app-shell").evaluate(still);
  await page.waitForTimeout(500);
  const thread = app.locator('[data-block="chat"] .ticket-message-row').first();
  for (const share of [0, 0.35, 1]) {
    await thread.evaluate((row, at) => {
      let pane: HTMLElement = row.parentElement!;
      while (pane.scrollHeight <= pane.clientHeight + 1) pane = pane.parentElement!;
      pane.scrollTop = (pane.scrollHeight - pane.clientHeight) * at;
    }, share);
    const words = await wordContrasts(page, app, '[data-block="chat"] .ticket-message-meta');
    expect(words.length).toBeGreaterThan(1);
    for (const { key, contrast, needed } of words)
      expect(contrast, `${share}: ${key}`).toBeGreaterThan(needed);
  }
});

test("the editor: a figure from the library, its side, size and strength", async ({ page }) => {
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  const preview = page.frameLocator(".cb-editor iframe");
  await expect(preview.locator('[data-part="shell"]')).toBeVisible();
  const row = page.locator("[data-block-picture-row]");
  const opened = page.locator('.cb-editor [aria-expanded="true"]');
  await page.locator('.cb-rail-item[data-step="support"]').click();
  await page.locator('.cb-editor [aria-expanded="false"]').first().click();
  await expect(opened.first()).toBeVisible();
  await expect(row).toHaveAttribute("data-block-picture-row", "off");
  await expect(row.getByText("Сторона")).toHaveCount(0);
  await row.getByRole("button", { name: "Медиатека" }).click();
  const library = page.getByRole("dialog");
  await library.getByRole("tab", { name: /Фигуры/ }).click();
  await library.getByRole("button", { name: /Щит/ }).first().click();
  await library.getByRole("button", { name: "Выбрать", exact: true }).click();
  await expect(row).toHaveAttribute("data-block-picture-row", "on");
  await expect(page.locator(".cb-editor")).toContainText("весь ряд · с рисунком");
  const card = preview.locator('[data-part="support.overview"]');
  await expect(card).toHaveAttribute("data-block-picture", "figure");
  await expect.poll(async () => (await place(card)).left).toBeGreaterThan(200);
  await expect(row.getByText("Размер", { exact: true })).toBeVisible();
  await expect(row.getByText("Сила", { exact: true })).toBeVisible();
  // Without it the block is as it was.
  await row.getByRole("button", { name: "Без рисунка" }).click();
  await expect(row).toHaveAttribute("data-block-picture-row", "off");
  await expect(card).not.toHaveAttribute("data-block-picture", /./);
});

/** A block of the home screen opened in the editor, and a figure chosen for it. */
async function editor(page: Page) {
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  const preview = page.frameLocator(".cb-editor iframe");
  await expect(preview.locator('[data-part="shell"]')).toBeVisible();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  const row = page.locator("[data-block-picture-row]:visible");
  const toggle = (block: string, open: boolean) =>
    page.locator(`.cb-editor [data-block="${block}"] [aria-expanded="${!open}"]`).last().click();
  return {
    preview,
    row,
    async choose(block: string, figure: RegExp) {
      await toggle(block, true);
      await row.getByRole("button", { name: "Медиатека" }).click();
      const library = page.getByRole("dialog");
      await library.getByRole("tab", { name: /Фигуры/ }).click();
      await library.getByRole("button", { name: figure }).first().click();
      await library.getByRole("button", { name: "Выбрать", exact: true }).click();
      await expect(row).toHaveAttribute("data-block-picture-row", "on");
    },
    close: (block: string) => toggle(block, false),
  };
}

test("the editor: the size and the side change the block at once, no other block needed", async ({
  page,
}) => {
  const { preview, row, choose, close } = await editor(page);
  await choose("subscription", /Музыка/);
  const card = preview.locator('[data-part="home.subscription"][data-block-picture]');
  await expect(card).toHaveCount(1);
  const taken = async () => {
    const { left, room } = await place(card);
    return room - left;
  };
  const size = row.getByRole("slider").first();
  await size.press("Home");
  await expect.poll(taken).toBeLessThan(64);
  let before = await taken();
  // Every step is seen, up to the last one.
  for (let step = 0; step < 17; step++) {
    await size.press("ArrowRight");
    await expect.poll(taken).toBeGreaterThan(before + 5);
    before = await taken();
  }
  await row.getByText("Слева", { exact: true }).last().click();
  await expect.poll(async () => (await place(card)).left).toBeLessThan(1);
  // A picture of another block leaves this one as it is.
  const style = await card.getAttribute("style");
  await close("subscription");
  await choose("traffic", /Щит/);
  await expect(preview.locator('[data-part="home.traffic"]')).toHaveAttribute(
    "data-block-picture",
    "figure"
  );
  expect((await place(card)).left).toBeLessThan(1);
  expect(style).toContain("--block-picture-place");
});

test("the editor: the example of the rewards and a plugin's block have their picture", async ({
  page,
}) => {
  const { preview, choose, close } = await editor(page);
  // The customer of the demo has no rewards: an example stands for them.
  await choose("offers", /Искра/);
  await expect(preview.locator('[data-part="home.reward"]')).toHaveAttribute(
    "data-block-picture",
    "figure"
  );
  await close("offers");
  // No list names the plugin's block until something of it is changed.
  await choose(PLUGIN, /Искра/);
  await expect(preview.locator(`[data-part="${PLUGIN}"] > .card`)).toHaveAttribute(
    "data-block-picture",
    "figure"
  );
  await expect(page.locator(`.cb-editor [data-block="${PLUGIN}"]`).first()).toContainText(
    "с рисунком"
  );
});
