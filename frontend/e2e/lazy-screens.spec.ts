import { expect, test, type Page } from "@playwright/test";

// The first visit to a screen that is fetched on demand must not draw an empty
// content area while its chunk is on the way: the previous screen stays up, and
// a slow connection gets a visible placeholder.

type Frame = {
  /** Which rendered screen the frame shows; changes when another one mounts. */
  id: number;
  at: number;
  kind: "none" | "loading" | "screen";
  opacity: number;
};

declare global {
  interface Window {
    __openScreen: (path: string) => void;
    __screenFrames: Frame[];
    __screenBefore: number;
  }
}

const LAZY_SCREENS = [
  { name: "install", from: "/home", to: "/install", chunk: "InstallGuideScreen" },
  {
    name: "trial",
    from: "/home?mock=trial",
    to: "/trial?mock=trial",
    chunk: "TrialActivationScreen",
  },
  { name: "invite", from: "/home", to: "/invite", chunk: "InviteScreen" },
  { name: "partner", from: "/home", to: "/partner", chunk: "PartnerScreen" },
  { name: "devices", from: "/home", to: "/devices", chunk: "DevicesScreen" },
  { name: "family", from: "/home", to: "/family", chunk: "FamilyScreen" },
  { name: "support", from: "/home", to: "/support", chunk: "SupportScreen" },
  { name: "support ticket", from: "/home", to: "/support/4101", chunk: "SupportTicketScreen" },
  { name: "status", from: "/home", to: "/status", chunk: "StatusScreen" },
  { name: "security", from: "/settings", to: "/settings/security", chunk: "SecurityScreen" },
  {
    name: "payment history",
    from: "/settings",
    to: "/settings/payments",
    chunk: "PaymentHistoryScreen",
  },
  { name: "surveys", from: "/home", to: "/home/surveys", chunk: "SurveyScreen" },
];

const chunkUrl = (name: string) => new RegExp(`\\.${name}\\.[^/]+\\.js$`);

/** Hold every request for a chunk until the returned function is called. */
async function holdChunk(page: Page, name: string): Promise<() => void> {
  let release = () => {};
  const released = new Promise<void>((resolve) => (release = resolve));
  await page.route(chunkUrl(name), async (route) => {
    await released;
    await route.continue();
  });
  return release;
}

async function openCabinet(page: Page, path: string) {
  await page.addInitScript(() => {
    const ids = new WeakMap<Element, number>();
    let nextId = 1;
    let openedAt = 0;
    const idOf = (element: Element) => {
      if (!ids.has(element)) ids.set(element, nextId++);
      return ids.get(element) || 0;
    };
    const currentScreen = () => document.querySelector<HTMLElement>(".phone-screen main");
    const sample = () => {
      const main = currentScreen();
      window.__screenFrames.push({
        id: main ? idOf(main) : 0,
        at: performance.now() - openedAt,
        kind: !main ? "none" : main.classList.contains("screen-loading") ? "loading" : "screen",
        opacity: main ? Number(getComputedStyle(main).opacity) : 0,
      });
      requestAnimationFrame(sample);
    };
    window.__screenFrames = [];
    window.__openScreen = (path) => {
      const main = currentScreen();
      window.__screenBefore = main ? idOf(main) : 0;
      openedAt = performance.now();
      window.history.pushState(null, "", `/demo/runtime${path}`);
      window.dispatchEvent(new PopStateEvent("popstate"));
      requestAnimationFrame(sample);
    };
  });
  await page.goto(`/demo/runtime${path}`);
  await expect(page.locator(".bottom-nav")).toBeVisible();
  await expect(page.locator(".phone-screen main")).toHaveCSS("opacity", "1");
}

const recorded = (page: Page) =>
  page.evaluate(() => ({ before: window.__screenBefore, frames: window.__screenFrames }));

for (const width of [390, 1440]) {
  for (const screen of LAZY_SCREENS) {
    test(`the first visit to ${screen.name} goes from screen to screen (${width}px)`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      const release = await holdChunk(page, screen.chunk);
      await openCabinet(page, screen.from);

      // The chunk arrives within the hold, like on an ordinary connection.
      await page.evaluate((path) => window.__openScreen(path), screen.to);
      await page.waitForFunction(() => window.__screenFrames.length >= 3);
      release();
      await page.waitForFunction(() => {
        const last = window.__screenFrames.at(-1);
        return last?.id !== window.__screenBefore && last?.kind === "screen" && last.opacity === 1;
      });

      const { before, frames } = await recorded(page);
      const waiting = frames.slice(0, 3);
      expect(waiting.every((frame) => frame.id === before && frame.opacity === 1)).toBe(true);
      // A busy machine may outlast the hold; an early placeholder is the defect.
      expect(
        frames.filter(
          (frame) => frame.kind === "none" || (frame.kind === "loading" && frame.at < 250)
        )
      ).toEqual([]);
    });
  }
}

test("a slow screen hands over to a visible placeholder", async ({ page }) => {
  const release = await holdChunk(page, "StatusScreen");
  await openCabinet(page, "/home");
  await page.evaluate(() => window.__openScreen("/status"));
  await page.waitForFunction(() => {
    const last = window.__screenFrames.at(-1);
    return last?.kind === "loading" && last.opacity === 1;
  });

  const { before, frames } = await recorded(page);
  const handover = frames.findIndex((frame) => frame.kind === "loading");
  expect(frames[handover].at).toBeGreaterThan(250);
  expect(frames.slice(0, handover).every((frame) => frame.id === before)).toBe(true);
  // Only the ordinary entrance of a screen, not a placeholder kept transparent.
  expect(frames.filter((frame) => frame.opacity < 0.05).length).toBeLessThanOrEqual(5);

  release();
  await expect(page.locator(".phone-screen main:not(.screen-loading)")).toBeVisible();
});

test("a screen that fails to load offers a retry in place of the previous one", async ({
  page,
}) => {
  await page.route(chunkUrl("StatusScreen"), (route) => route.abort());
  await openCabinet(page, "/home");
  await page.evaluate(() => window.__openScreen("/status"));
  await expect(page.locator(".screen-loading[role='alert']")).toBeVisible();
});

test("tickets open without the message editor, which follows for the form", async ({ page }) => {
  const release = await holdChunk(page, "richtext");
  await openCabinet(page, "/home");
  await page.evaluate(() => window.__openScreen("/support"));
  await expect(page.locator(".ticket-card").first()).toBeVisible();

  await page.locator(".support-new-ticket-button").click();
  await expect(page.locator(".support-composer-placeholder")).toBeVisible();
  await expect(page.locator(".ProseMirror")).toHaveCount(0);

  release();
  await expect(page.locator(".support-create-panel .ProseMirror")).toBeVisible();
  await expect(page.locator(".support-composer-placeholder")).toHaveCount(0);
});
