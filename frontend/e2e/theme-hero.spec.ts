import { expect, test, type Page } from "@playwright/test";

// The hero of the home screen (`layout.home.hero`): the tariff's glass figure or its
// picture with ready frames for the customer's state, or the theme's own picture with
// one for each state. Its parts' sheet is linked only for the view that needs it.

const pixel = (colour: string) =>
  `data:image/svg+xml;base64,${Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4" fill="${colour}"/></svg>`
  ).toString("base64")}`;
const OWN = pixel("#203040");
const ENDED = pixel("#402030");

async function cabinet(page: Page, hero: object, active = true) {
  const errors: string[] = [];
  const sheets: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => {
    const name = /webapp-looks\/([a-z0-9-]+)\.css/.exec(request.url())?.[1];
    if (name) sheets.push(name);
  });
  // A shop's own config: the demo then asks the API below instead of its own data.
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
        subscription: active
          ? { active: true, max_devices: 5, tariff_key: "standard", end_date: "2037-05-15" }
          : { active: false, had_subscription: true },
        plans: [],
        payment_methods: [],
        referral: {},
        themes_catalog: {
          default_theme: "hero",
          themes: [
            {
              key: "hero",
              names: { ru: "Hero" },
              enabled: true,
              active_variant: "dark",
              tokens: { color_scheme: "dark" },
              looks: {},
              layout: { home: { hero } },
            },
          ],
        },
      };
    if (path === "/api/devices") response = { ok: true, devices: [], max_devices: 5 };
    if (path === "/api/gifts") response = { ok: true, enabled: false, gifts: [] };
    if (path === "/api/extensions/runtime") response = { ok: true, generation: 1, plugins: [] };
    await route.fulfill({ json: response });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/demo/runtime/home");
  await expect(page.locator(".app-shell")).toBeVisible();
  return { errors, sheets };
}

test.describe("the hero of the home screen", () => {
  test("glass: the tariff's figure on the stage, its sheet linked", async ({ page }) => {
    const { errors, sheets } = await cabinet(page, { view: "glass", size: "l" });
    const hero = page.locator('[data-part="home.hero"]');
    await expect(hero).toHaveAttribute("data-hero", "glass");
    expect((await hero.boundingBox())?.height).toBeCloseTo(240, 1);
    await expect(hero.locator(".co-stage, .co-scene").first()).toBeAttached();
    expect(sheets).toContain("home-stage");
    expect(errors).toEqual([]);
  });

  test("picture: the tariff's picture, grey without a subscription", async ({ page }) => {
    const { sheets } = await cabinet(page, { view: "picture", size: "s" }, false);
    const hero = page.locator('[data-part="home.hero"]');
    expect((await hero.boundingBox())?.height).toBeCloseTo(120, 1);
    await expect(hero.locator(".home-hero-frame")).toBeAttached();
    await expect
      .poll(() =>
        hero.locator(".home-hero-frame").evaluate((frame) => getComputedStyle(frame).filter)
      )
      .toContain("grayscale");
    expect(sheets).toContain("home-poster");
  });

  test("own: the theme's picture, another for the ended subscription", async ({ page }) => {
    const hero = { view: "own", picture: OWN, frames: { inactive: ENDED } };
    const image = (p: Page) =>
      p
        .locator(".home-hero-own")
        .evaluate((own) => getComputedStyle(own).backgroundImage.slice(0, 120));
    const { sheets } = await cabinet(page, hero);
    await expect.poll(() => image(page)).toContain(OWN.slice(0, 80));
    expect(sheets).toEqual(["home-poster"]);
    const ended = await page.context().newPage();
    await cabinet(ended, hero, false);
    await expect.poll(() => image(ended)).toContain(ENDED.slice(0, 80));
  });

  test("the figure stands whole in a hero of any height, within the card's corners", async ({
    page,
  }) => {
    for (const size of ["s", "m", "l"]) {
      await page.unrouteAll({ behavior: "ignoreErrors" });
      await cabinet(page, { view: "glass", size });
      const figure = page.locator('[data-part="home.hero"] .co-object').first();
      await expect(figure).toBeVisible();
      const outside = () =>
        figure.evaluate((node) => {
          const box = node.getBoundingClientRect();
          const hero = node.closest('[data-part="home.hero"]')!.getBoundingClientRect();
          // The figure takes a share of its square, the rest is clear.
          const share = parseFloat(getComputedStyle(node).getPropertyValue("--co-figure")) || 0.8;
          const clear = (box.height * (1 - share)) / 2;
          return Math.round(
            Math.max(0, hero.top - box.top - clear, box.bottom - clear - hero.bottom)
          );
        });
      await expect.poll(outside, size).toBe(0);
      const frame = page.locator(".home-hero-frame");
      expect(await frame.evaluate((node) => getComputedStyle(node).borderTopLeftRadius)).not.toBe(
        "0px"
      );
    }
  });

  test("a theme without a hero draws none", async ({ page }) => {
    await cabinet(page, {});
    await expect(page.locator(".home-layout")).toBeVisible();
    await expect(page.locator('[data-part="home.hero"]')).toHaveCount(0);
  });
});
