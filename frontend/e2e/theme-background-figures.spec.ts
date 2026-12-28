import { expect, test, type Page } from "@playwright/test";
import { mediaWindow, url } from "./checkoutEditor";
import { cabinet } from "./theme-background-cabinet";

// The drawing `figures` of the background `shapes`: up to three glass figures of the media
// library behind the screens (webapp/BackgroundFigures.svelte).

const looks = { background: "shapes", bg_design: "figures" };
const three = { figures: ["builtin:shield", "builtin:ring", "builtin:spark"] };

const drawn = (page: Page) =>
  page.locator(".bg-figure").evaluateAll((figures) =>
    figures.map((figure) => {
      const style = getComputedStyle(figure);
      const body = figure.querySelector("i")!;
      const before = getComputedStyle(body, "::before");
      return {
        file: /glass\/([a-z0-9-]+)\.webp/.exec(before.backgroundImage)?.[1],
        blend: before.backgroundBlendMode,
        width: parseFloat(style.width),
        right: parseFloat(style.left) + parseFloat(style.width) / 2 - innerWidth,
        blur: parseFloat(/blur\(([\d.]+)px/.exec(getComputedStyle(body).filter)?.[1] ?? "0"),
        opacity: Number(style.opacity),
        motion: style.animationName,
        clicks: getComputedStyle(figure.parentElement!).pointerEvents,
      };
    })
  );
const ready = (page: Page, count: number) =>
  expect(page.locator(".bg-figure.is-drawn")).toHaveCount(count);

for (const [width, height] of [
  [390, 844],
  [1280, 800],
])
  test(`the farther figure is smaller, softer and paler: ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const errors = await cabinet(page, { looks, media: three });
    await ready(page, 3);
    const [near, middle, far] = await drawn(page);
    expect([near.file, middle.file, far.file]).toEqual(["shield-dark", "ring-dark", "spark-dark"]);
    for (const [closer, farther] of [
      [near, middle],
      [middle, far],
    ]) {
      expect(farther.width).toBeLessThan(closer.width * 0.6);
      expect(farther.blur).toBeGreaterThan(closer.blur);
      expect(farther.opacity).toBeLessThan(closer.opacity);
    }
    // The near one goes past the edge, and none makes the page wider or takes a click.
    expect(near.right).toBeGreaterThan(0);
    expect(near.clicks).toBe("none");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    expect(errors).toEqual([]);
  });

test("each scheme has its file, and only what is shown is loaded", async ({ page }) => {
  const files: string[] = [];
  page.on("request", (request) => {
    const file = /checkout-art\/(?:glass|shapes)\/(.+?)\?/.exec(request.url())?.[1];
    if (file && !files.includes(file)) files.push(file);
  });
  await cabinet(page, { looks, media: { figures: ["builtin:cube"] } }, "light");
  await ready(page, 1);
  expect((await drawn(page))[0].file).toBe("cube-light");
  expect(files).toEqual(["cube-light.webp"]);
  // A theme without figures loads none.
  files.length = 0;
  await cabinet(page, { looks: { background: "dots" } });
  await expect(page.locator(".bg-figures")).toHaveCount(0);
  expect(files).toEqual([]);
});

test.describe("on a phone of three points in a pixel", () => {
  test.use({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3 });

  test("the near figure takes its large file, and that one only", async ({ page }) => {
    const files: string[] = [];
    page.on("request", (request) => {
      const file = /checkout-art\/glass\/(.+?)\?/.exec(request.url())?.[1];
      if (file && !files.includes(file)) files.push(file);
    });
    await cabinet(page, { looks, media: three });
    await ready(page, 3);
    expect((await drawn(page)).map(({ file }) => file)).toEqual([
      "shield-dark-large",
      "ring-dark",
      "spark-dark",
    ]);
    expect(files.sort()).toEqual(["ring-dark.webp", "shield-dark-large.webp", "spark-dark.webp"]);
  });

  test("without the large file it takes the usual one", async ({ page }) => {
    await page.route("**/*-large.webp*", (route) => route.abort());
    await cabinet(page, { looks, media: { figures: ["builtin:cube"] } });
    await ready(page, 1);
    expect((await drawn(page))[0].file).toBe("cube-dark");
  });
});

test("an unknown figure is no figure, one that fails to load neither", async ({ page }) => {
  await cabinet(page, { looks, media: { figures: ["builtin:nothing", "builtin:cube"] } });
  await ready(page, 1);
  await expect(page.locator(".bg-figure")).toHaveCount(1);
  await page.route("**/checkout-art/glass/heart-dark.webp*", (route) => route.abort());
  await cabinet(page, { looks, media: { figures: ["builtin:heart"] } });
  await expect(page.locator(".bg-figure")).toHaveCount(1);
  await expect(page.locator(".bg-figure > i")).toHaveCSS("opacity", "0");
});

test("the settings of the shapes are theirs too: colour, size, motion", async ({ page }) => {
  await cabinet(page, { looks, media: three });
  await ready(page, 3);
  const plain = await drawn(page);
  expect(plain[0].blend).toContain("luminosity");
  expect(plain[0].motion).toBe("none");
  await cabinet(page, {
    looks: { ...looks, bg_tint: "own", bg_motion: "drift" },
    tokens: { "--bg-scale": "140" },
    media: three,
  });
  await ready(page, 3);
  const own = await drawn(page);
  expect(own[0].blend).not.toContain("luminosity");
  expect(own[0].width / plain[0].width).toBeCloseTo(1.4, 1);
  expect(own.map((figure) => figure.motion)).toEqual(Array(3).fill("bg-shapes-drift"));
  await cabinet(page, { looks: { ...looks, bg_motion: "drift", motion: "none" }, media: three });
  await ready(page, 3);
  expect((await drawn(page))[0].motion).toBe("none");
});

test("the owner picks the figures in the media library", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await page.getByRole("button", { name: "Настроить «По умолчанию»" }).click();
  await page.locator('.cb-rail-item[data-step="backdrop"]').click();
  const section = page.locator('[data-section="background"]');
  await section.locator('.cb-option[data-value="shapes"]').click();
  await section.locator('.cb-option[data-value="figures"]').click();
  const app = page.frameLocator(".theme-preview-frame");
  await expect(app.locator(".bg-figure.is-drawn")).toHaveCount(3);
  const places = section.locator("[data-media-picker]");
  await expect(places).toHaveCount(3);

  // The far one goes, an object of the screens takes the place of the near one.
  await places.nth(2).locator("[data-media-reset]").click();
  await expect(app.locator(".bg-figure")).toHaveCount(2);
  await places.first().locator("[data-media-open]").click();
  const library = mediaWindow(page);
  await library.locator('[data-media-tab="pictures"]').click();
  await expect(library.locator("[data-media-off]")).toBeVisible();
  await library.locator('[data-media-tab="objects"]').click();
  await library.locator('[data-picture="builtin:gift"]').click();
  await library.locator("[data-media-choose]").click();
  await expect(app.locator(".bg-figure.is-drawn")).toHaveCount(2);
  expect(
    await app
      .locator(".bg-figure img")
      .evaluateAll((images) => images.map((image) => image.getAttribute("src")?.split("?")[0]))
  ).toEqual(["/checkout-art/glass/gift-dark.webp", "/checkout-art/glass/globe-dark.webp"]);

  // A look at the spheres and back: the figures are the ones that were chosen.
  await section.locator('.cb-option[data-value="spheres"]').click();
  await expect(app.locator(".bg-figures")).toHaveCount(0);
  await section.locator('.cb-option[data-value="figures"]').click();
  await expect(places.first().locator("[data-media-place]")).toHaveAttribute(
    "data-value",
    "builtin:gift"
  );
  await expect(app.locator(".bg-figure")).toHaveCount(2);
});
