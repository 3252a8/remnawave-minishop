import { expect, test, type Locator, type Page } from "@playwright/test";
import { cabinet, open, type Looks } from "./theme-nav-cabinet";

// The marks of the current item differ in every format, and the names of the items always
// fit: whatever their number, language and size, no menu cuts a name, puts an item outside
// or scrolls sideways (lib/webapp/navFit.ts, styles/theme-nav.css).

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 900 };
const NAV = ".bottom-nav, .nav-seg, .nav-topbar, .nav-sheet, .nav-fab-fan";
const PLUGINS = {
  ru: ["Колесо", "Роутер", "Бонусная игра"],
  en: ["Wheel", "Router", "Bonus game"],
};

/** The settings as the shell carries them, without loading the page again. */
async function apply(page: Page, attributes: Record<string, string>, tokens: Looks = {}) {
  await page.evaluate(
    async ([attrs, vars]) => {
      const shell = document.querySelector<HTMLElement>(".app-shell")!;
      for (const name of ["active", "labels", "icon", "height", "pos", "place"])
        shell.removeAttribute(`data-nav-${name}`);
      for (const [name, value] of Object.entries(attrs)) shell.setAttribute(name, value);
      for (const [name, value] of Object.entries(vars)) shell.style.setProperty(name, value);
      await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
    },
    [attributes, tokens] as const
  );
}

const mark = (item: Locator) =>
  item.evaluate((node) => {
    const style = getComputedStyle(node);
    const probe = document.createElement("i");
    probe.style.color = "var(--accent)";
    node.append(probe);
    const accent = getComputedStyle(probe).color;
    probe.remove();
    const solid = style.backgroundColor === accent;
    const clear = style.backgroundColor === "rgba(0, 0, 0, 0)";
    const lined =
      parseFloat(style.borderTopWidth) >= 2 ||
      /no-repeat/.test(style.backgroundRepeat) ||
      (clear && style.backgroundImage === "none" && /inset/.test(style.boxShadow));
    return {
      look: solid
        ? "pill"
        : lined
          ? "line"
          : !clear || style.backgroundImage !== "none"
            ? "tint"
            : "",
      text: style.color,
      accent,
    };
  });

for (const scheme of ["dark", "light"])
  for (const [format, desktop] of [
    ["bar"],
    ["island"],
    ["seg"],
    ["sheet"],
    ["fab"],
    ["island", "column"],
    ["island", "topbar"],
  ]) {
    test(`the current item in the ${scheme} ${desktop ?? format}: a tint, a pill and a line are three looks`, async ({
      page,
    }) => {
      await page.setViewportSize(desktop ? DESKTOP : PHONE);
      const looks: Looks = { nav: format, material: "glass" };
      if (desktop) looks.nav_desktop = desktop;
      await cabinet(page, { looks, tokens: { color_scheme: scheme, "--accent": "#0a7d56" } });
      await open(page);
      if (format === "sheet" || format === "fab")
        await page.locator('[data-part="nav.toggle"]').click();
      const current = page.locator(NAV).locator('[data-nav-item="home"]');
      await expect(current).toBeVisible();
      // Without a choice the mark is the tint, in every format.
      await apply(page, {});
      const unset = await mark(current);
      expect(unset.look).toBe("tint");
      const texts = new Set<string>();
      for (const active of ["tint", "pill", "line"]) {
        await apply(page, { "data-nav-active": active });
        await expect.poll(async () => (await mark(current)).look, active).toBe(active);
        texts.add((await mark(current)).text);
      }
      // The text over the fill is not the text over the wash.
      expect(texts.size).toBeGreaterThan(1);
    });
  }

/** What is wrong with the menu drawn now: nothing, when every item and name is whole. */
const faults = (page: Page) =>
  page.evaluate((selector) => {
    const out: string[] = [];
    const nav = [...document.querySelectorAll<HTMLElement>(selector)].find((it) =>
      it.checkVisibility()
    )!;
    const menu = nav.getBoundingClientRect();
    if (menu.left < 0 || menu.right > document.documentElement.clientWidth) out.push("outside");
    if (nav.scrollWidth > nav.clientWidth) out.push("scrolls");
    let end = -Infinity;
    for (const item of nav.querySelectorAll<HTMLElement>('[data-part="nav.item"]')) {
      if (!item.checkVisibility()) continue;
      const name = item.textContent!.trim();
      const box = item.getBoundingClientRect();
      if (box.left < menu.left - 0.5 || box.right > menu.right + 0.5) out.push(`${name}: outside`);
      const column = nav.scrollHeight > 300;
      if (!column && box.left < end - 0.5) out.push(`${name}: over the item before it`);
      end = box.right;
      const icon = item.querySelector("svg")!.getBoundingClientRect();
      if (icon.top < box.top - 0.5 || icon.bottom > box.bottom + 0.5) out.push(`${name}: icon`);
      if (icon.width < 13) out.push(`${name}: icon ${icon.width} wide`);
      const label = item.querySelector<HTMLElement>(".nav-label, .bottom-nav-label")!;
      if (getComputedStyle(label).display === "none") continue;
      const drawn = label.getBoundingClientRect();
      const text = document.createRange();
      text.selectNodeContents(label);
      if (text.getBoundingClientRect().width > drawn.width + 0.5) out.push(`${name}: cut`);
      if (drawn.top < box.top - 0.5 || drawn.bottom > box.bottom + 0.5) out.push(`${name}: low`);
      const beside = icon.right <= drawn.left + 0.5;
      if (!beside && icon.bottom > drawn.top + 0.5) out.push(`${name}: under its icon`);
    }
    return out;
  }, NAV);

for (const language of ["ru", "en"] as const)
  for (const format of ["bar", "island", "seg", "column", "topbar"]) {
    const wide = format === "column" || format === "topbar";
    test(`${format} in ${language}: every item and name fits, at any size`, async ({ page }) => {
      const widths = wide ? [1024, 1440] : [320, 360, 430];
      await page.setViewportSize({ width: widths[0], height: 900 });
      await cabinet(page, {
        looks: wide ? { nav_desktop: format } : { nav: format },
        language,
        plugins: PLUGINS[language].map((label, index) => ({ id: `page${index}`, label })),
        admin: true,
        title: "A shop with a rather long name of its own",
      });
      // The longest name is the current one.
      await open(page, "devices");
      await expect(page.locator(NAV).locator('[data-nav-item="sample:page2"]')).toBeVisible();
      const wrong: Record<string, string[]> = {};
      for (const width of widths) {
        await page.setViewportSize({ width, height: 900 });
        for (const labels of ["auto", "always", "active", "none"])
          for (const [icon, height] of [
            [16, 0],
            [28, 0],
            [28, 44],
          ])
            for (const active of ["tint", "line"]) {
              await apply(
                page,
                {
                  "data-nav-labels": labels,
                  "data-nav-icon": "own",
                  "data-nav-active": active,
                  ...(height ? { "data-nav-height": "own" } : {}),
                },
                {
                  "--nav-icon": `${icon}px`,
                  "--bottom-nav-height": height ? `${height}px` : "64px",
                }
              );
              const found = await faults(page);
              if (found.length)
                wrong[`${width} ${labels} ${active} icon ${icon} height ${height}`] = found;
            }
      }
      expect(wrong).toEqual({});
    });
  }

test("the capsule names every item of the core under its icon on a common phone", async ({
  page,
}) => {
  await page.setViewportSize(PHONE);
  await cabinet(page, { looks: { nav: "seg", nav_labels: "always" }, plugins: [] });
  await open(page);
  const labels = page.locator(".nav-seg .nav-label");
  await expect(labels).toHaveCount(5);
  for (const label of await labels.all()) await expect(label).toBeInViewport({ ratio: 1 });
  // The screen leaves room under the higher capsule.
  const seg = (await page.locator(".nav-seg").boundingBox())!;
  const logo = (await page.locator('[data-part="home.logo"]').boundingBox())!;
  expect(logo.y).toBeGreaterThanOrEqual(seg.y + seg.height);
});

test("with six items «always» keeps the names the core leaves out", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await cabinet(page, { looks: { nav: "bar" }, plugins: [{ id: "wheel", label: "Колесо" }] });
  await open(page);
  const labels = page.locator(".bottom-nav [data-nav-item] .bottom-nav-label");
  await expect(labels).toHaveCount(6);
  for (const label of await labels.all()) await expect(label).toBeHidden();
  await apply(page, { "data-nav-labels": "always" });
  for (const label of await labels.all()) await expect(label).toBeInViewport({ ratio: 1 });
});
