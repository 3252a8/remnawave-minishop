import { expect, test, type Page } from "@playwright/test";
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import { DEFAULT_DARK_THEME } from "../src/lib/webapp/previewMock/themes";

// A theme and the blocks of plugins (docs/features/theme-contract.md, «Блоки плагинов»):
// the wrapper of a block is a part, the theme's frame lies on the cards the plugin marks
// or draws as the Core's, and a block that paints itself stays as the plugin drew it.

const DIGEST = "a".repeat(64);
const MODULE = `
const draw = {
  core: '<article class="card">Core card</article>',
  marked: '<div class="mine" data-part-base="card">Marked</div>',
  own: '<div class="mine">Own colours</div>',
  // The shapes real plugins draw their entries in: they know the width of the screen alone.
  entry: '<article class="card row"><i class="icon"></i><div class="copy"><h2>Колесо призов</h2><p>Призы и билеты на ежемесячный розыгрыш</p></div><button class="btn btn-secondary go">Открыть <svg width="16" height="16"></svg></button></article>',
  friends: '<div><article class="card row"><i class="icon"></i><div class="copy"><h2>Друзья<span class="mark">новое</span></h2><p>Пригласительная ссылка и прочее</p></div><button class="btn btn-secondary go"><svg width="16" height="16"></svg></button></article></div>',
  strip: '<button class="strip"><span class="icon"></span><span class="copy"><strong>Бонусная программа «Сигнал»</strong><small>Гость · ещё 150 опыта до «Абонент»</small></span><span class="arrow"><svg width="18" height="18"></svg></span></button>',
  holiday: '<a class="strip" href="#x"><span class="icon"></span><span class="copy"><strong class="any">Новогодний календарь</strong><small>Сегодня можно забрать подарок</small></span><span class="arrow"><svg width="18" height="18"></svg></span></a>',
};
export function mountView(view, target, props) { target.innerHTML = draw[view] || '<p>' + view + '</p>'; return target; }
export function updateView() {}
export function unmountView(target) { target.innerHTML = ''; }
`;
const STYLE = `.mine { padding: 12px; border: 1px solid #123456; border-radius: 5px; background: #223344; }
.row { display: grid; grid-template-columns: 50px minmax(0, 1fr); align-items: center; gap: 14px; }
.row .icon { width: 50px; height: 50px; } .copy { min-width: 0; } .copy h2 { margin: 0; font-size: 17px; }
.copy p { margin: 6px 0 0; font-size: 13px; } .go { grid-column: 1 / -1; width: 100%; white-space: nowrap; }
@media (min-width: 521px) { .row { grid-template-columns: 50px minmax(0, 1fr) auto; } .go { grid-column: auto; width: auto; } }
.mark { display: inline-block; margin-left: 8px; padding: 2px 8px; border: 1px solid; border-radius: 99px; font-size: 11px; }
.strip { display: grid; grid-template-columns: auto minmax(0, 1fr) 18px; align-items: center; gap: 10px; box-sizing: border-box; width: 100%; padding: 10px 12px; border: 1px solid; text-align: left; }
.strip .icon { width: 30px; height: 30px; } .strip .copy { display: grid; } .strip strong { overflow: hidden; font-size: 13.5px; text-overflow: ellipsis; white-space: nowrap; }
.strip .any { overflow-wrap: anywhere; white-space: normal; }
.strip small { display: -webkit-box; overflow: hidden; font-size: 12px; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }`;

type Theme = {
  looks?: Record<string, string>;
  tokens?: Record<string, string>;
  layout?: Record<string, unknown>;
  /** More views of the plugin, and what the customer's subscription is. */
  views?: Record<string, string>[];
  subscription?: Record<string, unknown>;
};

const HOST = "/demo/runtime/theme-plugins-host.html";

/** The cabinet over a shop's API with one plugin; `address` opens another page of it. */
async function cabinet(page: Page, theme: Theme, address = "/demo/runtime/home") {
  // The page of a shop carries the themes from its first frame, as the server writes it.
  const catalog = {
    default_theme: "plugins",
    themes: [
      {
        key: "plugins",
        names: { ru: "Plugins" },
        enabled: true,
        active_variant: "dark",
        tokens: { color_scheme: "dark", ...theme.tokens },
        looks: theme.looks || {},
        layout: theme.layout,
      },
    ],
  };
  await page.route("**/demo/runtime/**", async (route) => {
    if (route.request().url().endsWith(HOST)) return route.fallback();
    if (route.request().resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const body = (await response.text()).replace(
      "</head>",
      `<script id="webapp-config" type="application/json">${JSON.stringify({
        title: "Test shop",
        themesCatalog: catalog,
      })}</script></head>`
    );
    await route.fulfill({ response, body });
  });
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/index.js"))
      return route.fulfill({ contentType: "text/javascript", body: MODULE });
    if (path.endsWith("/style.css"))
      return route.fulfill({ contentType: "text/css", body: `@layer core.base { ${STYLE} }` });
    let response: Record<string, unknown> = { ok: true };
    if (path === "/api/auth/session")
      response = { ok: true, authenticated: true, csrf_token: "fixture-csrf" };
    if (path === "/api/me")
      response = {
        ok: true,
        user: {
          id: 42,
          language_code: "ru",
          // The editor's preview is the admin's own cabinet.
          is_admin: address === HOST,
        },
        settings: { my_devices_enabled: true },
        subscription: theme.subscription ?? { active: true, max_devices: 5 },
        plans: [],
        payment_methods: [],
        referral: {},
        themes_catalog: catalog,
      };
    if (path === "/api/gifts") response = { ok: true, enabled: false, gifts: [] };
    if (path === "/api/extensions/runtime") {
      if (address.endsWith("?slow")) await page.waitForTimeout(2500);
      const assets = `/api/extensions/assets/sample/${DIGEST}`;
      response = {
        ok: true,
        generation: 1,
        plugins: [
          {
            id: "sample",
            digest: DIGEST,
            entry: `${assets}/index.js`,
            // As the server names it (extension_runtime.py).
            styles: [`${assets}/style.css?layers=1`],
            views: ["core", "marked", "own"]
              .map((view, order) => ({
                id: `${view}-card`,
                view,
                label: view,
                order,
                target: "user.home.subscription",
                placement: "before",
              }))
              .concat(
                { id: "page", view: "own", target: "page" } as never,
                (theme.views ?? []) as never
              ),
          },
        ],
      };
    }
    await route.fulfill({ json: response });
  });
  await page.goto(address);
}

const block = (view: string) => `[data-part="plugin.sample.${view}"] .plugin-host > *`;

const frame = (page: Page, view: string) =>
  page.locator(block(view)).evaluate((node) => {
    const style = getComputedStyle(node);
    return [style.borderTopWidth, style.borderTopLeftRadius, style.backgroundColor].join(" ");
  });

const FRAMED: Theme = {
  looks: { border_width: "own", radius: "roles" },
  tokens: { "--radius-card": "27px", "--theme-border-width": "3px" },
};

test("the theme's frame lies on the cards of plugins, not on their own drawings", async ({
  page,
}) => {
  await cabinet(page, FRAMED);
  await expect(page.locator(block("own"))).toBeVisible();
  expect(await frame(page, "core")).toMatch(/^3px 27px /);
  expect(await frame(page, "marked")).toMatch(/^3px 27px /);
  expect(await frame(page, "own")).toBe("1px 5px rgb(34, 51, 68)");
});

test("the outline of a block lies on the card of the plugin, not on the box around it", async ({
  page,
}) => {
  const views = ["core", "friends", "own"];
  const names = views.map((view) => `plugin.sample.${view}`);
  const own = { color: "#ffcc33", width: 2, halo: 3, tint: true };
  await cabinet(page, {
    ...FRAMED,
    layout: {
      home: {
        order: ["subscription", ...names],
        outline: Object.fromEntries(names.map((name) => [name, own])),
      },
    },
    views: [
      {
        id: "friends-card",
        view: "friends",
        label: "friends",
        target: "user.home.subscription",
        placement: "before",
      },
    ],
  });
  const lined = (view: string) =>
    page
      .locator(`[data-block="plugin.sample.${view}"][data-outline]`)
      .evaluate((cell) =>
        [cell, ...cell.querySelectorAll("*")]
          .filter((node) => getComputedStyle(node).outlineStyle === "solid")
          .map((node) => [node.className.split(" ")[0], getComputedStyle(node).borderTopLeftRadius])
      );
  await expect.poll(() => lined("core")).toEqual([["card", "27px"]]);
  // The plugin may keep its card in a box of its own.
  await expect.poll(() => lined("friends")).toEqual([["card", "27px"]]);
  // A block that marks no card has the line around the whole of it.
  await expect.poll(() => lined("own")).toEqual([["extension-content", expect.any(String)]]);
});

test("a theme without settings leaves the blocks of plugins as they were", async ({ page }) => {
  await cabinet(page, {});
  await expect(page.locator(block("own"))).toBeVisible();
  const shown = await Promise.all(["core", "marked", "own"].map((view) => frame(page, view)));
  await page.evaluate(() => {
    for (const node of document.querySelectorAll(".plugin-host > [data-part-base]"))
      node.removeAttribute("data-part-base");
  });
  const bare = await Promise.all(["core", "marked", "own"].map((view) => frame(page, view)));
  expect(shown).toEqual(bare);
  expect(bare[1]).toBe(bare[2]);
});

test("the points of «Settings» stay in their blocks in every view", async ({ page }) => {
  const at = (view: string, target: string) => ({
    id: `${view}-settings`,
    view,
    label: view,
    order: "0",
    target,
    placement: "before",
  });
  const views = [at("entry", "user.settings.profile"), at("strip", "user.settings.codes")];
  const inside = (type: string, view: string) =>
    page.locator(`[data-block="${type}"] ${block(view)}`);
  for (const [profile, codes] of [
    ["line", "line"],
    ["pass", "ticket"],
  ]) {
    const layout = {
      settings: { order: ["codes", "profile", "account"], variant: { profile, codes } },
    };
    await cabinet(page, { layout, views }, "/demo/runtime/settings");
    await expect(inside("profile", "entry")).toBeVisible();
    await expect(inside("codes", "strip")).toBeVisible();
    await expect(page.locator(`.settings-${profile}`)).toBeVisible();
    // A customer who is no administrator has no row of one.
    await expect(page.locator(".settings-admin-block")).toHaveCount(0);
  }
});

test("a view of «Settings» and a block of a plugin share a row", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const entry = {
    id: "entry-settings",
    view: "entry",
    label: "entry",
    order: "0",
    target: "user.settings.profile",
    placement: "before",
  };
  for (const [type, variant] of [
    ["profile", "line"],
    ["account", "panel"],
    ["account", "channels"],
    ["look", "scenes"],
  ]) {
    const plugin = "plugin.sample.entry";
    const layout = {
      settings: {
        order: [type, plugin],
        width: { [type]: 3, [plugin]: 3 },
        variant: { [type]: variant },
      },
    };
    await cabinet(page, { layout, views: [entry] }, "/demo/runtime/settings");
    await expect(page.locator(block("entry"))).toBeVisible();
    const cell = page.locator(`.screen-cell[data-block="${type}"]`);
    await expect(cell.locator(".card").first()).toBeVisible();
    // Both in one frame: the screen may still be coming in.
    const [own, other] = await page.locator(".screen-cell").evaluateAll(
      (cells, names) =>
        names.map((name) => {
          const node = cells.find((item) => (item as HTMLElement).dataset.block === name)!;
          const { x, y, width } = node.getBoundingClientRect();
          return { x, y, width };
        }),
      [type, plugin]
    );
    expect(Math.abs(own.y - other.y), variant).toBeLessThan(1);
    expect(Math.abs(own.width - other.width), variant).toBeLessThan(2);
    expect(other.x).toBeGreaterThan(own.x + own.width);
    expect(await cell.evaluate((node) => node.scrollWidth - node.clientWidth)).toBeLessThan(1);
  }
});

const HIDE = (...views: string[]) => ({
  plugins: { home: { hidden: views.map((view) => `plugin.sample.${view}`) } },
});

test("a hidden block starts neither its module nor its place; the page still opens", async ({
  page,
}) => {
  const modules: string[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/index.js") && request.url().includes("/extensions/assets/"))
      modules.push(request.url());
  });
  await cabinet(page, { layout: HIDE("core", "marked", "own") });
  await expect(page.locator('[data-part="home.subscription"]')).toBeVisible();
  // Longer than the wait for an idle browser, which fetches the modules ahead.
  await page.waitForTimeout(3500);
  await expect(page.locator(".extension-content")).toHaveCount(0);
  expect(modules).toEqual([]);
  // The home screen is the Core's own still: hiding a plugin arranges nothing.
  await expect(page.locator("[data-composed]")).toHaveCount(0);
  await page.goto("/demo/runtime/extensions/sample/page");
  await expect(page.locator(".plugin-host .mine")).toBeVisible();
  // Hidden after a start that remembered three places: only two are kept for the list.
  await cabinet(page, {});
  await page.waitForTimeout(1500);
  await cabinet(page, { layout: HIDE("core") }, "/demo/runtime/home?slow");
  await expect(page.locator(".extension-slot-reserve")).toHaveCount(2);
  await expect(page.locator(block("own"))).toBeVisible();
});

test("a block of a plugin stands in the theme's list, the others where they were", async ({
  page,
}) => {
  const list = ["subscription", "plugin.sample.core", "traffic", "actions", "plugin.gone.card"];
  const top = (locator: string) =>
    page.locator(locator).evaluate((node) => Math.round(node.getBoundingClientRect().top));
  const bottom = (locator: string) =>
    page.locator(locator).evaluate((node) => Math.round(node.getBoundingClientRect().bottom));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1280, height: 900 });
  await cabinet(page, { layout: { home: { order: list, width: { "plugin.sample.core": 3 } } } });
  await expect(page.locator(block("core"))).toBeVisible();
  const cells = page.locator(".home-cell:has(.plugin-host, [data-part])");
  await expect(cells.first()).toHaveAttribute("data-block", "subscription");
  const card = '[data-part="home.subscription"]';
  // The moved block: after the subscription, by the gap alone, half a row wide.
  const gap = (await top(block("core"))) - (await bottom(card));
  expect(gap).toBeGreaterThan(0);
  expect(gap).toBeLessThanOrEqual(12);
  await expect(page.locator('.home-cell[data-block="plugin.sample.core"]')).toHaveAttribute(
    "data-width",
    "3"
  );
  // The others keep the plugin's own place and margins, over the card.
  expect((await top(block("own"))) - (await bottom(block("marked")))).toBeGreaterThan(30);
  expect(await bottom(block("own"))).toBeLessThan(await top(card));
  // A plugin that is gone takes no row.
  await expect(page.locator('[data-block="plugin.gone.card"]')).toBeHidden();

  // The plugin shows it with a subscription: moved, it goes with the card as before.
  const layout = { home: { order: list } };
  await cabinet(page, {
    layout,
    subscription: { active: false, grace_until: "2030-01-01T00:00:00Z" },
  });
  await expect(page.locator('[data-part="home.actions"]')).toBeVisible();
  await page.waitForTimeout(500);
  await expect(page.locator(".plugin-host")).toHaveCount(0);
});

test("a screen another plugin replaces keeps a moved block in its own place", async ({ page }) => {
  const at = (view: string, target: string, placement = "after") => ({
    id: `x-${view}`,
    view,
    target,
    placement,
  });
  const views = [at("extra", "user.home.cards"), at("whole", "user.home.content", "replace")];
  const layout = { home: { order: ["plugin.sample.extra", "subscription"] } };
  await cabinet(page, { views: views.slice(0, 1), layout });
  await expect(page.locator(".home-cell " + block("extra"))).toBeVisible();
  await cabinet(page, { views, layout });
  await expect(page.locator(block("whole"))).toBeVisible();
  await expect(page.locator(".extension-cards " + block("extra"))).toBeVisible();
});

test("the blocks of plugins beside a screen keep the theme's room at its sides", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const views = ["home", "devices"].flatMap((screen) => [
    { id: `${screen}-a`, view: "own", target: `user.${screen}.content`, placement: "before" },
    { id: `${screen}-z`, view: "marked", target: `user.${screen}.cards`, placement: "after" },
  ]);
  const sides = (locator: string) =>
    page.locator(locator).evaluate((node) => {
      const { left, right } = node.getBoundingClientRect();
      return [left, right].map(Math.round);
    });
  for (const pad of [undefined, 32]) {
    const spacing = pad === undefined ? undefined : { spacing: { pad } };
    const theme = { views, layout: { home: spacing, devices: spacing } };
    for (const [screen, card] of [
      ["home", '[data-part="home.subscription"]'],
      ["devices", ".devices-summary-card"],
    ]) {
      await cabinet(page, theme, `/demo/runtime/${screen}`);
      await expect(page.locator(card)).toBeVisible();
      const own = await sides(card);
      if (pad) expect(own[0]).toBe(pad);
      for (const place of [".phone-screen > .extension-content", ".extension-cards"]) {
        await expect(page.locator(`${place} .mine`)).toBeVisible();
        expect(await sides(`${place} .mine`), `${screen} ${place} ${pad}`).toEqual(own);
      }
    }
  }
});

test("the shop's preview hides and shows a plugin's real block at once", async ({ page }) => {
  await page.route(`**${HOST}`, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0"><iframe src="/demo/runtime/home?preview=builder" style="border:0;width:390px;height:844px"></iframe><script>window.ready=false;addEventListener("message",(e)=>{if(e.data&&e.data.type==="minishop:builder-preview-ready")window.ready=true;});</script></body></html>`,
    })
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await cabinet(page, {}, HOST);
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
  const app = page.frameLocator("iframe");
  const send = async (cabinetSettings: object) => {
    const builder = { schema_version: 1, theme_api: 2, screens: { cabinet: cabinetSettings } };
    const entry = builderThemeEntry("draft", builder as never, DEFAULT_DARK_THEME);
    await page.evaluate(
      (data) => document.querySelector("iframe")!.contentWindow!.postMessage(data, location.origin),
      {
        type: "minishop:builder-preview",
        key: "draft",
        catalog: { default_theme: "draft", themes: [DEFAULT_DARK_THEME, entry] },
        css: "",
        variant: "dark",
        screen: "home",
      }
    );
  };
  await send({});
  await expect(app.locator(block("core"))).toBeVisible();
  await send(HIDE("core"));
  await expect(app.locator(block("core"))).toHaveCount(0);
  await expect(app.locator(block("own"))).toBeVisible();
  await send({});
  await expect(app.locator(block("core"))).toBeVisible();
});

test("one of five blocks of «Bonuses» moves, the other four and the core's stay", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const names = ["one", "two", "three", "four", "five"];
  const views = names.map((view) => ({
    id: `${view}-row`,
    view,
    target: "user.invite.gifts",
    placement: "before",
  }));
  const five = names.map((name) => `plugin.sample.${name}`);
  const places = async (layout?: Record<string, unknown>) => {
    await cabinet(page, { views, layout }, "/demo/runtime/invite");
    await expect(page.locator(".plugin-host > *")).toHaveCount(5);
    return page
      .locator('.plugin-host > *, [data-part="bonuses.gifts"]')
      .evaluateAll((nodes) =>
        nodes.map((node) => [node.textContent, Math.round(node.getBoundingClientRect().top)])
      );
  };
  const own = await places();
  // Equal orders stand by their id: five, four, one, three, two.
  expect(own.slice(0, 5).map(([name]) => name)).toEqual(["five", "four", "one", "three", "two"]);
  const last = await places({ bonuses: { order: ["gifts", five[1], "codes", "referrals"] } });
  expect(last.slice(0, 4)).toEqual(own.slice(0, 4));
  expect(last.at(-1)![0]).toBe("two");
  // Between its neighbours: those over it are kept, in their own cells where they were.
  const order = [five[4], five[3], five[1], "gifts", "codes", "referrals"];
  const middle = await places({ bonuses: { order, kept: order.slice(0, 2) } });
  expect(middle.slice(0, 2)).toEqual(own.slice(0, 2));
  expect(middle.slice(2, 5).map(([name]) => name)).toEqual(["two", "one", "three"]);
});

const SHAPES = ["entry", "friends", "strip", "holiday"];

/** What of a block cannot be read: words broken though a line of their own would hold them,
    what is drawn out of the cell, and what is cut off inside it. */
function unread(cell: HTMLElement | SVGElement): string[] {
  const edge = cell.getBoundingClientRect();
  const found = new Set<string>();
  const pen = document.createElement("canvas").getContext("2d")!;
  const texts = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    const element = text.parentElement!;
    if (!element.checkVisibility()) continue;
    const style = getComputedStyle(element);
    pen.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    for (const word of text.textContent!.matchAll(/[^\s\-–—/]+/g)) {
      const range = document.createRange();
      range.setStart(text, word.index);
      range.setEnd(text, word.index + word[0].length);
      const lines = [...range.getClientRects()].filter((rect) => rect.width > 0.5);
      const line = element.closest("p, small, h2, strong, button")!.clientWidth;
      if (
        new Set(lines.map((rect) => Math.round(rect.top))).size > 1 &&
        pen.measureText(word[0]).width <= line
      )
        found.add(`broken: ${word[0]}`);
      if (lines.some((rect) => rect.right > edge.right + 1 || rect.left < edge.left - 1))
        found.add(`outside: ${word[0]}`);
    }
  }
  for (const element of cell.querySelectorAll<HTMLElement>(".plugin-host *")) {
    const rect = element.getBoundingClientRect();
    if (rect.width > 1 && (rect.right > edge.right + 1 || rect.left < edge.left - 1))
      found.add(`outside: ${element.tagName}.${element.className}`);
    const { overflowX, webkitLineClamp } = getComputedStyle(element);
    if (overflowX !== "visible" && element.scrollWidth > element.clientWidth + 1)
      found.add(`cut: ${element.textContent}`);
    if (webkitLineClamp !== "none") found.add(`lines cut: ${element.textContent}`);
  }
  return [...found];
}

for (const [name, size, half] of [
  ["half of a phone", { width: 390, height: 900 }, { phone_width: 3 }],
  ["half of a phone", { width: 360, height: 900 }, { phone_width: 3 }],
  ["half of a phone", { width: 320, height: 900 }, { phone_width: 3 }],
  ["half on a computer", { width: 1280, height: 900 }, { width: 3 }],
  ["a third on a computer", { width: 1280, height: 900 }, { width: 2 }],
  ["a third on a computer", { width: 1024, height: 900 }, { width: 2 }],
] as const)
  test(`the words of a plugin's block are whole in ${name}, ${size.width}`, async ({ page }) => {
    await page.setViewportSize(size);
    await page.emulateMedia({ reducedMotion: "reduce" });
    for (const [screen, target, address] of [
      ["home", "user.home.subscription", "/demo/runtime/home"],
      ["bonuses", "user.invite.gifts", "/demo/runtime/invite"],
    ])
      for (const pad of [0, 24]) {
        const views = SHAPES.map((view) => ({ id: view, view, target, placement: "before" }));
        const own = screen === "home" ? "subscription" : "gifts";
        const blocks = [
          ...SHAPES.map((view) => ({ type: `plugin.sample.${view}`, ...half })),
          { type: own },
        ];
        const builder = {
          schema_version: 1,
          theme_api: 2,
          based_on: "dark",
          style: { spacing: { pad } },
          screens: { cabinet: { [screen]: { blocks } } },
        };
        const { layout } = builderThemeEntry("half", builder as never, DEFAULT_DARK_THEME) as {
          layout: Record<string, unknown>;
        };
        await cabinet(page, { views, layout }, address);
        for (const view of SHAPES) {
          const cell = page.locator(`[data-block="plugin.sample.${view}"]`);
          await expect(cell).toBeVisible();
          expect(await cell.evaluate(unread), `${screen}, pad ${pad}, ${view}`).toEqual([]);
        }
      }
  });

test("a plugin's block of a full row is drawn as the plugin drew it", async ({ page }) => {
  const views = SHAPES.map((view) => ({
    id: view,
    view,
    target: "user.home.subscription",
    placement: "before",
  }));
  // By the block: with a list of the theme's the blocks may stand in another order.
  const drawn = () =>
    page
      .locator(SHAPES.map((view) => block(view) + ", " + block(view) + " *").join())
      .evaluateAll((nodes) =>
        nodes
          .map((node) => {
            const style = getComputedStyle(node);
            const { width, height } = node.getBoundingClientRect();
            return [
              node.closest<HTMLElement>("[data-part^='plugin.']")!.dataset.part,
              ...[node.tagName, width, height, style.display, style.gridTemplateColumns, style.gap],
              ...[style.padding, style.whiteSpace, style.overflowWrap, style.webkitLineClamp],
            ].join("|");
          })
          .sort()
      );
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const size of [
    { width: 390, height: 900 },
    { width: 1280, height: 900 },
  ]) {
    await page.setViewportSize(size);
    await cabinet(page, { views });
    await expect(page.locator(block("entry"))).toBeVisible();
    const own = await drawn();
    // Half of the other device's row says nothing here.
    const other = size.width < 1024 ? { width: 2 } : { phone_width: 3 };
    const names = SHAPES.map((view) => `plugin.sample.${view}`);
    const order = [...["core", "marked", "own"].map((view) => `plugin.sample.${view}`), ...names];
    const each = Object.fromEntries(names.map((name) => [name, Object.values(other)[0]]));
    const home = { order: [...order, "subscription"], [Object.keys(other)[0]]: each };
    await cabinet(page, { views, layout: { home } });
    await expect(page.locator(".home-cell " + block("entry"))).toBeVisible();
    expect(await drawn(), `${size.width}`).toEqual(own);
  }
});

test("the editor's «Order» moves, narrows, hides and returns a block of a plugin", async ({
  page,
}) => {
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  const type = "plugin.demo.banner";
  const row = page.locator(`[data-section="home-order"] [data-block="${type}"]`);
  // The demo runs no plugins: a block with the name stands in the preview.
  const app = page.frameLocator(".cb-editor iframe");
  const stub = app.locator(`[data-part="${type}"]`);
  await expect(stub).toContainText("Демо-плагин · Баннер");
  await expect(app.locator(`.home-cell[data-block="${type}"]`)).toHaveCount(0);
  await row.locator('[data-move="down"]').click();
  const cell = app.locator(`.home-cell[data-block="subscription"] + [data-block="${type}"]`);
  await expect(cell).toContainText("Демо-плагин · Баннер");
  await expect(page.locator('.cb-rail-item[data-step="home"]')).toContainText("Есть отличия");
  await row.locator("[data-expand]").click();
  // «Half» for a phone is seen on the phone of the preview: the block is twice as narrow.
  const width = async () => (await cell.boundingBox())!.width;
  const whole = await width();
  await page
    .locator(`[data-panel="${type}"] [data-kind="phone-width"]`)
    .getByText("Половина")
    .click();
  await expect.poll(async () => Math.abs((await width()) - whole / 2)).toBeLessThan(8);
  await page.locator(`[data-panel="${type}"] [data-kind="width"]`).getByText("Половина").click();
  await expect(page.locator(".cb-preview")).toHaveAttribute("data-device", "desktop");
  await expect(cell).toHaveAttribute("data-width", "3");
  await expect(cell).toHaveAttribute("data-phone-width", "3");
  await page.locator(".cb-preview-devices button").first().click();
  await row.getByRole("button", { name: /^Скрыть/ }).click();
  await expect(stub).toHaveCount(0);
  await row.getByRole("button", { name: /^Показать/ }).click();
  await expect(cell).toBeVisible();
  await page.locator(`[data-plugin-return="${type}"]`).click();
  await expect(cell).toHaveCount(0);
  await expect(stub).toBeVisible();
  // Every block of the demo's plugin has its row: nothing is left for the card «Plugins».
  await expect(page.locator('[data-section="plugins"]')).toHaveCount(0);
});

test("a block of a plugin stays whole when the block under it takes half of the row", async ({
  page,
}) => {
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  await page.locator('.cb-rail-item[data-step="home"]').click();
  const app = page.frameLocator(".cb-editor iframe");
  const stub = app.locator('[data-part="plugin.demo.banner"]');
  await expect(stub).toBeVisible();
  const whole = (await stub.boundingBox())!.width;
  await page
    .locator('[data-section="home-order"] [data-block="subscription"] [data-expand]')
    .click();
  await page
    .locator('[data-panel="subscription"] [data-kind="phone-width"]')
    .getByText("Половина")
    .click();
  const card = app.locator('.home-cell[data-block="subscription"]');
  await expect.poll(async () => (await card.boundingBox())!.width).toBeLessThan(whole * 0.6);
  expect((await stub.boundingBox())!.width).toBeCloseTo(whole, 0);
});
