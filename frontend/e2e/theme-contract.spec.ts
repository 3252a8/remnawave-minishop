import { expect, test, type Page } from "@playwright/test";
import {
  THEME_PART_NAMES,
  THEME_PART_STATES,
  THEME_PARTS,
  type ThemePartName,
  type ThemePartSpec,
} from "../src/lib/theme/parts";

// The theme contract on the demo: every part of the registry is found on some
// cabinet screen or checkout window, and every `data-part` the pages render is
// in the registry. A part is found by its `data-part` or, for checkout parts and
// primitives that have them, by a documented synonym class.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1440, height: 900 };
const BUILTIN_TEMPLATES = ["classic", "steps", "compact", "showcase", "poster", "prism"];

/**
 * Parts the demo cannot show, each with the reason. Keep this list short: a
 * part that appears on a demo screen must be found there instead.
 */
const NOT_ON_DEMO: Partial<Record<ThemePartName, string>> = {
  "status.incident": "the demo server status has no incidents",
};

type Visit = {
  path: string;
  viewport?: { width: number; height: number };
  /** Selector of a button pressed before reading the page (a window, a tour). */
  open?: string;
  /** Selector that must be visible before the page is read. */
  ready?: string;
  /** Go through the steps of a window to its last one. */
  toLastStep?: boolean;
};

const cabinet: Visit[] = [
  ...[
    "home",
    "home?mock=trial",
    "home?mock=compact",
    "home?mock=user-balance",
    "home?mock=server-status",
    "home?mock=notifications",
    "home?mock=no-subscription",
    "home?mock=depleted",
    "home?mock=future-providers&provider_demo=future&reward_preview=offers",
    "devices?mock=devices",
    "devices?family_demo=people",
    "family?family_demo=people",
    "install?mock=checkout-addons",
    "invite",
    "support",
    "support/new",
    "support/topics/connect",
    "support/help/how-to-connect",
    "settings",
    "settings/payments",
    "status",
    "partner?partner_scenario=active_populated",
  ].flatMap((path) => [
    { path, viewport: PHONE },
    { path, viewport: DESKTOP },
  ]),
  {
    path: "settings/security",
    viewport: DESKTOP,
  },
  {
    path: "partner?partner_scenario=active_populated",
    viewport: PHONE,
    open: ".partner-tutorial-button",
    ready: ".ui-plate.is-visible",
  },
  // Menus of a theme's own format (`PREVIEW_THEMES` below): the sheet open, the tiles.
  { path: "home?theme_preview=navparts-sheet", viewport: PHONE, open: '[data-part="nav.toggle"]' },
  { path: "home?theme_preview=navparts-launcher", viewport: PHONE },
  { path: "devices?theme_preview=navparts-launcher", viewport: PHONE },
  { path: "home?theme_preview=navparts-topbar", viewport: DESKTOP },
  // The hero of a theme's home screen.
  { path: "home?theme_preview=heroparts", viewport: PHONE },
  // «Support» of a theme: the conversation and the help as blocks of the screen.
  {
    path: "support?theme_preview=screenparts",
    viewport: PHONE,
    ready: '[data-part="support.chat"]',
  },
  // The letter of «The invitation» over its envelope.
  {
    path: "invite?theme_preview=screenparts",
    viewport: PHONE,
    ready: '[data-part="invite.letter"]',
  },
];

/**
 * Themes the demo draws its menus and its hero in, as stored drafts of the theme
 * preview: the formats a theme chooses render parts of their own (the button, the
 * open menu, the tiles, the way back, the hero).
 */
const PREVIEW_THEMES: Record<string, { looks?: Record<string, string>; layout?: object }> = {
  "navparts-sheet": { looks: { nav: "sheet" } },
  "navparts-launcher": { looks: { nav: "launcher" } },
  "navparts-topbar": { looks: { nav_desktop: "topbar" } },
  heroparts: { layout: { home: { order: ["logo", "hero", "devices"], hero: { view: "glass" } } } },
  screenparts: {
    layout: {
      support: { order: ["chat", "help", "start", "list"] },
      bonuses: { order: ["referrals"], variant: { referrals: "invite" } },
    },
  },
};

const checkoutScreens: Visit[] = [
  { path: "home?mock=checkout-tariffs", open: '[data-webapp-action="open-payment"]' },
  { path: "home?mock=checkout-tariffs-renewal", open: '[data-webapp-action="open-payment"]' },
  {
    path: "home?mock=checkout-tariffs-renewal",
    open: '[data-webapp-action="open-tariff-change"]',
  },
  {
    path: "devices?mock=devices&checkout_case=three-devices",
    open: '[data-webapp-action="open-device-topup"]',
  },
  { path: "home?mock=user-balance", open: '[data-webapp-action="open-balance-topup"]' },
];

// Wide and split windows exist only on a computer; the other screens are read on a phone.
const checkout: Visit[] = BUILTIN_TEMPLATES.flatMap((template) =>
  checkoutScreens.flatMap((visit, index) =>
    (index === 0 ? [PHONE, DESKTOP] : [PHONE]).map((viewport) => ({
      ...visit,
      path: `${visit.path}&checkout_layout=${template}`,
      viewport,
      ready: ".dialog-card",
    }))
  )
);

const layout = (patch: Record<string, unknown>) => encodeURIComponent(JSON.stringify(patch));
const blocks = (...views: [string, string][]) => [
  { type: "header" },
  ...views.map(([type, view]) => ({ type, view })),
  { type: "methods", view: "row" },
  { type: "summary", view: "sticky" },
];

/**
 * Views no built-in template draws (period cards, the comparison table, a recap
 * above the payment step instead of the bar): an owner chooses them in a copy.
 */
const ownTemplates: Visit[] = [
  {
    path: `home?mock=checkout-tariffs&checkout_layout=${layout({
      based_on: "showcase",
      blocks: blocks(["tariffs", "tabs"], ["periods", "cards"]),
    })}`,
    open: '[data-webapp-action="open-payment"]',
    ready: ".co-period-card",
  },
  {
    path: `home?mock=checkout-tariffs-renewal&checkout_layout=${layout({
      based_on: "showcase",
      scenarios: { tariff_change: { blocks: blocks(["tariffs", "tabs"], ["compare", "table"]) } },
    })}`,
    open: '[data-webapp-action="open-tariff-change"]',
    ready: ".co-compare-table",
  },
  {
    path: `home?mock=checkout-tariffs&checkout_layout=${layout({
      based_on: "steps",
      blocks: blocks(["tariffs", "list"], ["periods", "list"]),
    })}`,
    open: '[data-webapp-action="open-payment"]',
    ready: ".dialog-card",
    toLastStep: true,
  },
];

const synonyms = [
  ...new Set(
    THEME_PART_NAMES.flatMap((name) => [...((THEME_PARTS[name] as ThemePartSpec).synonyms ?? [])])
  ),
];

type Reading = { parts: [string, string | null][]; synonyms: string[] };

/** Screens load their data after the shell: wait until the marked elements stop changing. */
async function settle(page: Page) {
  await page.waitForLoadState("networkidle");
  let last = -1;
  for (let stable = 0; stable < 3;) {
    const count = await page.locator("[data-part]").count();
    stable = count === last ? stable + 1 : 0;
    last = count;
    await page.waitForTimeout(150);
  }
}

async function read(page: Page, visit: Visit): Promise<Reading> {
  await page.setViewportSize(visit.viewport ?? PHONE);
  await page.goto(`/demo/runtime/${visit.path}`);
  await page.locator("[data-part]").first().waitFor();
  if (visit.open) {
    const button = page.locator(`${visit.open}:visible`).first();
    await button.waitFor();
    await button.evaluate((node: HTMLElement) => node.click());
  }
  if (visit.ready) await page.locator(visit.ready).first().waitFor();
  if (visit.toLastStep) {
    const next = page.locator(".checkout").getByRole("button", { name: "Далее" });
    while (await next.isVisible()) await next.click();
  }
  await settle(page);
  return page.evaluate(
    (selectors) => ({
      parts: [...document.querySelectorAll("[data-part]")].map((element) => [
        element.getAttribute("data-part") ?? "",
        element.getAttribute("data-state"),
      ]),
      synonyms: selectors.filter((selector) => document.querySelector(selector)),
    }),
    synonyms
  );
}

test("the demo shows every part of the theme contract and no other", async ({ page }) => {
  test.setTimeout(600_000);
  await page.addInitScript((themes) => {
    const key = new URLSearchParams(location.search).get("theme_preview") || "";
    if (!Object.hasOwn(themes, key)) return;
    const { looks = {}, layout } = themes[key];
    const entry = { key, names: { ru: key }, enabled: true, tokens: {}, looks, layout };
    localStorage.setItem(
      "rw_webapp_theme_preview_v1",
      JSON.stringify({
        preview_key: key,
        expires_at: Date.now() + 3_600_000,
        catalog: { default_theme: key, themes: [entry] },
      })
    );
  }, PREVIEW_THEMES);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));

  const found = new Set<string>();
  const unknown = new Set<string>();
  const strayStates = new Set<string>();
  const foundSynonyms = new Set<string>();
  for (const visit of [...cabinet, ...checkout, ...ownTemplates]) {
    const reading = await read(page, visit);
    for (const [name, state] of reading.parts) {
      if (!Object.hasOwn(THEME_PARTS, name)) {
        unknown.add(`${name} (${visit.path})`);
        continue;
      }
      found.add(name);
      const spec: ThemePartSpec = THEME_PARTS[name as ThemePartName];
      const allowed: readonly string[] = [...THEME_PART_STATES, ...(spec.ownStates ?? [])];
      if (state && !allowed.includes(state)) strayStates.add(`${name}: ${state}`);
    }
    for (const selector of reading.synonyms) foundSynonyms.add(selector);
  }

  const missing = THEME_PART_NAMES.filter((name) => {
    if (NOT_ON_DEMO[name]) return false;
    if (found.has(name)) return false;
    const spec: ThemePartSpec = THEME_PARTS[name];
    return !(spec.synonyms ?? []).some((selector) => foundSynonyms.has(selector));
  });
  expect(missing, "registry parts not found on the demo").toEqual([]);
  expect([...unknown], "data-part values missing from the registry").toEqual([]);
  expect([...strayStates], "data-state values outside the contract").toEqual([]);
  const shownAnyway = Object.keys(NOT_ON_DEMO).filter((name) => found.has(name));
  expect(shownAnyway, "parts listed as absent from the demo are there").toEqual([]);
  expect(errors).toEqual([]);
});
