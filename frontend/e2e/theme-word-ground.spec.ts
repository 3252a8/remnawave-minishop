import { expect, test, type FrameLocator } from "@playwright/test";
import { SCREEN_REGISTRIES } from "../src/lib/theme/screensComposition";
import { drawDraft, openPreview, still, type Screen } from "./theme-cabinet-preview";
import { wordContrasts } from "./word-contrast";

// Over the shapes, a picture or a scene of the background every word of the cabinet has a
// ground: the material of its card, or a label of its own where it lies on the page itself. A
// view that drops the ground of its group, or a new part no material reaches, fails here.

const PHONE = { width: 390, height: 2400 };
const BACKGROUND = { kind: "shapes", params: { design: "spheres", alpha: 60 } };
/** The shop's name and the words under round buttons are parted from the page by a halo. */
const HALO = '.home-brand, .brand-row, .action-stack[data-layout="icons"]';

/** The words the page is seen through, by their block. */
const onPage = (app: FrameLocator) =>
  app.locator(".app-shell").evaluate((shell, halo) => {
    const context = document.createElement("canvas").getContext("2d", {
      willReadFrequently: true,
    })!;
    const alpha = (color: string) => {
      context.clearRect(0, 0, 1, 1);
      context.fillStyle = color;
      context.fillRect(0, 0, 1, 1);
      return context.getImageData(0, 0, 1, 1).data[3] / 255;
    };
    const found = new Set<string>();
    const texts = document.createTreeWalker(shell, NodeFilter.SHOW_TEXT);
    for (let text = texts.nextNode(); text; text = texts.nextNode()) {
      const element = text.parentElement!;
      if (!text.textContent!.trim() || !element.checkVisibility()) continue;
      if (element.closest(`.sr-only, svg, ${halo}`) || element.offsetWidth < 2) continue;
      let clear = 1;
      let ground = false;
      for (let at: Element | null = element; at && at !== shell; at = at.parentElement) {
        const style = getComputedStyle(at);
        clear *= 1 - alpha(style.backgroundColor);
        ground ||= style.backdropFilter !== "none" || clear < 0.25;
        ground ||= style.backgroundImage !== "none" && style.backgroundClip !== "text";
      }
      const block = element.closest<HTMLElement>("[data-block]")?.dataset;
      if (!ground)
        found.add(`${block?.block ?? ""}:${block?.variant ?? ""} ${text.textContent!.trim()}`);
    }
    return [...found];
  }, HALO);

const TABS = { devices: "devices", bonuses: "invite", settings: "settings", support: "support" };

for (const kind of ["solid", "glass", "crystal", "tint", "outline"])
  test(`every view of the blocks gives its words a ground: ${kind}`, async ({ page }) => {
    test.setTimeout(120_000);
    await openPreview(page, PHONE);
    for (const [screen, tab] of Object.entries(TABS)) {
      const { blocks, variants } = SCREEN_REGISTRIES[screen as keyof typeof TABS] as {
        blocks: readonly string[];
        variants: Partial<Record<string, readonly string[]>>;
      };
      const views = Math.max(...blocks.map((type) => variants[type]?.length ?? 1));
      for (let view = 0; view < views; view++) {
        const list = blocks.map((type) => {
          const own = variants[type];
          return own ? { type, variant: own[view % own.length] } : { type };
        });
        const app = await drawDraft(
          page,
          {
            style: { material: { kind }, background: BACKGROUND },
            screens: { cabinet: { [screen]: { blocks: list } } },
          },
          { screen: tab as Screen }
        );
        await app.locator(".app-shell").evaluate(still);
        expect(await onPage(app), `${screen}, view ${view}`).toEqual([]);
      }
    }
  });

test("the pages outside the composition have a ground too", async ({ page }) => {
  await page.setViewportSize(PHONE);
  for (const path of ["settings/payments", "settings/security", "status", "install"]) {
    await page.goto(`/demo/runtime/${path}`);
    await expect(page.locator(".app-shell main").first()).toBeVisible();
    await page.evaluate(() => {
      document.documentElement.setAttribute("data-material", "glass");
      document.documentElement.setAttribute("data-look-background", "shapes");
    });
    const app = page as unknown as FrameLocator;
    if (path === "settings/payments") {
      // A payment is a card on a phone: glass as the others.
      const rows = page.locator("tr.ph-row");
      await expect(rows.first()).toBeVisible();
      for (const row of (await rows.all()).slice(0, 3))
        expect(await row.evaluate((node) => getComputedStyle(node).backdropFilter)).toContain(
          "blur"
        );
    }
    // Quiet by their colour: an opacity lets the shape under the glass into the words.
    if (path === "status") await expect(page.locator(".status-topbar p")).toHaveCSS("opacity", "1");
    await expect.poll(() => onPage(app), { message: path }).toEqual([]);
  }
});

test("the promo ticket and the traffic read on light glass over a dark figure", async ({
  page,
}) => {
  const figures = ["builtin:globe", "builtin:shield", "builtin:spark"];
  const style = {
    material: { kind: "crystal" },
    background: { kind: "shapes", params: { design: "figures", alpha: 60 }, media: { figures } },
    variants: { light: { tokens: { accent: "#00a859", accent_contrast: "#ffffff" } } },
  };
  // The list is long enough to put the ticket where the figure is.
  const bonuses = { blocks: [{ type: "gifts" }, { type: "codes", variant: "ticket" }] };
  const home = { blocks: [{ type: "traffic" }, { type: "subscription" }] };
  for (const [width, height] of [
    [390, 1500],
    [1280, 1600],
  ]) {
    await openPreview(page, { width, height });
    for (const [screen, words] of [
      ["invite", ".code-ticket-stub"],
      ["home", '[data-block="traffic"]'],
    ] as const) {
      const app = await drawDraft(
        page,
        { style, screens: { cabinet: { bonuses, home } } },
        { screen, variant: "light", customer: "bonuses_none" }
      );
      await app.locator(".app-shell").evaluate(still);
      // Wherever the figure is: the part goes over every place of it.
      const part = app.locator(words).first();
      await expect(part).toBeVisible();
      let read = 0;
      for (const top of [0, 200, 400, 600, 800]) {
        await part.evaluate((node, y) => {
          const cell = node.closest<HTMLElement>("[data-block]")!;
          cell.style.position = "relative";
          cell.style.top = "0";
          cell.style.top = `${y - cell.getBoundingClientRect().top}px`;
          cell.style.zIndex = "2";
        }, top);
        const found = await wordContrasts(page, app, words);
        for (const { key, contrast, needed } of found)
          expect(contrast, `${screen} ${width}: ${key}`).toBeGreaterThan(needed);
        read += found.length;
      }
      expect(read, `${screen} ${width}`).toBeGreaterThan(4);
    }
  }
});
