import { expect, test, type Page } from "@playwright/test";
import { cabinet } from "./theme-background-cabinet";

// The background of a theme (docs/features/theme-contract.md, `style.background`): each
// kind is drawn on the shell's own layer under the content, a picture of the media
// library follows the scheme and the phone, and a theme without a background keeps
// the core's colour.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1440, height: 900 };
const pixel = (colour: string) =>
  `data:image/svg+xml;base64,${Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4" fill="${colour}"/></svg>`
  ).toString("base64")}`;
const DARK = pixel("#102030");
const LIGHT = pixel("#f0e0d0");
const MOBILE = pixel("#304050");

const layer = (page: Page) =>
  page.locator(".app-shell").evaluate((shell) => {
    const style = getComputedStyle(shell, "::before");
    return { image: style.backgroundImage, size: style.backgroundSize, content: style.content };
  });

test.describe("the background of a theme", () => {
  test.use({ viewport: DESKTOP });

  test("a theme without a background keeps the core's colour", async ({ page }) => {
    await cabinet(page, {});
    expect((await layer(page)).image).toBe("none");
  });

  for (const kind of ["dots", "grid", "light", "scene", "tariff"]) {
    test(`${kind}: a layer of its own under the content`, async ({ page }) => {
      const errors = await cabinet(page, { looks: { background: kind } });
      await expect(page.locator("html")).toHaveAttribute("data-look-background", kind);
      const drawn = await layer(page);
      expect(drawn.content).toBe('""');
      expect(drawn.image).toContain("gradient");
      expect(errors).toEqual([]);
    });
  }

  test("the numbers of a pattern are the theme's", async ({ page }) => {
    await cabinet(page, {
      looks: { background: "dots" },
      tokens: { "--bg-step": "30px", "--bg-size": "4px" },
    });
    await expect.poll(async () => (await layer(page)).size).toBe("30px 30px");
  });

  test("a number outside the kind's bounds draws as the nearest bound", async ({ page }) => {
    // A grid of 6 px lines every 8 px, stored by an earlier editor: 16 px apart now.
    await cabinet(page, {
      looks: { background: "grid" },
      tokens: { "--bg-step": "8px", "--bg-size": "6px", "--bg-alpha": "60%" },
    });
    await expect.poll(async () => (await layer(page)).size).toBe("16px 16px");
  });

  test("a light moves on its own layer, by transform or opacity alone", async ({ page }) => {
    const motion = (pseudo = "::before") =>
      page.locator(".app-shell").evaluate((shell, which) => {
        const style = getComputedStyle(shell, which);
        return { name: style.animationName, duration: style.animationDuration };
      }, pseudo);
    for (const [kind, name, keyframes, pseudo] of [
      ["light", "drift", "bg-drift", "::before"],
      ["scene", "spin", "bg-spin", "::before"],
      ["tariff", "breathe", "bg-breathe", "::before"],
      ["light", "shimmer", "bg-shimmer", "::after"],
    ] as const) {
      await cabinet(page, {
        looks: { background: kind, bg_motion: name },
        tokens: { "--bg-speed": "5" },
      });
      await expect(page.locator("html")).toHaveAttribute("data-bg-motion", name);
      await expect.poll(async () => (await motion(pseudo)).name).toBe(keyframes);
    }
    // Faster is shorter: the pace 5 against 1.
    await cabinet(page, {
      looks: { background: "light", bg_motion: "drift" },
      tokens: { "--bg-speed": "1" },
    });
    const slow = parseFloat((await motion()).duration);
    await cabinet(page, {
      looks: { background: "light", bg_motion: "drift" },
      tokens: { "--bg-speed": "5" },
    });
    expect(parseFloat((await motion()).duration)).toBeLessThan(slow);
    // Every keyframe of a light changes nothing but the transform and the opacity.
    const properties = await page.evaluate(() => {
      const seen = new Set<string>();
      for (const sheet of document.styleSheets)
        for (const rule of [...sheet.cssRules].flatMap((item) =>
          "cssRules" in item ? [item, ...(item as CSSGroupingRule).cssRules] : [item]
        ))
          if (rule instanceof CSSKeyframesRule && rule.name.startsWith("bg-"))
            for (const frame of rule.cssRules)
              for (const property of (frame as CSSKeyframeRule).style) seen.add(property);
      return [...seen].sort();
    });
    expect(properties).toEqual(["opacity", "transform"]);
  });

  test("a light stands still without motion", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await cabinet(page, { looks: { background: "light", bg_motion: "drift" } });
    await expect(page.locator("html")).toHaveAttribute("data-bg-motion", "drift");
    expect(
      await page
        .locator(".app-shell")
        .evaluate((shell) => getComputedStyle(shell, "::before").animationName)
    ).toBe("none");
  });

  const shapes = (page: Page) =>
    page.locator(".app-shell").evaluate((shell) => {
      const style = getComputedStyle(shell, "::before");
      return {
        name: style.animationName,
        size: style.width,
        place: `${style.left} ${style.top}`,
        opacity: style.opacity,
        glow: getComputedStyle(shell, "::after").animationName,
      };
    });

  test("the shapes drift or breathe, each design in its own way", async ({ page }) => {
    for (const [design, drift] of [
      ["spheres", "bg-shapes-drift"],
      ["rings", "bg-shapes-drift"],
      ["ribbons", "bg-ribbons-drift"],
    ] as const)
      for (const [motion, keyframes] of [
        ["drift", drift],
        ["breathe", "bg-shapes-breathe"],
      ] as const) {
        await cabinet(page, {
          looks: { background: "shapes", bg_design: design, bg_motion: motion },
          tokens: { "--bg-speed": "5" },
        });
        await expect(page.locator("html")).toHaveAttribute("data-bg-motion", motion);
        await expect.poll(async () => (await shapes(page)).name).toBe(keyframes);
        // The wide glow stays.
        expect((await shapes(page)).glow).toBe("none");
      }
  });

  test("the shapes stand exactly as they are without a motion of their own", async ({ page }) => {
    const looks = { background: "shapes", bg_design: "ribbons" };
    await cabinet(page, { looks });
    const still = await shapes(page);
    expect(still.name).toBe("none");
    // Motions made for a light, and the theme's «No motion».
    const others: Record<string, string>[] = [
      { bg_motion: "shimmer" },
      { bg_motion: "spin" },
      { bg_motion: "drift", motion: "none" },
      { bg_motion: "breathe", motion: "none" },
    ];
    for (const more of others) {
      await cabinet(page, { looks: { ...looks, ...more } });
      await expect(page.locator("html")).toHaveAttribute("data-bg-motion", more.bg_motion);
      expect(await shapes(page), JSON.stringify(more)).toEqual(still);
    }
    await page.emulateMedia({ reducedMotion: "reduce" });
    await cabinet(page, { looks: { ...looks, bg_motion: "drift" } });
    await expect(page.locator("html")).toHaveAttribute("data-bg-motion", "drift");
    expect(await shapes(page)).toEqual(still);
  });

  for (const variant of ["dark", "light"] as const)
    test(`the grain is on the shapes and leaves the page its colour: ${variant}`, async ({
      page,
    }) => {
      // Red, green and blue of a part of the screen on average, and how far its dots differ.
      const part = async (clip: { x: number; y: number; width: number; height: number }) => {
        const picture = (await page.screenshot({ clip })).toString("base64");
        return page.evaluate(async (data) => {
          const blob = await (await fetch(`data:image/png;base64,${data}`)).blob();
          const bitmap = await createImageBitmap(blob);
          const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
          const context = canvas.getContext("2d")!;
          context.drawImage(bitmap, 0, 0);
          const dots = context.getImageData(0, 0, bitmap.width, bitmap.height).data;
          const light: number[] = [];
          for (let at = 0; at < dots.length; at += 4)
            light.push((dots[at] + dots[at + 1] + dots[at + 2]) / 3);
          const mean = light.reduce((sum, value) => sum + value, 0) / light.length;
          const spread = light.reduce((sum, value) => sum + (value - mean) ** 2, 0) / light.length;
          return { mean, spread: Math.sqrt(spread) };
        }, picture);
      };
      const ground = { x: 10, y: 10, width: 120, height: 120 };
      const seen: Record<string, { page: number; shape: number }> = {};
      for (const grain of ["none", "strong"]) {
        const looks = { background: "shapes", bg_design: "spheres", bg_grain: grain };
        const bg = variant === "light" ? "#f5f7fb" : "#05080c";
        await cabinet(page, { looks, tokens: { bg } }, variant);
        await page.addStyleTag({ content: ".phone-screen { visibility: hidden; }" });
        const box = await page.locator(".app-shell").evaluate((shell) => {
          const style = getComputedStyle(shell, "::before");
          return {
            x: parseFloat(style.left),
            y: parseFloat(style.top),
            size: parseFloat(style.width),
          };
        });
        // The middle of the large sphere.
        const sphere = { x: box.x + box.size * 0.6, y: box.y + box.size * 0.4 };
        seen[grain] = {
          page: (await part(ground)).mean,
          shape: (await part({ ...sphere, width: 24, height: 24 })).spread,
        };
        await page.unrouteAll({ behavior: "ignoreErrors" });
      }
      expect(Math.abs(seen.strong.page - seen.none.page)).toBeLessThan(2);
      expect(seen.strong.shape).toBeGreaterThan(seen.none.shape + 4);
    });

  test("no edge of the picture of the shapes comes into sight, at rest or moving", async ({
    page,
  }) => {
    // The cut sides of a picture, as parts of its square: the ribbons' ends.
    // The spheres and the rings end inside their picture.
    const cuts = {
      ribbons: [
        [0, 0, 0, 0.49],
        [0, 0, 0.05, 0],
        [1, 0.34, 1, 1],
        [0.8, 1, 1, 1],
      ],
    };
    for (const [design, sides] of Object.entries(cuts))
      for (const motion of ["none", "drift", "breathe"]) {
        await cabinet(page, {
          looks: { background: "shapes", bg_design: design, bg_motion: motion },
        });
        await expect(page.locator("html")).toHaveAttribute("data-bg-motion", motion);
        for (const [width, height] of [
          [320, 568],
          [390, 844],
          [430, 932],
          [844, 390],
          [768, 1024],
          [1024, 768],
          [1440, 900],
          [1920, 1080],
        ]) {
          await page.setViewportSize({ width, height });
          const inside = await page.evaluate(
            ({ sides, moves }) => {
              const shell = document.querySelector(".app-shell") as Element;
              const [run] = document
                .getAnimations()
                .filter(
                  (item) =>
                    item.effect instanceof KeyframeEffect &&
                    item.effect.target === shell &&
                    item.effect.pseudoElement === "::before"
                );
              if (Boolean(run) !== moves) return [run ? "moves" : "no motion"];
              run?.pause();
              const length = Number(run?.effect?.getComputedTiming().duration);
              const seen: string[] = [];
              for (let step = 0; step <= 10; step += 1) {
                // Short of the end: at it the way back begins.
                if (run) run.currentTime = (length * step) / 10 - (step === 10 ? 1 : 0);
                const style = getComputedStyle(shell, "::before");
                const size = parseFloat(style.width);
                const matrix = new DOMMatrix(style.transform);
                for (const [x1, y1, x2, y2] of sides)
                  for (let part = 0; part <= 50; part += 1) {
                    const point = matrix.transformPoint({
                      x: (x1 + ((x2 - x1) * part) / 50 - 0.5) * size,
                      y: (y1 + ((y2 - y1) * part) / 50 - 0.5) * size,
                    });
                    const x = parseFloat(style.left) + size / 2 + point.x;
                    const y = parseFloat(style.top) + size / 2 + point.y;
                    if (x > 0 && y > 0 && x < innerWidth && y < innerHeight)
                      seen.push(`${step}: ${Math.round(x)} ${Math.round(y)}`);
                  }
              }
              return seen;
            },
            { sides, moves: motion !== "none" }
          );
          expect(inside, `${design} ${motion} ${width}x${height}`).toEqual([]);
        }
      }
  });

  test("the menu column over moving shapes is solid, but of glass in a glass theme", async ({
    page,
  }) => {
    const blur = () =>
      page.locator(".bottom-nav").evaluate((nav) => getComputedStyle(nav).backdropFilter);
    await cabinet(page, { looks: { background: "shapes" } });
    await expect.poll(blur).toContain("blur");
    await cabinet(page, { looks: { background: "shapes", bg_motion: "drift" } });
    await expect.poll(blur).toBe("none");
    await cabinet(page, {
      looks: { background: "shapes", bg_motion: "drift", material: "glass" },
    });
    await expect(page.locator("[data-material='glass']").first()).toBeAttached();
    await expect.poll(blur).toContain("blur");
  });

  test("the light comes from where the theme says", async ({ page }) => {
    await cabinet(page, { looks: { background: "light", bg_place: "corners" } });
    const image = (await layer(page)).image;
    // An aura of three glows, two of them in the corners.
    expect(image.match(/radial-gradient/g)?.length).toBe(3);
    expect(image).toContain("at 0% 0%");
    expect(image).toContain("at 100% 100%");
  });

  for (const scheme of ["dark", "light"] as const)
    test(`every drawing of a light is a layer of its own: ${scheme}`, async ({ page }) => {
      // BACKGROUND_DESIGNS (lib/theme/background.ts): the first is the core's own.
      const designs = {
        light: ["soft", "rays", "horizon"],
        tariff: ["soft", "duo"],
      };
      for (const [kind, names] of Object.entries(designs)) {
        const seen = new Map<string, string>();
        for (const design of names) {
          await page.unrouteAll({ behavior: "ignoreErrors" });
          const looks = { background: kind, ...(design === "soft" ? {} : { bg_design: design }) };
          await cabinet(page, { looks }, scheme);
          // The light of the tariff waits for the subscription.
          await expect
            .poll(async () => (await layer(page)).image, { message: `${kind} ${design}` })
            .toContain("radial-gradient");
          const { image } = await layer(page);
          for (const [other, drawn] of seen)
            expect(image, `${kind}: ${design} against ${other}`).not.toBe(drawn);
          seen.set(design, image);
        }
      }
    });

  test("a drawing wins over a place stored beside it", async ({ page }) => {
    await cabinet(page, { looks: { background: "light", bg_place: "corners", bg_design: "rays" } });
    const image = (await layer(page)).image;
    expect(image).toContain("conic-gradient");
    expect(image).not.toContain("at 100% 100%");
  });

  test("the light of the tariff starts in the accent", async ({ page }) => {
    await cabinet(page, { looks: { background: "tariff" } });
    const colour = await page
      .locator(".app-shell")
      .evaluate((shell) => getComputedStyle(shell).getPropertyValue("--tariff-light").trim());
    expect(colour).not.toBe("");
    expect(colour).not.toBe("rgba(0, 0, 0, 0)");
  });

  test("a picture for each scheme, a shade over it", async ({ page }) => {
    await cabinet(page, {
      looks: { background: "media", bg_fit: "contain" },
      tokens: { "--bg-dim": "40%" },
      media: { dark: DARK, light: LIGHT, phone: MOBILE },
    });
    const drawn = await layer(page);
    expect(drawn.image).toContain(DARK);
    expect(drawn.image).toContain("linear-gradient");
    expect(drawn.size).toBe("contain");
  });

  test("a built-in picture covers the screen with the drawing made for it", async ({ page }) => {
    const own = { dark: "builtin:fold" };
    for (const [fit, scheme, file] of [
      ["cover", "dark", "/checkout-art/screen/fold-dark.webp"],
      ["cover", "light", "/checkout-art/screen/fold-light.webp"],
      ["contain", "dark", "/checkout-art/fold-dark.webp"],
    ] as const) {
      await page.unrouteAll({ behavior: "ignoreErrors" });
      const served = page.waitForResponse((response) => response.url().includes(file));
      await cabinet(page, { looks: { background: "media", bg_fit: fit }, media: own }, scheme);
      expect((await served).ok()).toBe(true);
      const drawn = await layer(page);
      expect(drawn.image).toContain(file);
      expect(drawn.size).toBe(fit);
    }
    // A glass figure would be cut: it is shown whole.
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await cabinet(page, { looks: { background: "media" }, media: { dark: "builtin:cube" } });
    await expect.poll(async () => (await layer(page)).image).toContain("glass/cube-dark");
    expect((await layer(page)).size).toBe("contain");
    await page.setViewportSize(PHONE);
    expect((await layer(page)).size).toBe("contain");
  });

  test("the light scheme shows the pattern behind the content", async ({ page }) => {
    await page.setViewportSize(PHONE);
    await cabinet(page, { looks: { background: "grid" } }, "light");
    await expect(page.locator(".app-shell")).toHaveClass(/theme-light/);
    // A strip of the screen with no content on it, inside the painted screen.
    const shot = () =>
      page.screenshot({
        animations: "disabled",
        clip: { x: 16, y: 40, width: 44, height: 480 },
      });
    const drawn = await shot();
    await page.evaluate(() => document.documentElement.removeAttribute("data-look-background"));
    expect((await shot()).equals(drawn)).toBe(false);
  });

  test("the light scheme takes its own picture", async ({ page }) => {
    await cabinet(
      page,
      { looks: { background: "media" }, media: { dark: DARK, light: LIGHT } },
      "light"
    );
    expect((await layer(page)).image).toContain(LIGHT);
  });
});

test.describe("the background on a phone", () => {
  test.use({ viewport: PHONE });

  test("a phone takes the picture for a phone", async ({ page }) => {
    await cabinet(page, {
      looks: { background: "media" },
      media: { dark: DARK, phone: MOBILE },
    });
    expect((await layer(page)).image).toContain(MOBILE);
  });
});

test("glass brings the shapes to an untouched background and leaves a chosen one", async ({
  page,
}) => {
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  const step = (id: string) => page.locator(`.cb-rail-item[data-step="${id}"]`).click();
  const card = (kind: string, value: string) =>
    page.locator(`.cb-options[data-kind="${kind}"] .cb-option[data-value="${value}"]`);
  const shell = page.frameLocator(".cb-editor iframe").locator('[data-part="shell"]');
  const brought = page.locator("[data-glass-background]");
  await step("surface");
  await expect(brought).toHaveCount(0);
  await card("material", "crystal").click();
  await expect(shell).toHaveAttribute("data-material", "crystal");
  await expect(shell).toHaveAttribute("data-look-background", "shapes");
  // The solid material again: the background nobody chose goes with the glass.
  await card("material", "solid").click();
  await expect(shell).not.toHaveAttribute("data-look-background", "shapes");
  await card("material", "glass").click();
  await brought.getByRole("button").click();
  await expect(card("background", "shapes")).toHaveAttribute("aria-pressed", "true");
  await card("background-design", "ribbons").click();
  await expect(shell).toHaveAttribute("data-bg-design", "ribbons");
  // Now it is the owner's: another material leaves it.
  await step("surface");
  await expect(brought).toHaveCount(0);
  await card("material", "tint").click();
  await expect(shell).toHaveAttribute("data-look-background", "shapes");
});

test("words of the start and of the sign-in part from a drawn page", async ({ page }) => {
  await page.setViewportSize(PHONE);
  // «plain» is a theme over Windows 95 with the core's surfaces: its page is drawn as any.
  await cabinet(page, { looks: { background: "shapes", surface: "plain" } });
  await page.route("**/api/me", () => {});
  await page.reload();
  const words = page.locator(".loader > div").last();
  await expect(words).toBeVisible();
  // A shop's server names the theme before the data; the demo knows it from the data only.
  await page.evaluate(() => {
    document.documentElement.setAttribute("data-look-background", "shapes");
    document.documentElement.setAttribute("data-look-surface", "plain");
  });
  expect(await words.evaluate((node) => getComputedStyle(node).backgroundColor)).not.toBe(
    "rgba(0, 0, 0, 0)"
  );
  // The heading of the sign-in, put into the same page: the rule is by its class.
  await page.evaluate(() => {
    const brand = document.createElement("div");
    brand.className = "login-brand";
    brand.innerHTML = "<h1>Shop</h1>";
    document.querySelector(".app-shell")?.append(brand);
  });
  expect(
    await page.locator(".login-brand h1").evaluate((node) => getComputedStyle(node).textShadow)
  ).not.toBe("none");
});
