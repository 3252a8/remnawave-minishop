import { expect, test, type FrameLocator } from "@playwright/test";
import { brokenWords, drawDraft, openPreview, still, type Screen } from "./theme-cabinet-preview";
import { randomTheme } from "./theme-random";

// The five screens of the cabinet with random settings of the editor (theme-random.ts), a few
// for every width: whatever an owner puts together, the words are whole, nothing leaves the
// screen or lies on another block, and everything can be scrolled to. A failure names the seed:
// `randomTheme(<seed>)` is the theme.

const SCREENS: readonly Screen[] = ["home", "devices", "invite", "support", "settings"];
const CUSTOMERS = ["", "expiring", "inactive", "trial", "depleted"];
const THEMES = 6;
const LONG_WORD = 12;

/** What is wrong on the screen as it is drawn. */
function faults(shell: HTMLElement | SVGElement): string[] {
  const found: string[] = [];
  const width = document.documentElement.clientWidth;
  const scroller = shell.querySelector(".phone-screen")!;
  const scrolled = scroller.scrollTop + document.documentElement.scrollTop;
  const seen = (node: Element) => {
    const box = node.getBoundingClientRect();
    return node.checkVisibility() && box.width > 2 && box.height > 2;
  };
  // A row that scrolls by itself (the statuses of «Support») is wider than the screen.
  const inRow = (node: Element) => {
    for (let at: Element | null = node; at && at !== scroller; at = at.parentElement)
      if (/auto|scroll/.test(getComputedStyle(at).overflowX)) return true;
    return false;
  };
  const cells = [...shell.querySelectorAll(":is(.home-cell, .screen-cell)")].filter(seen);
  const boxes = cells.map((cell) => cell.getBoundingClientRect());
  const name = (index: number) => (cells[index] as HTMLElement).dataset.block;
  const joined = shell.querySelector("[data-join]");
  boxes.forEach((box, index) => {
    if (box.top + scrolled < 0) found.push(`${name(index)} is above what scrolls`);
    for (let other = index + 1; !joined && other < boxes.length; other++) {
      const next = boxes[other];
      const x = Math.min(box.right, next.right) - Math.max(box.left, next.left);
      const y = Math.min(box.bottom, next.bottom) - Math.max(box.top, next.top);
      if (x > 2 && y > 2) found.push(`${name(index)} lies on ${name(other)}`);
    }
  });
  for (const node of shell.querySelectorAll("button, a[href], input, h1, h2, h3, p, strong")) {
    const box = node.getBoundingClientRect();
    if (!seen(node) || inRow(node) || node.closest(".sr-only")) continue;
    if (box.left < -1 || box.right > width + 1)
      found.push(`${node.localName} «${node.textContent?.trim().slice(0, 24)}» is off the screen`);
  }
  return found;
}

async function check(app: FrameLocator, about: string): Promise<void> {
  const shell = app.locator(".app-shell");
  await expect(
    app.locator(".app-shell main:not([data-left], .screen-loading)").first()
  ).toBeVisible();
  // The data of a screen and the fonts of the theme come after its first frame: before them
  // there is nothing yet that could be wrong.
  await shell.evaluate(still);
  await expect.poll(() => shell.evaluate(faults), { message: about }).toEqual([]);
  const words = shell.locator(":is(main, section).home-layout, .content").first();
  // A word of more letters has no whole line in half of a small phone, whatever the theme.
  const broken = async () =>
    (await words.evaluate(brokenWords)).filter((word) => word.length <= LONG_WORD);
  await expect.poll(broken, { message: about }).toEqual([]);
}

for (const [index, [width, height]] of [
  [320, 640],
  [390, 844],
  [768, 1024],
  [1024, 768],
  [1440, 900],
].entries())
  test(`random themes at ${width} px`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await openPreview(page, { width, height });
    const first = index * THEMES + 1;
    for (let seed = first; seed <= (index + 1) * THEMES; seed++)
      for (const screen of SCREENS) {
        const variant = seed % 2 ? "dark" : "light";
        const customer = CUSTOMERS[seed % CUSTOMERS.length];
        // The screen before this one: the next is drawn in its place.
        if (seed > first || screen !== "home")
          await page
            .frameLocator("iframe")
            .locator(".app-shell main")
            .first()
            .evaluate((main) => main.setAttribute("data-left", ""));
        const app = await drawDraft(page, randomTheme(seed), { screen, variant, customer });
        await check(app, `seed ${seed}, ${screen}, ${variant}, «${customer}»`);
      }
    expect(errors).toEqual([]);
  });

test("three buttons of the foot of «Settings» keep their words in a wide font at 320 px", async ({
  page,
}) => {
  await openPreview(page, { width: 320, height: 640 });
  const look = { screen: "settings", variant: "dark", customer: "inactive" } as const;
  const app = await drawDraft(page, randomTheme(17), look);
  await expect(app.locator(".settings-foot-links > button")).toHaveCount(3);
  await check(app, "seed 17, settings");
});
