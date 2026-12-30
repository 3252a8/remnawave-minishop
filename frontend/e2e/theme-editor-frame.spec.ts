import { expect, test, type Page } from "@playwright/test";

// The frame of the theme editor: it covers the panel beneath, its list of sections keeps
// the line under every name, a choice of seven cards stays even, the names of a scale
// stand under their stops, and the phone of the preview is seen in either scheme.

const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

async function openEditor(page: Page, scheme = "dark") {
  await page.goto(`${url}&theme_preview=${scheme}`);
  await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
  await page.locator(".cb-editor").waitFor();
}

async function section(page: Page, step: string) {
  await page.locator(`.cb-rail-item[data-step="${step}"]`).click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", step);
}

const alpha = (color: string) => {
  const match = /rgba?\(([^)]+)\)/.exec(color);
  const parts = match ? match[1].split(/[ ,/]+/).filter(Boolean) : [];
  return parts.length > 3 ? Number(parts[3]) : 1;
};

test.describe("the frame of the theme editor", () => {
  test.use({ viewport: { width: 1440, height: 900 }, colorScheme: "dark" });

  test("covers the panel beneath with an opaque shade", async ({ page }) => {
    await openEditor(page);
    const shade = await page
      .locator(".dialog:has(> .cb-editor-dialog) > .dialog-backdrop")
      .evaluate((node) => getComputedStyle(node).backgroundColor);
    expect(alpha(shade)).toBe(1);
  });

  test("keeps the line under every section, of two lines too", async ({ page }) => {
    await openEditor(page);
    const clipped = await page.locator(".cb-rail-item").evaluateAll((items) =>
      items
        .filter((item) => {
          const line = item.querySelector("small");
          if (!line) return false;
          return line.getBoundingClientRect().bottom > item.getBoundingClientRect().bottom + 0.5;
        })
        .map((item) => item.getAttribute("data-step"))
    );
    expect(clipped).toEqual([]);
    await expect(page.locator('.cb-rail-item[data-step="motion"] small')).toBeVisible();
  });

  test("lists the menu's icons in lines, all of them on one screen", async ({ page }) => {
    await openEditor(page);
    await section(page, "icons");
    const rows = page.locator('[data-section="icon-set"] [data-icon-row]');
    await expect(rows).toHaveCount(6);
    for (const row of await rows.all()) {
      // The core's icon and the ways to one's own; nothing to put back yet.
      await expect(row).toHaveAttribute("data-icon-row", "core");
      await expect(row.locator("[data-icon] svg")).toHaveCount(1);
      await expect(row.locator("[data-media-open]")).toBeVisible();
      await expect(row.locator("[data-icon-reset]")).toHaveCount(0);
      await expect(row).toBeInViewport({ ratio: 1 });
    }
    // A picture of one's own: drawn in the line, and one click puts the core's back.
    const home = rows.first();
    await home.locator('input[type="file"]').setInputFiles({
      name: "home.svg",
      mimeType: "image/svg+xml",
      buffer: Buffer.from(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/></svg>'
      ),
    });
    await expect(home).toHaveAttribute("data-icon-row", "own");
    await home.locator("[data-icon-reset]").click();
    await expect(home).toHaveAttribute("data-icon-row", "core");
    // The library has the picture now, for any item.
    await rows.nth(1).locator("[data-media-open]").click();
    const library = page.locator(".media-dialog");
    // A drawing is a background of the whole screen, and the tab says so.
    await library.locator('[data-media-tab="pictures"]').click();
    await expect(library.locator("[data-media-off]")).toContainText("фон во весь экран");
    await library.locator('[data-media-tab="uploaded"]').click();
    await library.locator(".cb-picture-choice[data-uploaded]").first().click();
    await library.locator("[data-media-choose]").click();
    await expect(rows.nth(1)).toHaveAttribute("data-icon-row", "own");
  });

  test("a glass figure stands for an icon of the menu in its own colours", async ({ page }) => {
    await openEditor(page);
    await section(page, "icons");
    const set = page.locator('[data-section="icon-set"]');
    const row = set.locator("[data-icon-row]").first();
    await row.locator("[data-media-open]").click();
    const library = page.locator(".media-dialog");
    await library.locator('[data-media-tab="figures"]').click();
    await expect(library.locator("[data-media-off]")).toHaveCount(0);
    await library.locator('[data-picture="builtin:crown"]').click();
    await library.locator("[data-media-choose]").click();
    await expect(row.locator("[data-icon] img")).toHaveAttribute("src", /crown-small\.webp\?v=/);
    // The choice of the colour is about uploaded pictures: a figure has its own.
    const color = set.getByRole("group", { name: "Загруженные картинки" });
    await expect(color).toHaveCount(0);

    const app = page.frameLocator(".theme-preview-frame");
    const icon = (item: string) => app.locator(`.bottom-nav [data-nav-item="${item}"] svg`);
    await expect(icon("home")).toHaveCSS("background-image", /crown-small\.webp/);
    await expect(icon("home")).toHaveCSS("background-color", / 0\)$/);
    await expect(icon("home").locator("> *").first()).toHaveCSS("opacity", "0");
    await expect(icon("support").locator("> *").first()).toHaveCSS("opacity", "1");

    // An uploaded picture beside it: the item's colour, or its own by the choice.
    await set
      .locator("[data-icon-row]")
      .nth(4)
      .locator('input[type="file"]')
      .setInputFiles({
        name: "support.svg",
        mimeType: "image/svg+xml",
        buffer: Buffer.from(
          '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="#d33"/></svg>'
        ),
      });
    await expect(icon("support")).toHaveCSS("mask-image", /data:image\/svg/);
    await expect(icon("support")).toHaveCSS("background-image", "none");
    await color.getByRole("button", { name: "Свои цвета" }).click();
    await expect(icon("support")).toHaveCSS("mask-image", "none");
    await expect(icon("support")).toHaveCSS("background-image", /data:image\/svg/);
    await expect(icon("home")).toHaveCSS("background-image", /crown-small\.webp/);
  });

  test("lays seven and eight cards out by four, of one width", async ({ page }) => {
    await openEditor(page);
    for (const [step, count] of [
      ["colors", 7],
      ["backdrop", 8],
    ] as const) {
      await section(page, step);
      const widths = await page
        .locator(".cb-editor-middle .cb-options")
        .first()
        .locator(":scope > .cb-option")
        .evaluateAll((cards) =>
          cards.map((card) => Math.round(card.getBoundingClientRect().width))
        );
      expect(widths, step).toHaveLength(count);
      expect(Math.max(...widths) - Math.min(...widths), step).toBeLessThanOrEqual(1);
    }
  });

  test("stands the names of a scale under their stops", async ({ page }) => {
    await openEditor(page);
    await section(page, "shape");
    const misplaced = await page
      .locator('[data-section="radius"] .cb-steps')
      .evaluateAll((scales) =>
        scales.flatMap((scale) => {
          const dots = [...scale.querySelectorAll(".cb-steps-dot")].map((dot) => {
            const box = dot.getBoundingClientRect();
            return box.left + box.width / 2;
          });
          const card = scale.closest(".cb-card")!.getBoundingClientRect();
          const labels = [...scale.querySelectorAll<HTMLElement>(".cb-steps-labels button")];
          const track = scale.querySelector(".cb-steps-labels")!.getBoundingClientRect();
          return (
            labels
              .map((label, stop) => {
                const box = label.getBoundingClientRect();
                const off = Math.abs(box.left + box.width / 2 - dots[stop]);
                const inside = box.left >= card.left && box.right <= card.right;
                // Centred it would reach past the track further than the finger's 12 px.
                const mayMove =
                  dots[stop] - box.width / 2 < track.left - 12.5 ||
                  dots[stop] + box.width / 2 > track.right + 12.5;
                return { text: label.textContent?.trim(), off, inside, mayMove };
              })
              // Centred under its stop; one at an end moves in only as far as it has to.
              .filter(({ off, inside, mayMove }) => !inside || (off > 1 && !mayMove))
          );
        })
      );
    expect(misplaced).toEqual([]);
  });

  test("shows the body of the preview's phone on a dark panel", async ({ page }) => {
    await openEditor(page);
    // The body's colour and the first painted colour behind it.
    const [body, panel] = await page.evaluate(() => {
      const phone = document.querySelector(".cb-preview-phone")!;
      let node = phone.parentElement;
      while (node && /rgba\(.*,\s*0\)|transparent/.test(getComputedStyle(node).backgroundColor))
        node = node.parentElement;
      return [
        getComputedStyle(phone).backgroundColor,
        node ? getComputedStyle(node).backgroundColor : "rgb(0, 0, 0)",
      ];
    });
    const light = (color: string) => {
      // rgb(…) in 0–255, a mixed colour as color(srgb …) in 0–1.
      const scale = color.startsWith("color(") ? 255 : 1;
      const [r, g, b] = (color.match(/\d+(\.\d+)?/g) || ["0", "0", "0"]).map(Number);
      return scale * (0.2126 * r + 0.7152 * g + 0.0722 * b);
    };
    expect(Math.abs(light(body) - light(panel)), `${body} on ${panel}`).toBeGreaterThan(25);
  });
});
