import { expect, test, type Page } from "@playwright/test";
import {
  brokenWords,
  drawDraft,
  openPreview,
  still,
  textContrast,
  type Draft,
} from "./theme-cabinet-preview";

// Where the views of «Home», «Devices» and «Bonuses» meet the rest of a theme: a built-in
// look, large icons and borders, a wide font, a width between a phone and a large computer.

type Block = { type: string; [setting: string]: unknown };
type Name = "home" | "devices" | "bonuses";
const PAGES = { home: "home", devices: "devices", bonuses: "invite" } as const;

async function draw(
  page: Page,
  name: Name,
  blocks: Block[],
  { extra = {}, theme = {}, ...options }: { extra?: object; theme?: object; variant?: string } = {}
) {
  const draft = { ...theme, screens: { cabinet: { [name]: { blocks, ...extra } } } } as Draft;
  const app = await drawDraft(page, draft, { screen: PAGES[name], ...options });
  await app.locator(".app-shell").evaluate(still);
  return app;
}

test("the lower edge of the letter stays in the envelope with any borders", async ({ page }) => {
  await openPreview(page, { width: 390, height: 900 });
  const app = await draw(page, "bonuses", [{ type: "referrals", variant: "invite" }], {
    theme: { style: { shape: { border: { width: 4, color: "accent" } } } },
  });
  await expect(app.locator(".referral-letter")).toHaveCSS("border-bottom-width", "0px");
  await expect(app.locator(".referral-letter")).toHaveCSS("border-top-width", "4px");
});

test("the terms «as a list» have no boxes in Windows 95", async ({ page }) => {
  await openPreview(page, { width: 390, height: 900 });
  for (const variant of ["card", "road"]) {
    const app = await draw(page, "bonuses", [{ type: "referrals", variant }], {
      theme: { based_on: "windows95" },
      extra: { bonus_list: "list", folded: false },
    });
    const list = app.locator(".referral-tariff-dropdown.is-list").first();
    await expect(list).toHaveCSS("border-left-width", "0px");
    const row = list.locator(".referral-bonus-row-nested").first();
    await expect(row).toHaveCSS("border-left-width", "0px");
    await expect(row).toHaveCSS("border-top-width", "1px");
    await expect(row).toHaveCSS("box-shadow", "none");
  }
});

test("three buttons of a link stand in one row, or the main one has its own", async ({ page }) => {
  await openPreview(page, { width: 320, height: 900 });
  for (const width of [320, 340, 360, 390]) {
    await page.setViewportSize({ width, height: 900 });
    const app = await draw(page, "bonuses", [{ type: "referrals", variant: "road" }]);
    await expect(app.locator(".link-actions > .btn")).toHaveCount(3);
    const tops = await app
      .locator(".link-actions > .btn")
      .evaluateAll((all) => all.map((node) => Math.round(node.getBoundingClientRect().top)));
    expect(tops[2], `${width} px`).toBe(tops[1]);
  }
});

test("the button of a line keeps to half a small phone", async ({ page }) => {
  await openPreview(page, { width: 320, height: 900 });
  const lines = ["gifts", "codes"].map((type) => ({ type, variant: "line", phone_width: 3 }));
  const app = await draw(page, "bonuses", lines, {
    theme: {
      style: {
        type: { ui: "mono", buttons: "unbounded" },
        spacing: { pad: 20 },
        shape: { border: { width: 3 } },
      },
    },
  });
  for (const line of [".gift-line", ".code-line"]) {
    const card = (await app.locator(line).boundingBox())!;
    const button = (await app.locator(`${line} .btn`).boundingBox())!;
    expect(button.x, line).toBeGreaterThanOrEqual(card.x + 3);
    expect(button.x + button.width, line).toBeLessThanOrEqual(card.x + card.width - 3);
  }
});

test("the close-up beside the menu of a small computer: whole words, clear of the others", async ({
  page,
}) => {
  await openPreview(page, { width: 1024, height: 800 });
  for (const type of [{}, { ui: "mono", buttons: "mono" }]) {
    const app = await draw(page, "devices", [{ type: "list", variant: "focus" }], {
      theme: { style: { type } },
    });
    const card = app.locator(".devices-focus-card");
    expect(await card.evaluate(brokenWords)).toEqual([]);
    const reel = (await card.locator(".devices-reel").boundingBox())!;
    for (const button of await card.locator(".devices-places-acts > .btn").all()) {
      const box = (await button.boundingBox())!;
      expect(box.x + box.width).toBeLessThan(reel.x);
    }
    const line = await card
      .locator(".devices-focus-text h2")
      .evaluate((node) => node.clientHeight / parseFloat(getComputedStyle(node).lineHeight));
    expect(line).toBeLessThan(1.5);
  }
});

test("the shelf without drawings is rows of words, the free place too", async ({ page }) => {
  await openPreview(page, { width: 390, height: 900 });
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    for (const free of ["none", "one", "each"]) {
      const list = { type: "list", variant: "shelf", params: { icon: false, free } };
      const app = await draw(page, "devices", [list]);
      const shelf = app.locator(".devices-shelf");
      expect(await shelf.evaluate(brokenWords)).toEqual([]);
      const heights = await shelf
        .locator(".devices-tile")
        .evaluateAll((all) => all.map((node) => node.getBoundingClientRect().height));
      expect(Math.max(...heights), `${width} ${free}`).toBeLessThan(110);
      // The last tile over a whole row says its words in the whole of it.
      const last = shelf.locator(".devices-tile").last();
      const [tile, text] = [last, last.locator(".devices-tile-text")];
      const share = (await text.boundingBox())!.width / (await tile.boundingBox())!.width;
      expect(share).toBeGreaterThan(0.8);
    }
  }
});

test("a long name of a device is a whole word on the shelf", async ({ page }) => {
  await openPreview(page, { width: 1280, height: 900 });
  const app = await draw(page, "devices", [{ type: "list", variant: "shelf", width: 3 }], {
    theme: { style: { type: { display: "unbounded" } } },
  });
  const name = app.locator(".devices-tile .devices-open").first();
  await name.evaluate((node) => (node.textContent = "Ноутбук Преображенского"));
  await expect.poll(() => app.locator(".devices-shelf").evaluate(brokenWords)).toEqual([]);
  // The close-up leaves a place for the button in the corner beside the name.
  await page.setViewportSize({ width: 390, height: 900 });
  const near = await draw(page, "devices", [{ type: "list", variant: "focus" }], {
    theme: { style: { type: { display: "unbounded" } } },
  });
  await near
    .locator(".devices-focus-text h2")
    .evaluate((node) => (node.textContent = "Ноутбук Преображенского-Сын"));
  await expect.poll(() => near.locator(".devices-focus-text").evaluate(brokenWords)).toEqual([]);
});

test("the balance and its button keep to the card in half a phone", async ({ page }) => {
  await openPreview(page, { width: 320, height: 900 });
  const half = [{ type: "balance", width: 3, phone_width: 3 }];
  const wide = { type: { ui: "unbounded", buttons: "serif" }, icons: { size: 28 } };
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 900 });
    const app = await draw(page, "home", half, { theme: { style: wide } });
    const card = app.locator('[data-part="home.balance"]');
    await card.locator("strong").evaluate((node) => (node.textContent = "128\u00a0450.00\u00a0₽"));
    await expect
      .poll(() =>
        card.evaluate((node) => {
          const edge = node.getBoundingClientRect().right - 8;
          const range = document.createRange();
          range.selectNodeContents(node.querySelector("strong")!);
          const action = node.querySelector(".home-figure-action")!;
          range.getBoundingClientRect();
          return [
            range.getBoundingClientRect().right <= edge,
            action.getBoundingClientRect().right <= edge,
            action.scrollWidth <= action.clientWidth + 1,
          ];
        })
      )
      .toEqual([true, true, true]);
  }
  // Under the amount the button stands at its edge, not at the other end of the card.
  await page.setViewportSize({ width: 320, height: 900 });
  const app = await draw(page, "home", [{ type: "balance" }]);
  const amount = (await app.locator('[data-part="home.balance"] strong').boundingBox())!;
  const action = (await app.locator(".home-figure-action").boundingBox())!;
  if (action.y > amount.y + amount.height - 1)
    expect(Math.abs(action.x - amount.x)).toBeLessThan(2);
});

test("the poster does not scroll when a word of it is brought in sight", async ({ page }) => {
  await openPreview(page, { width: 390, height: 900 });
  for (const phone_width of [6, 3]) {
    const app = await draw(page, "home", [
      { type: "subscription", variant: "poster", phone_width },
      { type: "actions" },
    ]);
    const print = app.locator(".home-print");
    await print.getByRole("switch").evaluate((node) => {
      node.scrollIntoView({ block: "center", inline: "center" });
    });
    expect(await print.evaluate((node) => [node.scrollTop, node.scrollLeft])).toEqual([0, 0]);
  }
});

/** The least contrast of a button's words over the colours of its gradient. */
function gradientContrast(node: HTMLElement | SVGElement): number {
  const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
  const light = (color: string) => {
    canvas.fillStyle = color;
    canvas.fillRect(0, 0, 1, 1);
    const [r, g, b] = [...canvas.getImageData(0, 0, 1, 1).data].map((value) => {
      const share = value / 255;
      return share <= 0.03928 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const style = getComputedStyle(node);
  const stops = style.backgroundImage.match(/(?:rgba?|color|oklch|oklab)\([^()]*\)/g) ?? [];
  const ink = light(style.color);
  return Math.min(
    ...stops.map((stop) => {
      const ground = light(stop);
      return (Math.max(ink, ground) + 0.05) / (Math.min(ink, ground) + 0.05);
    })
  );
}

test("the words of a button read over the whole of its gradient", async ({ page }) => {
  await openPreview(page, { width: 390, height: 900 });
  const own = (accent: string, accent_contrast: string) => ({
    tokens: { accent, accent_contrast },
  });
  for (const variants of [
    undefined,
    { dark: own("#6d3bd6", "#ffffff"), light: own("#a34700", "#ffffff") },
  ])
    for (const variant of ["dark", "light"]) {
      const app = await draw(page, "home", [{ type: "actions" }], {
        theme: { style: { buttons: { fill: "gradient" }, ...(variants ? { variants } : {}) } },
        variant,
      });
      const button = app.locator(".home-bottom .btn-primary").first();
      expect(await button.evaluate(gradientContrast)).toBeGreaterThanOrEqual(4.5);
    }
});

test("a gift taken reads on a tinted card by day", async ({ page }) => {
  await openPreview(page, { width: 390, height: 900 });
  for (const kind of ["tint", "outline", "solid"]) {
    const app = await draw(page, "bonuses", [{ type: "gifts", variant: "card" }], {
      theme: { style: { material: { kind } } },
      variant: "light",
    });
    const status = app.locator(".gift-status.activated").first();
    expect(await status.evaluate(textContrast), kind).toBeGreaterThanOrEqual(4.5);
  }
});

test("a hidden end of the term is not told by the scale either", async ({ page }) => {
  await openPreview(page, { width: 390, height: 900 });
  const blocks = [{ type: "subscription", variant: "scale" }];
  let app = await draw(page, "home", blocks);
  await expect(app.locator(".home-marks > .is-end")).toHaveText(/\d/);
  app = await draw(page, "home", blocks, { extra: { subscription: { show: { end: "hidden" } } } });
  await expect(app.locator(".home-ticks")).toBeVisible();
  await expect(app.locator(".home-marks > .is-end")).toHaveCount(0);
});

test("«What the subscription shows» says when the traffic has no place", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance&lang=ru");
  await page.locator(".appearance-library [data-theme-create]").click();
  const create = page.locator(".theme-create-dialog");
  await create.locator('.cb-option[data-value="dark"]').click();
  await create.locator("[data-theme-name]").fill("Parts");
  await create.locator("[data-create]").click();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  const why = page
    .locator('[data-section="subscription-parts"]')
    .getByText("Его блок скрыт", { exact: false });
  await expect(why).toHaveCount(0);
  for (const type of ["traffic", "premium_traffic"])
    await page.locator(`[data-toggle="${type}"]`).first().click();
  // The core's card shows neither, a view of the theme the regular one, «Compact» both.
  await expect(why).toHaveCount(2);
  await page.locator('[data-expand="subscription"]').click();
  const view = page.locator('[data-panel="subscription"] [data-kind="variant"]');
  await view.locator('[data-value="ring"]').click();
  await expect(why).toHaveCount(1);
  await view.locator('[data-value="compact"]').click();
  await expect(why).toHaveCount(0);
});

/** The words of a card its glass figure lies on; the file has clear corners. */
function underFigure(card: HTMLElement | SVGElement): string[] {
  const figure = card.querySelector(".glass-figure.is-standing")!.getBoundingClientRect();
  const [x, y] = [figure.width * 0.12, figure.height * 0.1];
  const found: string[] = [];
  const texts = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    if (!text.textContent!.trim() || !text.parentElement!.checkVisibility()) continue;
    const range = document.createRange();
    range.selectNodeContents(text);
    for (const line of range.getClientRects())
      if (
        Math.min(line.right, figure.right - x) - Math.max(line.left, figure.left + x) > 1 &&
        Math.min(line.bottom, figure.bottom - y) - Math.max(line.top, figure.top + y) > 1
      )
        found.push(text.textContent!.trim());
  }
  return found;
}

test("the box keeps its words whole in half a small phone and a wide font", async ({ page }) => {
  await openPreview(page, { width: 320, height: 900 }, "app/?gift_demo=several&");
  for (const ui of ["mono", "unbounded"]) {
    const app = await draw(page, "bonuses", [{ type: "gifts", variant: "box", phone_width: 3 }], {
      theme: { style: { type: { ui } } },
    });
    const past = () =>
      app.locator(".gift-box").evaluate((card) => {
        const edge = card.getBoundingClientRect().right - 4;
        return [...card.querySelectorAll(".fact-list span, .gift-box-others span, strong")]
          .filter((node) => {
            const range = document.createRange();
            range.selectNodeContents(node);
            return range.getBoundingClientRect().right > edge;
          })
          .map((node) => node.textContent);
      });
    await expect.poll(past, { message: ui }).toEqual([]);
  }
});

test("the figures of «Bonuses» stand clear of the words, the blocks apart or touching", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await openPreview(page, { width: 390, height: 900 });
  for (const [size, widths] of [
    [320, [6, 3]],
    [390, [6, 3]],
    [768, [6]],
    [1280, [6, 4, 3, 2]],
  ] as const) {
    await page.setViewportSize({ width: size, height: 900 });
    for (const width of widths)
      for (const spacing of [{}, { gap: 0 }])
        for (const type of [{}, { ui: "mono" }]) {
          const own = size < 1024 ? { phone_width: width } : { width };
          const blocks = [
            { type: "gifts", variant: "box", ...own },
            { type: "referrals", variant: "offer", ...(size < 1024 ? {} : own) },
          ];
          const app = await draw(page, "bonuses", blocks, {
            theme: { style: { type } },
            extra: { spacing },
          });
          for (const card of [".gift-box", ".referral-offer"])
            await expect
              .poll(() => app.locator(card).evaluate(underFigure), {
                message: `${card} ${size} ${width} ${JSON.stringify([spacing, type])}`,
              })
              .toEqual([]);
        }
  }
});
