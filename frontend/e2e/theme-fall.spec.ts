import { expect, test, type Page } from "@playwright/test";
import sharp from "sharp";

// The effect `fall` of a theme (docs/features/theme-contract.md, `effects`): shapes fall
// on the shell's own layer while the effect is due — always, on its days (UTC) or while
// a plugin's event goes on (`host.appearance.signal`). An effect that is not due loads
// no sheet at all.

const digest = "b".repeat(64);
// A plugin of a holiday: its card on the home screen starts the event and ends it on a click.
const pluginSource = `
export function mountView(view, target, props) {
  const button = document.createElement('button');
  button.textContent = 'End the holiday';
  button.dataset.testid = 'holiday-end';
  button.onclick = () => props.host.appearance.signal('newyear', null);
  target.appendChild(button);
  props.host.appearance.signal('newyear', { shape: 'gift' });
  return {};
}
export function unmountView() {}
`;

const today = () => new Date().toISOString().slice(5, 10);
const shifted = (days: number) =>
  new Date(Date.now() + days * 86_400_000).toISOString().slice(5, 10);

async function cabinet(
  page: Page,
  effects: object[],
  plugin = false,
  scheme: "dark" | "light" = "dark"
) {
  const errors: string[] = [];
  const sheets: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => {
    if (request.url().includes("effect-fall")) sheets.push(request.url());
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
    if (path.startsWith("/api/extensions/assets/"))
      return route.fulfill({ contentType: "text/javascript", body: pluginSource });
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
          default_theme: "fx",
          themes: [
            {
              key: "fx",
              names: { ru: "Fx" },
              enabled: true,
              active_variant: scheme,
              tokens: { color_scheme: scheme },
              looks: {},
              effects,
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
        plugins: plugin
          ? [
              {
                id: "holiday",
                digest,
                entry: `/api/extensions/assets/holiday/${digest}/index.js`,
                views: [
                  {
                    id: "card",
                    view: "card",
                    label: "Holiday",
                    target: "user.home.subscription",
                    placement: "after",
                  },
                ],
              },
            ]
          : [],
      };
    await route.fulfill({ json: response });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/demo/runtime/home");
  await expect(page.locator(".app-shell")).toBeVisible();
  return { errors, sheets };
}

/**
 * Pixels where two pictures of one place differ as a shape would make them: the text's
 * smoothing changes a little when layers are composited around it, a shape a lot.
 */
async function shapesBetween(a: Buffer, b: Buffer): Promise<number> {
  const [x, y] = await Promise.all([a, b].map((image) => sharp(image).raw().toBuffer()));
  let count = 0;
  for (let index = 0; index < x.length; index += 1)
    if (Math.abs(x[index] - y[index]) > 64) count += 1;
  return count;
}

/** The first effect's layer of the shell (webapp/FallLayers.svelte). */
const falling = (page: Page) =>
  page
    .locator(".app-shell > .effect-fall-layer")
    .first()
    .evaluate((layer) => {
      const style = getComputedStyle(layer);
      return {
        image: style.backgroundImage,
        animation: style.animationName,
        display: style.display,
      };
    });

test.describe("the effect fall", () => {
  test("always: shapes fall on a layer of the shell", async ({ page }) => {
    const { errors, sheets } = await cabinet(page, [
      { id: "fall", when: "always", shape: "star", amount: "many", layer: "over" },
    ]);
    const html = page.locator("html");
    await expect(html).toHaveAttribute("data-effect-fall", "star");
    await expect(html).toHaveAttribute("data-effect-fall-amount", "many");
    await expect(html).toHaveAttribute("data-effect-fall-layer", "over");
    await expect.poll(async () => (await falling(page)).animation).toBe("effect-fall");
    expect((await falling(page)).image).toContain("svg");
    expect(sheets.length).toBe(1);
    expect(errors).toEqual([]);
  });

  // The shapes stay small: every picture is drawn at its own size (a tile), and the
  // shape in it is at most 32 px, for every shape, amount and layer.
  for (const shape of ["snow", "heart", "star", "gift", "bolt"])
    test(`${shape}: small shapes, a few and many, under and over`, async ({ page }) => {
      for (const [amount, layer] of [
        ["few", "behind"],
        ["many", "over"],
      ]) {
        await cabinet(page, [{ id: "fall", when: "always", shape, amount, layer }]);
        await expect(page.locator("html")).toHaveAttribute("data-effect-fall-amount", amount);
        await expect.poll(async () => (await falling(page)).animation).toBe("effect-fall");
        const drawn = await page.locator(".app-shell > .effect-fall-layer").evaluate((layer) => {
          const style = getComputedStyle(layer);
          const svgs = [
            ...style.backgroundImage.matchAll(/url\("data:image\/svg\+xml,([^"]+)"\)/g),
          ].map((match) => decodeURIComponent(match[1]));
          const sizes = svgs.map((svg) => {
            const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
            const shapes = [...doc.documentElement.querySelectorAll("svg")];
            return shapes.map((inner) => Number(inner.getAttribute("width")));
          });
          return { sizes, size: style.backgroundSize, count: svgs.length };
        });
        expect(drawn.count).toBe(amount === "many" ? 6 : 3);
        // No stretching: each tile keeps the picture's own size.
        expect(drawn.size.split(",").every((part) => part.trim() === "auto")).toBe(true);
        for (const shapes of drawn.sizes) {
          expect(shapes.length).toBe(1);
          expect(shapes[0]).toBeGreaterThanOrEqual(12);
          expect(shapes[0]).toBeLessThanOrEqual(32);
        }
        await page.unrouteAll({ behavior: "ignoreErrors" });
      }
    });

  test("the light scheme shows the shapes behind the content", async ({ page }) => {
    await cabinet(page, [{ id: "fall", when: "always", shape: "star" }], false, "light");
    await expect(page.locator(".app-shell")).toHaveClass(/theme-light/);
    await expect.poll(async () => (await falling(page)).animation).toBe("effect-fall");
    // A strip of the screen with no content on it, inside the painted screen.
    const shot = () =>
      page.screenshot({
        animations: "disabled",
        clip: { x: 16, y: 40, width: 44, height: 480 },
      });
    const drawn = await shot();
    await page.evaluate(() =>
      document.querySelectorAll(".effect-fall-layer").forEach((layer) => layer.remove())
    );
    expect((await shot()).equals(drawn)).toBe(false);
  });

  test("every effect due now falls at once, each on its own layer, up to three", async ({
    page,
  }) => {
    await cabinet(page, [
      { id: "fall", when: "always", shape: "snow" },
      { id: "fall", when: "always", shape: "star", amount: "many" },
      { id: "fall", when: "dates", from: shifted(10), to: shifted(12), shape: "gift" },
      { id: "fall", when: "always", shape: "heart", layer: "over" },
    ]);
    const layers = page.locator(".app-shell > .effect-fall-layer");
    await expect(layers).toHaveCount(3);
    expect(await layers.evaluateAll((nodes) => nodes.map((node) => node.dataset.fall))).toEqual([
      "snow",
      "star",
      "heart",
    ]);
    // The shell's attributes name the first; every layer moves.
    await expect(page.locator("html")).toHaveAttribute("data-effect-fall", "snow");
    for (const layer of await layers.all())
      await expect
        .poll(() => layer.evaluate((node) => getComputedStyle(node).animationName))
        .toBe("effect-fall");
    await expect(layers.nth(2)).toHaveAttribute("data-fall-layer", "over");
  });

  test("every layer lies under the content; only «over» goes over it", async ({ page }) => {
    // A card of the home: what its box shows with the layers and without them.
    const card = (pageRef: Page) => pageRef.locator('[data-part="home.subscription"]').first();
    // The card once it has stopped changing: two pictures in a row alike.
    const inside = async () => {
      let last: Buffer = Buffer.alloc(0);
      for (let attempt = 0; attempt < 12; attempt += 1) {
        const box = (await card(page).boundingBox())!;
        const shot = await page.screenshot({
          animations: "disabled",
          clip: { x: box.x + 8, y: box.y + 8, width: box.width - 16, height: box.height - 16 },
        });
        if (shot.equals(last)) return shot;
        last = shot;
        await page.waitForTimeout(250);
      }
      return last;
    };
    // Hidden, not removed: the shell stays as it is, only the shapes go.
    const strip = () =>
      page.evaluate(() =>
        document
          .querySelectorAll<HTMLElement>(".effect-fall-layer")
          .forEach((layer) => (layer.style.visibility = "hidden"))
      );
    const many = { amount: "many" };
    await cabinet(page, [
      { id: "fall", when: "always", shape: "snow", ...many },
      { id: "fall", when: "always", shape: "star", ...many },
      { id: "fall", when: "always", shape: "heart", ...many },
    ]);
    await expect(page.locator(".app-shell > .effect-fall-layer")).toHaveCount(3);
    // Nothing of the three over the card: a point in it is the card's.
    const under = await inside();
    const point = await card(page).evaluate((node) => {
      const box = node.getBoundingClientRect();
      const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
      return Boolean(hit && node.contains(hit));
    });
    expect(point).toBe(true);
    await strip();
    // An edge of a letter may be smoothed anew; one shape is about a hundred of these.
    expect(await shapesBetween(under, await inside())).toBeLessThan(12);
    // The third «over»: it alone is drawn over the card.
    await cabinet(page, [
      { id: "fall", when: "always", shape: "snow", ...many },
      { id: "fall", when: "always", shape: "star", ...many },
      { id: "fall", when: "always", shape: "heart", layer: "over", ...many },
    ]);
    await expect(page.locator(".app-shell > .effect-fall-layer")).toHaveCount(3);
    const over = await inside();
    await strip();
    // How much of a shape falls on the card depends on its place, so on the font of the system.
    expect(await shapesBetween(over, await inside())).toBeGreaterThan(48);
  });

  test("dates: drawn on its days and not on others", async ({ page }) => {
    await cabinet(page, [{ id: "fall", when: "dates", from: today(), to: shifted(2) }]);
    await expect(page.locator("html")).toHaveAttribute("data-effect-fall", "snow");
  });

  test("an effect not due loads no sheet", async ({ page }) => {
    const { sheets } = await cabinet(page, [
      { id: "fall", when: "dates", from: shifted(10), to: shifted(12) },
      { id: "fall", when: "event:holiday.newyear" },
    ]);
    await page.waitForLoadState("networkidle");
    await expect(page.locator("html")).not.toHaveAttribute("data-effect-fall", /.*/);
    expect(sheets).toEqual([]);
  });

  test("event: a plugin starts it and ends it", async ({ page }) => {
    const { errors } = await cabinet(
      page,
      [{ id: "fall", when: "event:holiday.newyear", shape: "event" }],
      true
    );
    const html = page.locator("html");
    await expect(html).toHaveAttribute("data-effect-fall", "gift");
    await expect.poll(async () => (await falling(page)).animation).toBe("effect-fall");
    await page.getByTestId("holiday-end").click();
    await expect(html).not.toHaveAttribute("data-effect-fall", /.*/);
    expect(errors).toEqual([]);
  });

  test("without motion there is no effect", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await cabinet(page, [{ id: "fall", when: "always" }]);
    await expect(page.locator("html")).toHaveAttribute("data-effect-fall", "snow");
    // The shapes are there, the layer that would draw them is not.
    await expect.poll(async () => (await falling(page)).display).toBe("none");
  });
});
