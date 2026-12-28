import { expect, test, type FrameLocator } from "@playwright/test";
import { drawDraft, openPreview, still, textContrast, type Draft } from "./theme-cabinet-preview";

// A setting of the look reaches every place it names. One theme has a value of its own for
// every role, told apart from the others and from the core's; then each screen, each view of
// its blocks and the windows are walked element by element, and what kept another value is
// listed. A new block that forgets the roles of the theme fails here, whatever it is.

const PHONE = { width: 390, height: 844 };
const FONTS = { ui: "nunito", display: "unbounded", buttons: "serif", menu: "manrope" };
const RADIUS = { card: 29, control: 13, button: 19, tile: 23, pill: 9 };
const STYLE = {
  type: FONTS,
  shape: {
    radius: RADIUS,
    border: { width: 3, color: "accent" },
    shadow: { x: 0, y: 4, blur: 0, alpha: 100, color: "#ff00aa" },
  },
};
const BASES = ["dark", "windows95", "ascii"] as const;

const block = (type: string, variant?: string) => (variant ? { type, variant } : { type });
/** The views of the blocks, each at least once. */
const CABINETS = [
  {
    nav: { phone: { format: "launcher" } },
    home: {
      blocks: ["logo", "hero:glass", "subscription:poster", "traffic:ring", "devices:slots"]
        .concat(["balance", "actions", "sections"])
        .map((name) => block(...(name.split(":") as [string, string?]))),
      buttons: { layout: "tiles" },
    },
    devices: { blocks: [block("summary", "seats"), block("topup"), block("list", "shelf")] },
    bonuses: { blocks: [block("gifts"), block("referrals", "invite"), block("codes")] },
    settings: {
      blocks: [
        block("profile", "pass"),
        block("account", "panel"),
        block("look", "scenes"),
        block("general", "foot"),
        block("menu", "showcase"),
      ],
    },
    support: { blocks: [block("start"), block("list", "statuses"), block("help")] },
  },
  {
    home: {
      blocks: ["logo", "subscription:stage", "premium_traffic:num", "devices:bar", "actions"].map(
        (name) => block(...(name.split(":") as [string, string?]))
      ),
    },
    devices: { blocks: [block("summary", "line"), block("list", "focus")] },
    bonuses: { blocks: [block("referrals", "road"), block("gifts", "line"), block("codes")] },
    settings: { blocks: [block("profile"), block("account", "list"), block("look", "list")] },
  },
  {
    devices: { blocks: [block("summary", "number"), block("list", "list")] },
    settings: {
      blocks: [
        block("profile", "line"),
        block("account", "channels"),
        block("look", "switches"),
        block("menu", "chips"),
      ],
    },
  },
];

/** What on the page kept a value no role of the theme above has. */
function strays(root: HTMLElement | SVGElement): string[] {
  const found = new Set<string>();
  // Round or drawn by themselves whatever the theme is, and the page itself.
  const OWN =
    "[data-part='nav']:not(.home-sections), .nav-head-button, .settings-avatar, .co-scene, " +
    ".ticket-message-avatar, .attention-dot, .home-mini-ring, .home-slots, .brand-mark, " +
    ".preview-example, .home-hero, .link-qr-tile, .install-qr-wrap, .scroll-area__thumb, " +
    ".co-backdrop, .dialog-backdrop, .co-pair-arrow, .co-stepper-button, .co-icon-button, " +
    ".status-dot, .notification-preferences__switch, .balance-recurring-switch, .co-term-bar, " +
    // A mark of a way to sign in; the cabinet drawn small in a scheme.
    ".settings-way, .settings-scene";
  // The captions and the wells Windows 95 draws, the frame of a table in ASCII, a link.
  const FRAME =
    ".dialog-head, .dialog-footer, .install-topbar, .admin-table-wrap, table, .link-button, " +
    ".home-brand h1";
  const PAGE = ".app-shell, .phone-screen, main, .content, .home-bottom, .app-header, .dialog";
  // Not a card: a notice has the colour of its tone, a dashed place is a free one.
  const TONE = "[data-part='home.banner'], .settings-row-admin, .is-free";
  const clear = (color: string) => /^rgba\(.*, 0\)$|\/ 0\)$|^transparent$/.test(color);
  const surface = (style: CSSStyleDeclaration) =>
    !clear(style.backgroundColor) ||
    style.backgroundImage !== "none" ||
    (parseFloat(style.borderTopWidth) > 0 &&
      parseFloat(style.borderLeftWidth) > 0 &&
      !clear(style.borderTopColor));
  const name = (node: Element) =>
    `${node.tagName.toLowerCase()}.${[...node.classList]
      .filter((x) => !/^svelte-/.test(x))
      .slice(0, 3)
      .join(".")}`;
  const accent = getComputedStyle(root).getPropertyValue("--accent").trim();
  const probe = document.createElement("i");
  probe.style.color = accent;
  root.append(probe);
  const line = getComputedStyle(probe).color;
  probe.remove();

  for (const node of root.querySelectorAll<HTMLElement>("*")) {
    if (node instanceof SVGElement || !node.checkVisibility() || node.closest(".sr-only")) continue;
    const { width, height } = node.getBoundingClientRect();
    const style = getComputedStyle(node);
    const words = [...node.childNodes].some((x) => x.nodeType === 3 && x.textContent!.trim());
    // A code and the id of a payment keep the font whose letters stand in columns.
    if (words && !node.closest("code, .mono, [class*='mono'], .ph-id, .co-scene")) {
      const fonts = /Nunito|Unbounded|Manrope|Georgia/;
      if (!fonts.test(style.fontFamily)) found.add(`${name(node)}: font ${style.fontFamily}`);
      const key = node.closest("[data-part-base='button']");
      if (key && !/Georgia/.test(style.fontFamily)) found.add(`${name(node)}: not a button's font`);
    }
    if (width < 24 || height < 16 || node.closest(OWN) || node.matches(PAGE)) continue;
    if (node.matches(FRAME)) continue;
    if (!surface(style)) continue;
    const corner = parseFloat(style.borderTopLeftRadius);
    // The roles, what the core derives from them, and square for a row inside a card.
    const ROLES = [29, 13, 11, 10, 15, 19, 23, 9];
    let around = node.parentElement;
    while (
      around &&
      around !== root &&
      (around.matches(PAGE) || !surface(getComputedStyle(around)))
    )
      around = around.parentElement;
    const inside = around && around !== root;
    if (!ROLES.includes(corner) && !(inside && corner === 0))
      found.add(`${name(node)}: corners ${style.borderTopLeftRadius}`);
    // What stands right on the page is a card or a button of it.
    if (inside || root.matches(".dialog-card") || width < 60 || height < 32 || node.closest(TONE))
      continue;
    if (node.matches(".btn-square, .btn-square-sm, .btn-icon, .btn-ghost")) continue;
    if (style.borderTopWidth !== "3px") found.add(`${name(node)}: border ${style.borderTopWidth}`);
    else if (style.borderTopColor !== line && !node.matches(".btn"))
      found.add(`${name(node)}: border ${style.borderTopColor}`);
    if (
      !node.matches(".btn, input, [data-part-base='field']") &&
      !/4px 0px 0px/.test(style.boxShadow)
    )
      found.add(`${name(node)}: shadow ${style.boxShadow}`);
  }
  return [...found];
}

async function reached(app: FrameLocator, place: string) {
  // The screen itself, not what stands in its place while it loads.
  // A part of a screen may ask for its data later than the screen itself (the help beside a new
  // request): quiet and without a place for what is coming, both at once.
  await expect(async () => {
    await app.locator("body").evaluate(still);
    expect(await app.locator(".ui-skeleton").count(), place).toBe(0);
  }).toPass({ timeout: 15_000 });
  expect.soft(await app.locator("body").evaluate(strays), place).toEqual([]);
}

for (const based_on of BASES) {
  const look = (cabinet: object): Draft => ({
    based_on,
    style: STYLE,
    screens: { cabinet },
  });

  test(`${based_on}: the look reaches every view of the cabinet's screens`, async ({ page }) => {
    await openPreview(page, PHONE, "app/?mock=devices-topup&");
    for (const [index, cabinet] of CABINETS.entries())
      for (const screen of ["home", "devices", "invite", "support", "settings"] as const) {
        const app = await drawDraft(page, look(cabinet), { screen });
        await reached(app, `${screen}, views ${index + 1}`);
      }
  });

  test(`${based_on}: the look reaches the other screens`, async ({ page }) => {
    for (const address of [
      "settings/payments?",
      "settings/notifications?",
      "settings/security?",
      "install?mock=checkout-addons&",
      "status?",
      "support/new?",
      "support/4101?",
      "partner?partner_scenario=active_populated&",
    ]) {
      await openPreview(page, PHONE, address);
      const app = await drawDraft(page, look({}), { screen: "" });
      await reached(app, address);
    }
  });

  test(`${based_on}: the look reaches «Devices» and «Support» at the limit and on a computer`, async ({
    page,
  }) => {
    for (const size of [PHONE, { width: 1280, height: 900 }]) {
      // The limit is reached with a button for more places: on a computer in the heading.
      await openPreview(page, size, "devices?mock=devices&");
      const app = await drawDraft(page, look({}), { screen: "devices" });
      const inHeading = app.locator('.screen-heading [data-webapp-action="open-device-topup"]');
      await expect(inHeading).toHaveCount(size === PHONE ? 0 : 1);
      await reached(app, `devices, ${size.width}`);
      await drawDraft(page, look({}), { screen: "devices", customer: "trial" });
      await reached(app, `devices of a trial, ${size.width}`);
      await drawDraft(page, look({}), { screen: "support" });
      await expect(app.locator(".support-status-tabs-trigger b").first()).toBeVisible();
      await reached(app, `support, ${size.width}`);
    }
  });

  test(`${based_on}: the look reaches the windows`, async ({ page }) => {
    const pay = '[data-webapp-action="open-payment"]';
    const change = '[data-webapp-action="open-tariff-change"]';
    for (const [address, opener] of [
      ["home?", '.wide[data-webapp-action="open-regular-topup"]'],
      ["home?", change],
      ["home?mock=theme-home&", pay],
      ["home?mock=user-balance&", '[data-webapp-action="open-balance-topup"]'],
      ["settings/security?", ".settings-row >> nth=1"],
      ["home?mock=checkout-tariffs&checkout_layout=showcase&", pay],
      ["home?mock=checkout-tariffs-renewal&checkout_layout=steps&", pay],
      ["home?mock=checkout-tariffs-renewal&checkout_layout=compact&", change],
    ]) {
      await openPreview(page, PHONE, address);
      const app = await drawDraft(page, look({}), { screen: "" });
      await app.locator(opener).first().click();
      const card = app.locator(".dialog-card").first();
      await expect(card).toBeVisible();
      await card.evaluate(still);
      expect.soft(await card.evaluate(strays), `${address} ${opener}`).toEqual([]);
    }
  });
}

const css = (app: FrameLocator, selector: string, property: string) =>
  app
    .locator(selector)
    .first()
    .evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);
const night = (tokens: object) => ({ variants: { dark: { tokens } } });

test("ASCII: the theme's colours of the text and of the borders reach every card", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  const card = ".traffic-card-compact";
  let app = await drawDraft(page, { based_on: "ascii" });
  await expect.poll(() => css(app, card, "color")).toBe("rgb(229, 244, 237)");
  expect(await css(app, card, "border-top-color")).toBe("rgb(64, 89, 87)");
  const style = night({ text: "#ffe9a8", border: "#884422" });
  app = await drawDraft(page, { based_on: "ascii", style });
  await expect.poll(() => css(app, card, "color")).toBe("rgb(255, 233, 168)");
  expect(await css(app, card, "border-top-color")).toBe("rgb(136, 68, 34)");
  // The shadow of the shop's name is not the name twice when the borders are as bright.
  expect(await css(app, ".home-brand h1", "text-shadow")).not.toContain("rgb(136, 68, 34)");
});

test("the material reaches the tiles of «Settings» and of the sections", async ({ page }) => {
  await openPreview(page, PHONE);
  const settings = { blocks: [block("account", "panel"), block("general")] };
  const screens = { cabinet: { settings, nav: { phone: { format: "launcher" } } } };
  for (const kind of ["glass", "tint"]) {
    const draft = { style: { material: { kind } }, screens };
    for (const [screen, tile] of [
      ["settings", ".settings-tile--plan"],
      ["home", ".home-sections button"],
    ]) {
      const plain = await css(await drawDraft(page, { screens }, { screen }), tile, "background");
      const app = await drawDraft(page, draft, { screen });
      await expect.poll(() => css(app, tile, "background"), `${kind} ${tile}`).not.toBe(plain);
    }
  }
});

test("Windows 95: the words of the views and right on the desktop read", async ({ page }) => {
  await openPreview(page, PHONE, "app/?mock=devices-topup&");
  const accent = "#f0b040";
  const style = { variants: { dark: { tokens: { accent } } } };
  for (const view of ["ticket", "scale", "plate", "line"]) {
    const home = { blocks: [block("subscription", view)] };
    const app = await drawDraft(page, {
      based_on: "windows95",
      style,
      screens: { cabinet: { home } },
    });
    await app.locator("body").evaluate(still);
    const words = app.locator(".home-sub-view").locator("b, small, h2, strong");
    for (const word of await words.all())
      if (await word.isVisible())
        expect(await word.evaluate(textContrast), view).toBeGreaterThan(4.4);
  }
  const settings = {
    blocks: [block("profile", "pass"), block("account", "values"), block("general", "foot")],
  };
  const cabinet = { ...CABINETS[0], settings };
  for (const [screen, word] of [
    ["settings", ".settings-foot-documents button"],
    ["settings", ".settings-value-row small span"],
    ["settings", ".settings-pass-strip span"],
    ["devices", ".devices-tile.is-free .devices-open"],
    ["devices", ".devices-tile.is-free .devices-tile-note"],
    ["devices", ".devices-tile .fact-list span"],
    ["devices", ".devices-places-count"],
  ]) {
    const draft = { based_on: "windows95" as const, screens: { cabinet } };
    const app = await drawDraft(page, draft, { screen, variant: "light" });
    await app.locator("body").evaluate(still);
    const contrast = await app.locator(word).first().evaluate(textContrast);
    expect(contrast, word).toBeGreaterThan(4.5);
  }
});

test("Windows 95: the bar of the steps ends where the cards of its window do", async ({ page }) => {
  await openPreview(page, PHONE, "home?mock=checkout-tariffs&checkout_layout=steps&");
  const app = await drawDraft(page, { based_on: "windows95" }, { screen: "" });
  await app.locator('[data-webapp-action="open-payment"]').first().click();
  const [bar, row] = [app.locator(".co-progress"), app.locator(".co-tariff-row").first()];
  await expect(row).toBeVisible();
  await app.locator(".dialog-card").first().evaluate(still);
  const [a, b] = [(await bar.boundingBox())!, (await row.boundingBox())!];
  expect(Math.abs(a.x + a.width - b.x - b.width)).toBeLessThan(4);
});

test("ASCII: the date of a payment is not broken on a phone", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto("/demo/runtime/settings/payments?mock=ascii");
  const date = page.locator(".ph-date").first();
  await expect(date).toBeVisible();
  await expect(date).toHaveCSS("border-top-width", "0px");
  expect((await date.boundingBox())!.height).toBeLessThan(45);
});
