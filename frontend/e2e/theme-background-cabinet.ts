import { expect, type Page } from "@playwright/test";

/** The home screen of a shop whose theme has these looks, tokens and pictures. */
export async function cabinet(
  page: Page,
  theme: { looks?: Record<string, string>; tokens?: Record<string, string>; media?: object },
  variant: "dark" | "light" = "dark"
) {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/demo/runtime/**", async (route) => {
    if (route.request().resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const body = (await response.text()).replace(
      "</head>",
      '<script id="webapp-config" type="application/json">{"title":"Test shop"}</script></head>'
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
        user: { id: 42, language_code: "ru", is_admin: false },
        settings: { my_devices_enabled: true },
        subscription: { active: true, max_devices: 5 },
        plans: [],
        payment_methods: [],
        referral: {},
        themes_catalog: {
          default_theme: "bg",
          themes: [
            {
              key: "bg",
              names: { ru: "Bg" },
              enabled: true,
              active_variant: variant,
              tokens: { color_scheme: variant, ...theme.tokens },
              looks: theme.looks || {},
              ...(theme.media ? { background_media: theme.media } : {}),
            },
          ],
        },
      };
    if (path === "/api/devices") response = { ok: true, devices: [], max_devices: 5 };
    if (path === "/api/gifts") response = { ok: true, enabled: false, gifts: [] };
    if (path === "/api/extensions/runtime") response = { ok: true, generation: 1, plugins: [] };
    await route.fulfill({ json: response });
  });
  await page.goto("/demo/runtime/home");
  await expect(page.locator(".app-shell")).toBeVisible();
  return errors;
}
