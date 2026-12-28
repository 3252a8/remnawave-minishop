import { expect, test, type Locator, type Page } from "@playwright/test";

// Windows 95 and ASCII fill what is chosen with the accent and draw surfaces of their own:
// every word there reads in both schemes, and the windows' menus follow the scheme.

async function open(page: Page, theme: string, scheme: "dark" | "light", path: string) {
  await page.addInitScript((mode) => localStorage.setItem("rw_webapp_theme_mode_v1", mode), scheme);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(`/demo/runtime/${path}?mock=${theme}`);
  await expect(page.locator(`.app-shell.theme-variant-${scheme}`)).toBeVisible();
  await expect(page.locator("html[data-look-pending]")).toHaveCount(0);
}

/** The contrast of the words with the nearest filled surface under them. */
const contrast = (words: Locator, state?: string) =>
  words.evaluate((node, name) => {
    // Drawn anew at this very moment: the one that stands there now is read next time.
    if (!node.isConnected) return 0;
    if (name) node.setAttribute("data-state", name);
    const context = new OffscreenCanvas(1, 1).getContext("2d", { willReadFrequently: true })!;
    const paint = (color: string) => {
      context.fillStyle = color;
      context.fillRect(0, 0, 1, 1);
      return [...context.getImageData(0, 0, 1, 1).data].slice(0, 3);
    };
    const light = (color: number[]) => {
      const [r, g, b] = color.map((value) => {
        const share = value / 255;
        return share <= 0.03928 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const layers: string[] = [];
    for (let at: Element | null = node; at; at = at.parentElement)
      layers.unshift(getComputedStyle(at).backgroundColor);
    paint("#fff");
    const ground = layers.map(paint).at(-1)!;
    const ink = paint(getComputedStyle(node).color);
    const [front, back] = [light(ink), light(ground)];
    return (Math.max(front, back) + 0.05) / (Math.min(front, back) + 0.05);
  }, state);

for (const theme of ["windows95", "ascii"])
  for (const scheme of ["dark", "light"] as const)
    test(`the chosen package of traffic reads: ${theme}, ${scheme}`, async ({ page }) => {
      await open(page, theme, scheme, "home");
      await page.locator('.wide[data-webapp-action="open-regular-topup"]').click();
      const chosen = page.locator(".dialog-card .option-row.active");
      await expect(chosen).toBeVisible();
      for (const words of await chosen.locator("strong, small, em").all())
        expect(await contrast(words), await words.innerText()).toBeGreaterThan(4.5);
      const other = page.locator(".dialog-card .option-row:not(.active) em").first();
      expect(await contrast(other)).toBeGreaterThan(4.5);
    });

for (const scheme of ["dark", "light"] as const) {
  test(`the menus of Windows 95 follow the scheme: ${scheme}`, async ({ page }) => {
    await open(page, "windows95", scheme, "settings");
    await page.locator(".theme-select-trigger").click();
    const items = page.locator(".language-select-item:not([data-selected])");
    await expect(items.first()).toBeVisible();
    for (const item of await items.all()) expect(await contrast(item)).toBeGreaterThan(4.5);
  });

  test(`the state of the servers in Windows 95: ${scheme}`, async ({ page }) => {
    await open(page, "windows95", scheme, "status");
    const card = page.locator(".status-overview");
    const [title, line] = [card.locator("h2"), card.locator("p")];
    await expect(title).toBeVisible();
    // The caption bar is a row of its own: the words stand side by side, not on each other.
    const [one, two] = [(await title.boundingBox())!, (await line.boundingBox())!];
    expect(one.x + one.width <= two.x || one.y + one.height <= two.y).toBe(true);
    // A server that works has no red dot: red marks what is unread.
    await expect(page.locator(".status-item-online").first()).toHaveCSS(
      "background-color",
      "rgb(34, 197, 94)"
    );
    expect(await contrast(page.locator(".status-topbar p"))).toBeGreaterThan(4);
  });
}

test("a document among the settings of Windows 95 reads by night", async ({ page }) => {
  await open(page, "windows95", "dark", "settings");
  // The demo has buttons there, a shop's own document is a link (SettingsScreen.svelte).
  await page
    .locator(".settings-row")
    .last()
    .evaluate((row) => {
      row.insertAdjacentHTML(
        "beforebegin",
        '<a class="settings-row settings-row-policy" href="#rules"><span><strong>Правила</strong></span></a>'
      );
    });
  expect(await contrast(page.locator("a.settings-row-policy strong"))).toBeGreaterThan(4.5);
});

test("the state of the devices reads in Windows 95 by day", async ({ page }) => {
  await open(page, "windows95", "light", "devices");
  const words = page.locator(".devices-progress-status");
  await expect(words).toBeVisible();
  // The words of a free place and those of the limit, whichever the demo is at.
  for (const state of ["available", "reached"])
    await expect.poll(() => contrast(words, state), { message: state }).toBeGreaterThan(4.5);
});

for (const scheme of ["dark", "light"] as const)
  test(`the icon of a button in ASCII turns over with it: ${scheme}`, async ({ page }) => {
    await open(page, "ascii", scheme, "devices");
    // On a phone the button stays under the pointer after a tap.
    for (const size of [
      { width: 390, height: 844 },
      { width: 1280, height: 900 },
    ]) {
      await page.setViewportSize(size);
      const buttons = page.locator("main .btn:not(.btn-primary):has(svg.lucide)");
      await expect(buttons.first()).toBeVisible();
      for (const button of (await buttons.all()).slice(0, 4)) {
        const ground = () => button.evaluate((node) => getComputedStyle(node).backgroundColor);
        await page.mouse.move(0, 0);
        const rest = await ground();
        await button.hover();
        await expect.poll(ground).not.toBe(rest);
        // The colours come over a moment: the first of them are still those at rest.
        await button.evaluate((node) =>
          Promise.all(node.getAnimations({ subtree: true }).map((run) => run.finished))
        );
        const icon = button.locator("svg.lucide").first();
        expect(await contrast(icon)).toBeGreaterThan(4.5);
        const [stroke, ink] = await icon.evaluate((node) => [
          getComputedStyle(node).stroke,
          getComputedStyle(node.closest(".btn")!).color,
        ]);
        expect(stroke).toBe(ink);
      }
    }
  });

/** A material or a background of a theme, on the page the demo opened. */
const look = (page: Page, name: string, value: string) =>
  page.evaluate(([key, next]) => document.documentElement.setAttribute(key, next), [name, value]);
/** Its colours have passed over to the new ones. */
const settled = async (part: Locator) => {
  await part.evaluate(() => new Promise((done) => requestAnimationFrame(() => done(null))));
  await part.evaluate((node) =>
    Promise.all(node.getAnimations().map((motion) => motion.finished.catch(() => {})))
  );
};
const paintOf = (part: Locator) =>
  part.evaluate((node) => {
    const style = getComputedStyle(node);
    return { image: style.backgroundImage, color: style.backgroundColor };
  });

test("glass draws the windows that open beside the shell", async ({ page }) => {
  await page.goto("/demo/runtime/app/?mock=trial-captcha");
  await page.getByRole("button", { name: "Попробовать бесплатно" }).click();
  const window = page.locator("body > .dialog .dialog-card");
  await expect(window).toBeVisible();
  for (const material of ["glass", "crystal"]) {
    await look(page, "data-material", material);
    // Without the values of glass there would be no fill at all: the page under the words.
    expect((await paintOf(window)).image, material).toContain("gradient");
    const button = await paintOf(window.locator(".btn-primary"));
    expect(button.image !== "none" || button.color !== "rgba(0, 0, 0, 0)", material).toBe(true);
  }
});

test("the steps of the installation let glass see the page under them", async ({ page }) => {
  await page.goto("/demo/runtime/install?mock=checkout-addons");
  await expect(page.locator(".install-step").first()).toBeVisible();
  await look(page, "data-material", "glass");
  // A box that waits to fade is a root of its own for what blurs the page behind it.
  const waits = await page
    .locator(".install-step-motion, .install-subscription-motion")
    .evaluateAll((nodes) => nodes.map((node) => getComputedStyle(node).willChange));
  expect(waits.length).toBeGreaterThan(1);
  expect(new Set(waits)).toEqual(new Set(["auto"]));
});

test("the words under the sign-in have a ground over a drawn page", async ({ page }) => {
  await page.goto("/demo/runtime/login?mock=auth");
  const words = page.locator(".auth-legal");
  await expect(words).toBeVisible();
  expect((await paintOf(words)).color).toBe("rgba(0, 0, 0, 0)");
  for (const background of ["shapes", "media", "scene"]) {
    await look(page, "data-look-background", background);
    await expect
      .poll(async () => (await paintOf(words)).color, { message: background })
      .not.toBe("rgba(0, 0, 0, 0)");
  }
});

test("a chosen row of Windows 95 is written in the ink of its accent", async ({ page }) => {
  await open(page, "windows95", "dark", "home");
  await page.locator('.wide[data-webapp-action="open-regular-topup"]').click();
  const name = page.locator(".dialog-card .option-row.active strong");
  await expect(name).toBeVisible();
  // A light accent of the owner's comes with a dark ink: white on it was 2:1.
  await page.addStyleTag({
    content: ".app-shell { --accent: #38bdf8 !important; --accent-contrast: #04121c !important; }",
  });
  await expect.poll(() => contrast(name)).toBeGreaterThan(4.5);
});

test("the heading of a promo code in Windows 95 by night follows the owner's accent", async ({
  page,
}) => {
  await open(page, "windows95", "dark", "invite");
  const heading = page.locator(".card-heading-accent").first();
  await expect(heading).toBeVisible();
  expect(await contrast(heading)).toBeGreaterThan(4.5);
  await page
    .locator(".app-shell")
    .evaluate((shell: HTMLElement) => shell.style.setProperty("--accent", "#ffcc00"));
  await settled(heading);
  const [red, , blue] = await heading.evaluate((node) => {
    const context = new OffscreenCanvas(1, 1).getContext("2d")!;
    context.fillStyle = getComputedStyle(node).color;
    context.fillRect(0, 0, 1, 1);
    return [...context.getImageData(0, 0, 1, 1).data];
  });
  expect(red).toBeGreaterThan(blue + 40);
  expect(await contrast(heading)).toBeGreaterThan(4.5);
});

test("a field on light glass keeps an outline", async ({ page }) => {
  await open(page, "dark", "light", "invite");
  const field = page.locator(".promo-code-input");
  await expect(field).toBeVisible();
  await look(page, "data-material", "glass");
  await settled(field);
  const light = await field.evaluate((node) => {
    const context = new OffscreenCanvas(1, 1).getContext("2d")!;
    context.fillStyle = "#fff";
    context.fillRect(0, 0, 1, 1);
    context.fillStyle = getComputedStyle(node).borderTopColor;
    context.fillRect(0, 0, 1, 1);
    return Math.max(...[...context.getImageData(0, 0, 1, 1).data].slice(0, 3));
  });
  expect(light).toBeLessThan(170);
});

test("a material keeps the words of its base readable", async ({ page }) => {
  await open(page, "ascii", "dark", "home");
  await look(page, "data-material", "glass");
  const tab = page.locator(".bottom-nav button.active .bottom-nav-label");
  await settled(page.locator(".bottom-nav button.active"));
  expect(await contrast(tab), "the open tab of ASCII on glass").toBeGreaterThan(4.5);

  await open(page, "dark", "dark", "support/new");
  await look(page, "data-material", "tint");
  const caption = page.locator(".support-choice-field > span").first();
  await settled(caption);
  expect(await contrast(caption), "a quiet caption on a tint").toBeGreaterThan(4.5);

  await open(page, "windows95", "dark", "home");
  await look(page, "data-material", "outline");
  await page.locator('.wide[data-webapp-action="open-regular-topup"]').click();
  // The grey of a panel, not the desktop.
  await expect(page.locator(".dialog-card")).toHaveCSS("background-color", "rgb(45, 45, 45)");
});

test("the open tab of the support reads under the pointer in Windows 95", async ({ page }) => {
  await open(page, "windows95", "light", "support");
  const tab = page.locator('.support-status-tabs-trigger[data-state="active"]');
  await tab.hover();
  await settled(tab);
  expect(await contrast(tab.locator("span").first())).toBeGreaterThan(4.5);
});

/** A theme of its own settings, previewed as the admin's «Look at it» does (`?theme_preview=own`). */
async function wear(
  page: Page,
  looks: Record<string, string>,
  tokens: Record<string, string> = {}
) {
  await page.addInitScript(
    ([given, own]) => {
      const theme = {
        key: "own",
        names: { ru: "Own", en: "Own" },
        enabled: true,
        active_variant: "dark",
        tokens: { color_scheme: "dark", ...own },
        variants: { dark: { color_scheme: "dark" } },
        looks: given,
      };
      localStorage.setItem(
        "rw_webapp_theme_preview_v1",
        JSON.stringify({
          preview_key: "own",
          catalog: { default_theme: "own", themes: [theme] },
          expires_at: 4102444800000,
        })
      );
    },
    [looks, tokens] as const
  );
}

test("a higher button moves the row under it down, and the code's cells have no frame over them", async ({
  page,
}) => {
  await wear(page, { button_height: "own" }, { "--theme-button-height": "64px" });
  await page.goto("/demo/runtime/home?theme_preview=own");
  await page.locator('.wide[data-webapp-action="open-regular-topup"]').click();
  const action = page.locator(".checkout-promo-action .btn");
  await expect(action).toHaveCSS("min-height", "64px");
  const over = await action.evaluate((button) => {
    const row = button.closest(".checkout-promo-row")!;
    return button.getBoundingClientRect().bottom - row.getBoundingClientRect().bottom;
  });
  expect(over).toBeLessThanOrEqual(0.5);

  await page.goto("/demo/runtime/settings/security?theme_preview=own");
  await page.locator(".settings-row", { hasText: "Изменить адрес почты" }).click();
  await expect(page.locator(".otp-slots")).toBeVisible();
  await expect(page.locator(".otp-input-wrap input")).not.toHaveAttribute("data-part-base");
});

test("a window on the whole screen of a computer keeps its content in a column", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await wear(page, { dialog_place: "page" });
  await page.goto("/demo/runtime/devices?mock=devices&theme_preview=own");
  await page.getByRole("button", { name: "Переименовать" }).first().click();
  const save = page.locator(".dialog--page .dialog-card .btn-primary");
  await expect(save).toBeVisible();
  const box = (await save.boundingBox())!;
  expect(box.width).toBeLessThanOrEqual(560);
  expect(Math.abs(box.x + box.width / 2 - 720)).toBeLessThan(12);
});
