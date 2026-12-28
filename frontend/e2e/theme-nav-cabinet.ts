import { expect, type Page } from "@playwright/test";

// The cabinet the specs of the menu draw: a shop of its own over the demo's build, with
// every section of the core and the pages of a plugin.

export const PLUGIN_ITEM = "sample:wheel";

export type Looks = Record<string, string>;

export type Plugin = { id: string; label: string };

/** The cabinet of a theme with these settings of the menu; the page errors it meets. */
export async function cabinet(
  page: Page,
  {
    looks = {},
    tokens = {},
    layout,
    effects,
    language = "ru",
    plugins = [{ id: "wheel", label: "Wheel" }],
    admin = false,
    title = "Test shop",
  }: {
    looks?: Looks;
    tokens?: Looks;
    layout?: Record<string, unknown>;
    effects?: object[];
    language?: string;
    /** The pages plugins put in the menu. */
    plugins?: Plugin[];
    admin?: boolean;
    title?: string;
  } = {}
) {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/demo/runtime/**", async (route) => {
    if (route.request().resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const body = (await response.text()).replace(
      "</head>",
      `<script id="webapp-config" type="application/json">${JSON.stringify({ title, language })}</script></head>`
    );
    await route.fulfill({ response, body });
  });
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    let response: Record<string, unknown> = { ok: true };
    if (path === "/api/auth/session")
      response = { ok: true, authenticated: true, csrf_token: "fixture-csrf" };
    if (path === "/api/me")
      response = {
        ok: true,
        user: { id: 42, language_code: language, is_admin: admin },
        settings: { my_devices_enabled: true },
        subscription: { active: true, max_devices: 5 },
        plans: [],
        payment_methods: [],
        referral: {},
        themes_catalog: {
          default_theme: "nav",
          themes: [
            {
              key: "nav",
              names: { ru: "Nav" },
              enabled: true,
              tokens,
              looks,
              ...(layout ? { layout: { nav: layout } } : {}),
              ...(effects ? { effects } : {}),
            },
          ],
        },
      };
    if (path === "/api/devices") response = { ok: true, devices: [], max_devices: 5 };
    if (path === "/api/gifts") response = { ok: true, enabled: false, gifts: [] };
    if (path === "/api/extensions/runtime")
      response = {
        ok: true,
        generation: 1,
        plugins: [
          {
            id: "sample",
            digest: "a".repeat(64),
            entry: `/api/extensions/assets/sample/${"a".repeat(64)}/index.js`,
            views: plugins.map(({ id, label }) => ({
              id,
              view: id,
              label,
              target: "page",
              icon: "gift",
            })),
          },
        ],
      };
    await route.fulfill({ json: response });
  });
  return errors;
}

export async function open(page: Page, path = "home") {
  await page.goto(`/demo/runtime/${path}`);
  await expect(page.locator(".app-shell")).toBeVisible();
}
