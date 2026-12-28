import { expect, test, type FrameLocator, type Page } from "@playwright/test";
import { SCREEN_PRESETS } from "../src/lib/admin/themeScreenPresets";
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import { BUILDER_HOME_SUBSCRIPTION_PARTS } from "../src/lib/theme/builder";
import { HOME_SUBSCRIPTION_VARIANTS } from "../src/lib/theme/homeComposition";
import { DEFAULT_DARK_THEME } from "../src/lib/webapp/previewMock/themes";

// The air of the blocks a theme arranges: in every ready layout nothing touches its
// neighbour, and a block uses the width it was given instead of leaving a hollow. The
// cabinet is drawn through the editor's preview channel with the draft of a theme.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1440, height: 1000 };
const SCREENS = { bonuses: "invite", settings: "settings", support: "support" } as const;
/** Closer than this two things read as one. */
const TOUCHING = 5.5;

async function show(
  page: Page,
  screen: string,
  cabinet: Record<string, unknown>,
  { size = DESKTOP, mock = "" } = {},
  style: Record<string, unknown> = {}
): Promise<FrameLocator> {
  await page.setViewportSize(size);
  await page.route("**/spacing-host.html", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0">
<iframe src="/demo/runtime/app/?preview=builder${mock ? `&mock=${mock}` : ""}" style="border:0;width:${size.width}px;height:${size.height}px;display:block"></iframe>
<script>window.ready=false;addEventListener("message",(e)=>{if(e.data&&e.data.type==="minishop:builder-preview-ready")window.ready=true;});</script></body></html>`,
    })
  );
  await page.goto("/demo/runtime/spacing-host.html");
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
  const builder = {
    schema_version: 1,
    theme_api: 2,
    based_on: "dark",
    style,
    screens: { cabinet },
  };
  const entry = builderThemeEntry("spacing", builder as never, DEFAULT_DARK_THEME);
  await page.evaluate(
    (data) => document.querySelector("iframe")!.contentWindow!.postMessage(data, location.origin),
    {
      type: "minishop:builder-preview",
      key: "spacing",
      catalog: { default_theme: "spacing", themes: [DEFAULT_DARK_THEME, entry] },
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

/** Pairs of neighbours of a screen's blocks closer than `TOUCHING`, or over each other. */
async function touching(app: FrameLocator, root: string): Promise<string[]> {
  return app.locator(root).evaluate((node, limit) => {
    type Thing = { node: Element; rect: DOMRect; solid: boolean; name: string };
    const things: Thing[] = [];
    // Rows of one list share their line, tabs their track, a conversation its own rhythm; a
    // letter stands in its envelope (theme-bonuses.spec.ts looks at its words), the rows of
    // «Settings» are looked at in theme-settings-views.spec.ts.
    const own =
      ".settings-row, .settings-value-row, .settings-foot, .settings-segments, .settings-channel-switch, " +
      ".support-status-tabs-list, .ticket-message-list, .referral-letter";
    const solid =
      '.btn:not(.btn-ghost), .input, .progress, [role="switch"], [data-part-base="card"]';
    const add = (element: Element, rect: DOMRect, isSolid: boolean) => {
      if (rect.width > 2 && rect.height > 2)
        things.push({
          node: element,
          rect,
          solid: isSolid,
          name: (element.textContent || element.className || "").trim().slice(0, 30),
        });
    };
    for (const element of node.querySelectorAll(solid))
      if (!element.closest(own)) add(element, element.getBoundingClientRect(), true);
    const texts = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let text = texts.nextNode(); text; text = texts.nextNode()) {
      const element = text.parentElement!;
      if (!text.textContent?.trim() || element.closest(`${own}, .btn`)) continue;
      // A title kept for screen readers alone is not on the screen.
      let hidden: Element | null = element;
      while (hidden && getComputedStyle(hidden).clipPath !== "inset(50%)")
        hidden = hidden.parentElement;
      if (hidden) continue;
      const range = document.createRange();
      range.selectNodeContents(text);
      add(element, range.getBoundingClientRect(), false);
    }
    const found: string[] = [];
    for (const a of things)
      for (const b of things) {
        if (a === b || a.node.contains(b.node) || b.node.contains(a.node)) continue;
        if (!a.solid && !b.solid) continue;
        const across = Math.min(a.rect.right, b.rect.right) - Math.max(a.rect.left, b.rect.left);
        const along = Math.min(a.rect.bottom, b.rect.bottom) - Math.max(a.rect.top, b.rect.top);
        // What is not beside the other on one line and not over it in one column is apart.
        const near = Math.max(-across, -along);
        if (Math.max(across, along) > 4 && near < limit)
          found.push(`${near.toFixed(1)} px: «${a.name}» — «${b.name}»`);
      }
    return found;
  }, TOUCHING);
}

for (const [screen, tab] of Object.entries(SCREENS))
  for (const preset of SCREEN_PRESETS[screen as keyof typeof SCREENS])
    test(`${screen}, «${preset.id}»: nothing touches its neighbour`, async ({ page }) => {
      const layout = {
        blocks: preset.blocks,
        ...(preset.desktop ? { desktop: { blocks: preset.desktop } } : {}),
      };
      for (const size of [PHONE, DESKTOP]) {
        const app = await show(page, tab, { [screen]: layout }, { size });
        const grid = `.screen-grid[data-screen="${screen}"]`;
        await expect(app.locator(`${grid} [data-part-base="card"]`).first()).toBeVisible();
        await expect.poll(() => touching(app, grid), { message: `${size.width}` }).toEqual([]);
      }
    });

test("the subscription in a third of a computer's row: every view fits it", async ({ page }) => {
  for (const variant of HOME_SUBSCRIPTION_VARIANTS) {
    const app = await show(
      page,
      "home",
      { home: { blocks: [{ type: "subscription", variant, width: 2 }] } },
      { mock: "theme-home" }
    );
    const cell = '.home-cell[data-block="subscription"]';
    await expect(app.locator(`${cell} .btn`).first()).toBeVisible();
    await expect.poll(() => touching(app, cell), { message: variant }).toEqual([]);
  }
});

test("a block takes the place of a neighbour with nothing to show", async ({ page }) => {
  // The demo's shop has no buttons of its own menu: «Menu» is empty.
  const rows = {
    blocks: [
      { type: "general", width: 3 },
      { type: "menu", width: 3 },
    ],
  };
  let app = await show(page, "settings", { settings: rows });
  const cell = app.locator('.screen-cell[data-block="general"]');
  const grid = (await app.locator(".screen-grid").boundingBox())!;
  await expect(app.locator('.screen-cell[data-block="menu"]')).toBeHidden();
  expect((await cell.boundingBox())!.width).toBeGreaterThan(grid.width - 2);
  // Alone in its row by the theme's own choice, it keeps the width it was given.
  const alone = { blocks: [{ type: "general", width: 3 }, { type: "account" }] };
  app = await show(page, "settings", { settings: alone });
  await expect(cell).toBeVisible();
  expect((await cell.boundingBox())!.width).toBeLessThan(grid.width / 2);
});

/** The screens a theme lays out: the preview's address and the settings' key. */
const LAID_OUT = {
  home: { screen: "home", mock: "theme-home" },
  devices: { screen: "devices", mock: "devices" },
  bonuses: { screen: "invite", mock: "" },
  settings: { screen: "settings", mock: "" },
  support: { screen: "support", mock: "" },
} as const;

const SCREEN = "main:is(.content, .home-layout)";
/** What stands in what, in order: every part and button with the part it is in. */
const arrangement = (app: FrameLocator) =>
  app.locator(SCREEN).evaluate((main) =>
    [...main.querySelectorAll("[data-part], [data-webapp-action]")]
      .filter((node) => node.checkVisibility())
      .map((node) => {
        const name = (it: Element | null | undefined) =>
          it?.getAttribute("data-webapp-action") || it?.getAttribute("data-part") || "";
        return `${name(node.parentElement?.closest("[data-part]"))} > ${name(node)}`;
      })
      // The rows of one list are as many as its data.
      .filter((item, index, all) => index === 0 || item !== all[index - 1])
      // Nothing is said that the core does not say.
      // (the times of the demo's devices follow the clock).
      .concat((main as HTMLElement).innerText.replace(/\d\d:\d\d/g, "").split(/\s*\n\s*/))
  );

for (const [key, { screen, mock }] of Object.entries(LAID_OUT))
  for (const size of [PHONE, DESKTOP])
    test(`${key} at ${size.width}: the spacing and the place leave the blocks where they are`, async ({
      page,
    }) => {
      let app = await show(page, screen, {}, { size, mock });
      await expect(app.locator(`${SCREEN} [data-part-base="card"]`).first()).toBeVisible();
      let core: string[] = [];
      await expect
        .poll(async () => {
          const before = core.join();
          core = await arrangement(app);
          return core.length > 2 && core.join() === before;
        })
        .toBe(true);
      for (const settings of [
        { spacing: { gap: 0 } },
        { spacing: { gap: 40 } },
        { spacing: { pad: 0 } },
        { spacing: { top: 40 } },
        { align: "start" },
        { align: "center" },
        { align: "end" },
      ]) {
        app = await show(page, screen, { [key]: settings }, { size, mock });
        await expect
          .poll(() => arrangement(app), { message: JSON.stringify(settings) })
          .toEqual(core);
      }
    });

test("«Buy devices» stays in the card of the places until the theme moves it", async ({ page }) => {
  const options = { size: PHONE, mock: "devices" };
  const inCard = '[data-part="devices.summary"] [data-webapp-action="open-device-topup"]';
  const button = '[data-webapp-action="open-device-topup"]';
  // A look of the places writes the whole list in the core's order: nothing is moved.
  const list = (first: object) => [first, { type: "topup" }, { type: "list" }];
  for (const blocks of [
    list({ type: "summary", variant: "segments" }),
    list({ type: "summary", outline: { color: "#ff5a1f", width: 2 } }),
  ]) {
    const app = await show(page, "devices", { devices: { blocks } }, options);
    await expect(app.locator(inCard)).toBeVisible();
    await expect(app.locator(button)).toHaveCount(1);
  }
  const app = await show(
    page,
    "devices",
    { devices: { blocks: [{ type: "topup" }, { type: "summary" }, { type: "list" }] } },
    options
  );
  await expect(app.locator(button)).toBeVisible();
  await expect(app.locator(inCard)).toHaveCount(0);
});

test("without a gap the blocks are one surface: one line between two, corners outside", async ({
  page,
}) => {
  for (const { screen, mock } of Object.values(LAID_OUT)) {
    const key = Object.entries(LAID_OUT).find(([, it]) => it.screen === screen)![0];
    const app = await show(page, screen, { [key]: { spacing: { gap: 0 } } }, { size: PHONE, mock });
    const joined = app.locator(`${SCREEN} [data-join]`);
    await expect(joined.first(), key).toBeVisible();
    const wrong = () =>
      joined.evaluateAll((nodes) => {
        const boxes = nodes
          .map((node) => ({ node, box: node.getBoundingClientRect() }))
          .sort((a, b) => a.box.top - b.box.top);
        return boxes.slice(1).flatMap(({ node, box }, index) => {
          const above = boxes[index].box;
          const style = getComputedStyle(node);
          const side = box.left > above.right - 4 || box.right < above.left + 4;
          // The next one lies on the line of the one above, with square corners there.
          if (side || !node.getAttribute("data-join")!.includes("top")) return [];
          const near = Math.abs(above.bottom - box.top - 1) < 0.6;
          return near && parseFloat(style.borderTopLeftRadius) === 0
            ? []
            : [`${node.className}: ${above.bottom - box.top}, ${style.borderTopLeftRadius}`];
        });
      });
    await expect.poll(wrong, key).toEqual([]);
  }
});

// «What the subscription shows»: every part goes when it is hidden, in every view and in the
// blocks of the traffic beside it (webapp/home/views/homeSays.ts).
for (const variant of HOME_SUBSCRIPTION_VARIANTS)
  test(`the subscription as «${variant}»: a hidden part is gone`, async ({ page }) => {
    const words = async (show: Record<string, string>) => {
      const app = await drawView(page, variant, show);
      const cells = app.locator(
        '.home-cell:is([data-block="subscription"], [data-block="traffic"], [data-block="premium_traffic"])'
      );
      const text = async () => (await cells.allInnerTexts()).join("\n");
      let last = await text();
      await expect
        .poll(async () => {
          const before = last;
          last = await text();
          return last.length > 20 && last === before;
        })
        .toBe(true);
      return last;
    };
    const all = await words({});
    for (const part of BUILDER_HOME_SUBSCRIPTION_PARTS)
      expect(await words({ [part]: "hidden" }), part).not.toBe(all);
  });

const drawView = (page: Page, variant: string, parts: Record<string, string>) =>
  show(
    page,
    "home",
    { home: { blocks: [{ type: "subscription", variant }], subscription: { show: parts } } },
    { size: PHONE, mock: "theme-home" }
  );

test("a computer's full home: the mark on the screen, the top never under the bottom", async ({
  page,
}) => {
  const size = { width: 1440, height: 900 };
  const tops: number[] = [];
  for (const align of ["start", "center", "end"]) {
    const app = await show(page, "home", { home: { align } }, { size, mock: "theme-home" });
    const first = app.locator(".home-bottom");
    await expect(app.locator('.home-cell[data-block="traffic"]')).toBeVisible();
    // The mark stands inside its row, the name over the first block.
    await expect
      .poll(async () => (await app.locator(".home-logo-slot").boundingBox())!.y, align)
      .toBeGreaterThanOrEqual(0);
    // Measured once the screen has settled.
    let top = -1;
    await expect
      .poll(async () => {
        const before = top;
        top = (await first.boundingBox())?.y ?? -1;
        return top > 0 && top === before;
      })
      .toBe(true);
    const name = (await app.locator(".home-brand h1").boundingBox())!;
    expect(name.y + name.height, align).toBeLessThanOrEqual(top);
    tops.push(top);
  }
  expect(tops[0]).toBeLessThanOrEqual(tops[2] + 2);
});

test("a computer's home stands at the top, in the middle, at the bottom", async ({ page }) => {
  const size = { width: 1440, height: 1100 };
  // Few blocks: the screen has free height to give.
  const off = ["traffic", "premium_traffic", "devices", "offers", "server_status"];
  const blocks = [{ type: "subscription" }, ...off.map((type) => ({ type, hidden: true }))];
  const tops: number[] = [];
  for (const align of ["start", "center", "end"]) {
    const app = await show(page, "home", { home: { align, blocks } }, { size, mock: "theme-home" });
    const card = app.locator('.home-cell[data-block="subscription"]');
    await expect(card).toBeVisible();
    let top = -1;
    await expect
      .poll(async () => {
        const before = top;
        top = (await card.boundingBox())?.y ?? -1;
        return top > 0 && top === before;
      })
      .toBe(true);
    tops.push(top);
    // The mark is never above the screen.
    const mark = await app.locator(".home-brand").boundingBox();
    expect(mark!.y, align).toBeGreaterThanOrEqual(0);
  }
  expect(tops[1] - tops[0]).toBeGreaterThan(12);
  expect(tops[2] - tops[1]).toBeGreaterThan(12);
});

const THIRDS = {
  devices: { screen: "devices", mock: "devices", types: ["summary", "topup", "list"] },
  bonuses: { screen: "invite", mock: "", types: ["gifts", "codes", "referrals"] },
  support: { screen: "support", mock: "", types: ["start", "help", "list"] },
} as const;
for (const [key, { screen, mock, types }] of Object.entries(THIRDS))
  test(`${key}: a third of a row at 1024 keeps its words whole`, async ({ page }) => {
    const blocks = types.map((type) => ({ type, width: 2 }));
    const size = { width: 1024, height: 900 };
    const app = await show(page, screen, { [key]: { blocks } }, { size, mock });
    await expect(
      app.locator(`${SCREEN} .screen-cell [data-part-base="card"]`).first()
    ).toBeVisible();
    // Words of four letters and more broken in the middle, and what stands out of its card.
    const broken = () =>
      app.locator(SCREEN).evaluate((main) => {
        const found: string[] = [];
        const range = document.createRange();
        const texts = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
        for (let node = texts.nextNode(); node; node = texts.nextNode()) {
          const parent = node.parentElement!;
          if (!parent.checkVisibility() || parent.closest("code, input, [title]")) continue;
          for (const word of (node.textContent || "").matchAll(/[\p{L}]{4,}/gu)) {
            range.setStart(node, word.index);
            range.setEnd(node, word.index + word[0].length);
            if (new Set([...range.getClientRects()].map((it) => Math.round(it.top))).size > 1)
              found.push(`broken: ${word[0]}`);
            const card = parent.closest('[data-part-base="card"]')?.getBoundingClientRect();
            const box = range.getBoundingClientRect();
            if (card && box.width && (box.right > card.right + 1 || box.left < card.left - 1))
              found.push(`outside: ${word[0]}`);
          }
        }
        return found;
      });
    await expect.poll(broken).toEqual([]);
  });

test("an icon button stays a square at any height of the buttons", async ({ page }) => {
  const app = await show(
    page,
    "devices",
    {},
    { size: PHONE, mock: "devices" },
    {
      buttons: { height: 64 },
    }
  );
  const square = app.locator(`${SCREEN} [data-part-base="button"].btn-square`).first();
  const wide = app.locator(`${SCREEN} [data-part-base="button"].btn-primary`).first();
  await expect.poll(async () => (await wide.boundingBox())?.height).toBe(64);
  const box = (await square.boundingBox())!;
  expect(Math.abs(box.width - box.height)).toBeLessThan(1);
});

for (const width of [360, 390, 430])
  test(`a wide font keeps the names of the menu whole at ${width}`, async ({ page }) => {
    const size = { width, height: 844 };
    const app = await show(
      page,
      "home",
      {},
      { size, mock: "theme-home" },
      {
        type: { ui: "unbounded" },
      }
    );
    const names = app.locator(".bottom-nav .bottom-nav-label");
    await expect(names.first()).toBeAttached();
    await expect
      .poll(() =>
        names.evaluateAll((nodes) =>
          nodes
            .filter((node) => node.checkVisibility() && node.scrollWidth > node.clientWidth + 1)
            .map((node) => node.textContent)
        )
      )
      .toEqual([]);
  });

test("the buttons of the invitation hold their words and icons on a small phone", async ({
  page,
}) => {
  const size = { width: 320, height: 760 };
  for (const type of [{}, { ui: "unbounded" }]) {
    const bonuses = { blocks: [{ type: "referrals", variant: "invite" }] };
    const app = await show(page, "invite", { bonuses }, { size }, { type });
    const buttons = app.locator(".referral-envelope .link-actions > .btn");
    await expect(buttons).toHaveCount(3);
    await expect
      .poll(() =>
        buttons.evaluateAll((nodes) =>
          nodes
            .filter((node) => {
              const icon = node.querySelector("svg")!.getBoundingClientRect();
              const box = node.getBoundingClientRect();
              const text = document.createRange();
              text.selectNodeContents(node);
              const words = text.getBoundingClientRect();
              return icon.width < 16 || words.left < box.left || words.right > box.right;
            })
            .map((node) => node.textContent?.trim())
        )
      )
      .toEqual([]);
  }
});

test("the balance is on the screen once: the theme's block stands for the subscription's", async ({
  page,
}) => {
  const block = (extra: object = {}) => ({
    home: { blocks: [{ type: "subscription" }, { type: "balance" }], ...extra },
  });
  const sums = async (cabinet: Record<string, unknown>) => {
    const app = await show(page, "home", cabinet, { size: PHONE, mock: "theme-home" });
    await expect(app.locator(".home-bottom")).toContainText("Стандарт");
    return app.locator(".home-layout").getByText(/1\s284[.,]50/);
  };
  const views = (variant: string) => [{ type: "subscription", variant }, { type: "balance" }];
  await expect(await sums({})).toHaveCount(1);
  await expect(await sums(block())).toHaveCount(1);
  await expect(await sums(block({ blocks: views("scale") }))).toHaveCount(1);
  await expect(await sums(block({ blocks: views("compact") }))).toHaveCount(1);
  // Both when the theme asks for the part of the subscription too.
  await expect(await sums(block({ subscription: { show: { balance: "visible" } } }))).toHaveCount(
    2
  );
});

test("a plugin beside the subscription stays in the compact view a theme chose, not in the shop's", async ({
  page,
}) => {
  const plugin = async (home: Record<string, unknown>, card: string) => {
    const app = await show(page, "home", { home }, { size: PHONE, mock: "theme-home" });
    await expect(app.locator(card)).toBeVisible();
    await expect(app.getByText("1 284.50")).not.toHaveCount(0);
    return app.getByText("Демо-плагин · Баннер");
  };
  // The shop's «Compact home», moved into its theme: as it was before the editor.
  await expect(await plugin({ subscription: { view: "compact" } }, ".compact-home")).toHaveCount(0);
  const blocks = [{ type: "subscription", variant: "compact" }];
  await expect(await plugin({ blocks }, '[data-view="compact"]')).toHaveCount(1);
});

test("the hint of a reply is one line in the conversation of a theme, as it was elsewhere", async ({
  page,
}) => {
  const wrap = async (cabinet: Record<string, unknown>, open = false) => {
    const app = await show(page, "support", cabinet, { size: { width: 320, height: 760 } });
    if (open) await app.locator(".ticket-list button").first().click();
    const field = app.locator(".ticket-composer .ProseMirror p.is-editor-empty").first();
    await expect(field).toBeVisible();
    return field.evaluate((node) => getComputedStyle(node, "::before").whiteSpace);
  };
  const blocks = ["chat", "start", "list"].map((type) => ({ type }));
  expect(await wrap({ support: { blocks } })).toBe("nowrap");
  expect(await wrap({}, true)).not.toBe("nowrap");
});
