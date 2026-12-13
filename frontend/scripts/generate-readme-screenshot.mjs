/* global document, HTMLElement, window */

import { spawn } from "node:child_process";
import { createReadStream } from "node:fs";
import { access, mkdir, stat } from "node:fs/promises";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { previewScenes } from "../../docs-site/src/lib/previewScenes.mjs";

const frontendRoot = path.resolve(fileURLToPath(new URL("..", import.meta.url)));
const repoRoot = path.resolve(frontendRoot, "..");
const docsSiteRoot = path.join(repoRoot, "docs-site");
const publicRoot = path.join(docsSiteRoot, "public");
const runtimeRoot = path.join(publicRoot, "demo", "runtime");
const appShell = path.join(runtimeRoot, "app", "index.html");
const outputPath = path.join(repoRoot, "docs", "remnawave-minishop.webp");
const tourDir = path.join(publicRoot, "tour");
const motionPath = path.join(repoRoot, "docs", "minishop-tour.webp");
const skipBuild = process.argv.includes("--skip-build");
const isWindows = process.platform === "win32";
const phone = { width: 430, height: 932 };
const desktop = { width: 1440, height: 932 };
const canvas = { width: 1920, height: 1080 };
const panel = { y: 70, height: 940, radius: 16 };
const placements = {
  home: { x: -92, width: 402 },
  settings: { x: 362, width: 402 },
  admin: { x: 814, width: 1440 },
};

const contentTypes = new Map([
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
  [".mjs", "text/javascript; charset=utf-8"],
  [".css", "text/css; charset=utf-8"],
  [".json", "application/json; charset=utf-8"],
  [".svg", "image/svg+xml"],
  [".png", "image/png"],
  [".webp", "image/webp"],
  [".ico", "image/x-icon"],
  [".woff", "font/woff"],
  [".woff2", "font/woff2"],
]);

const screenshotCss = `
  *, *::before, *::after {
    animation-duration: 0s !important;
    animation-delay: 0s !important;
    transition: none !important;
    caret-color: transparent !important;
  }
  *:focus-visible {
    outline: none !important;
    box-shadow: none !important;
  }
  .admin-config-alerts {
    display: none !important;
  }
`;

function run(command, args, options = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd: repoRoot,
      stdio: "inherit",
      shell: false,
      ...options,
    });
    child.on("error", reject);
    child.on("exit", (code) => {
      if (code === 0) {
        resolve();
        return;
      }
      reject(new Error(`${command} ${args.join(" ")} exited with code ${code}`));
    });
  });
}

async function pathExists(targetPath) {
  try {
    await access(targetPath);
    return true;
  } catch {
    return false;
  }
}

async function ensureFrontendDependencies() {
  const requiredPackages = ["@playwright/test", "sharp"];
  const missing = [];
  for (const packageName of requiredPackages) {
    const packagePath = path.join(frontendRoot, "node_modules", ...packageName.split("/"));
    if (!(await pathExists(packagePath))) missing.push(packageName);
  }
  if (!missing.length) return;

  const npmCommand = isWindows ? "npm.cmd" : "npm";
  console.log(`Installing frontend dependencies (${missing.join(", ")})...`);
  await run(npmCommand, ["ci"], {
    cwd: frontendRoot,
    shell: isWindows,
  });
}

async function buildDemoRuntime() {
  if (skipBuild) {
    await access(appShell);
    console.log("Using the existing docs demo runtime (--skip-build).");
    return;
  }
  await run(process.execPath, [path.join(docsSiteRoot, "scripts", "build-demo-runtime.mjs")]);
}

function resolveRequestPath(urlPath) {
  let pathname = decodeURIComponent(urlPath.split("?")[0]);
  if (pathname.endsWith("/")) pathname += "index.html";
  const resolved = path.normalize(path.join(publicRoot, pathname));
  return resolved.startsWith(publicRoot) ? resolved : null;
}

async function isFile(candidate) {
  try {
    return (await stat(candidate)).isFile();
  } catch {
    return false;
  }
}

function sendFile(response, filePath, statusCode = 200) {
  const contentType =
    contentTypes.get(path.extname(filePath).toLowerCase()) || "application/octet-stream";
  response.writeHead(statusCode, {
    "Cache-Control": "no-store",
    "Content-Type": contentType,
  });
  createReadStream(filePath).pipe(response);
}

async function startServer() {
  const server = http.createServer(async (request, response) => {
    const target = resolveRequestPath(request.url || "/");
    if (target && (await isFile(target))) {
      sendFile(response, target);
      return;
    }
    if (target && path.extname(target)) {
      response.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
      response.end(`not found: ${request.url}`);
      return;
    }
    sendFile(response, appShell);
  });

  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  if (!address || typeof address === "string") {
    server.close();
    throw new Error("Unable to determine the local screenshot server address.");
  }
  return {
    baseUrl: `http://127.0.0.1:${address.port}/demo/runtime/app/`,
    close: () =>
      new Promise((resolve, reject) =>
        server.close((error) => (error ? reject(error) : resolve()))
      ),
  };
}

function routeUrl(baseUrl, route) {
  const url = new URL(baseUrl);
  url.searchParams.set("path", route);
  url.searchParams.set("theme_preview", "dark");
  return url.href;
}

async function preparePage(page, url) {
  await page.goto(url, { waitUntil: "networkidle" });
  await page.addStyleTag({ content: screenshotCss });
  await page.evaluate(async () => {
    await document.fonts.ready;
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    window.getSelection()?.removeAllRanges();
  });
}

async function captureScreens(chromium, sharp, baseUrl) {
  const browser = await chromium.launch({ headless: true });
  try {
    // Use the docs mascot without modifying the running demo's default brand.
    let logoSource = path.join(publicRoot, "favicon.webp");
    if (process.env.README_SCREENSHOT_LOGO_URL) {
      const response = await fetch(process.env.README_SCREENSHOT_LOGO_URL);
      if (!response.ok) throw new Error("Unable to load README logo: " + response.status);
      logoSource = Buffer.from(await response.arrayBuffer());
    }
    const logo = await sharp(logoSource).png().toBuffer();
    const options = {
      colorScheme: "dark",
      deviceScaleFactor: 1,
      locale: "ru-RU",
      reducedMotion: "reduce",
    };
    const user = await browser.newPage({ ...options, viewport: phone });
    const admin = await browser.newPage({ ...options, viewport: desktop });
    for (const page of [user, admin]) {
      await page.route("**/default-logo.webp*", (route) =>
        route.fulfill({ contentType: "image/png", body: logo })
      );
    }

    let frames;
    let home;
    await mkdir(tourDir, { recursive: true });
    for (const scene of previewScenes) {
      await Promise.all([
        preparePage(user, routeUrl(baseUrl, "/" + scene.user)),
        preparePage(admin, routeUrl(baseUrl, "/admin/" + scene.admin)),
      ]);
      if (scene.user === "home") {
        await user.getByRole("heading", { name: "/minishop" }).waitFor();
        const notice = user.locator("article.announcement .home-banner-close").first();
        if (await notice.isVisible()) {
          await notice.click();
          await notice.waitFor({ state: "hidden" });
        }
        await user.locator(".app-shell").evaluate((element) => {
          element.style.setProperty("--home-logo-scale-mobile", "1.5");
        });
        await user.getByRole("button", { name: /Premium servers/i }).click();
        await user.mouse.move(0, 0);
        await admin.locator(".admin-revenue-uplot-host").first().waitFor();
        await admin
          .locator(".admin-revenue-chart")
          .last()
          .evaluate((element) => {
            element.scrollIntoView({ block: "center", inline: "nearest" });
          });
      }
      const [mobile, wide] = await Promise.all(
        [user, admin].map(async (page) => {
          await page.locator(".app-shell").waitFor();
          return page.screenshot({ animations: "disabled", caret: "hide" });
        })
      );
      await Promise.all([
        sharp(mobile)
          .webp({ quality: 92 })
          .toFile(path.join(tourDir, scene.user + ".webp")),
        sharp(wide)
          .webp({ quality: 92 })
          .toFile(path.join(tourDir, "admin-" + scene.admin + ".webp")),
      ]);
      if (scene.admin === "stats") {
        home = mobile;
        const renew = user.getByRole("button", { name: "Продлить подписку", exact: true });
        const renewPoint = await buttonCenter(renew, placements.home);
        await preparePage(user, routeUrl(baseUrl, "/settings"));
        await user.getByText("@u3252a8", { exact: true }).waitFor();
        frames = await captureTour(user, admin, wide, renew, renewPoint);
      }
    }
    return { frames, home };
  } finally {
    await browser.close();
  }
}

function roundedMask(width, height) {
  return Buffer.from(
    `<svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">` +
      `<rect width="${width}" height="${height}" rx="${panel.radius}" fill="#fff"/>` +
      `</svg>`
  );
}

async function roundedScreenshot(sharp, source, width) {
  const resized = await sharp(source).resize(width, panel.height, { fit: "fill" }).png().toBuffer();
  return sharp(resized)
    .composite([{ input: roundedMask(width, panel.height), blend: "dest-in" }])
    .png()
    .toBuffer();
}

function backgroundSvg() {
  const shadows = Object.values(placements)
    .map(
      ({ x, width }) =>
        `<rect x="${x}" y="${panel.y}" width="${width}" height="${panel.height}" ` +
        `rx="${panel.radius}" fill="#000" fill-opacity="0.7" filter="url(#shadow)"/>`
    )
    .join("");
  return Buffer.from(`<svg width="${canvas.width}" height="${canvas.height}" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <linearGradient id="base" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#07110b"/>
        <stop offset="0.46" stop-color="#0b0d0e"/>
        <stop offset="1" stop-color="#12101a"/>
      </linearGradient>
      <radialGradient id="green" cx="0" cy="0" r="1" gradientTransform="translate(250 80) rotate(35) scale(900 700)">
        <stop offset="0" stop-color="#16321f" stop-opacity="0.28"/>
        <stop offset="1" stop-color="#16321f" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="purple" cx="0" cy="0" r="1" gradientTransform="translate(1700 950) rotate(-135) scale(800 600)">
        <stop offset="0" stop-color="#2b1738" stop-opacity="0.24"/>
        <stop offset="1" stop-color="#2b1738" stop-opacity="0"/>
      </radialGradient>
      <filter id="shadow" x="-20%" y="-20%" width="140%" height="150%">
        <feDropShadow dx="0" dy="18" stdDeviation="20" flood-color="#000" flood-opacity="0.68"/>
      </filter>
    </defs>
    <rect width="100%" height="100%" fill="url(#base)"/>
    <rect width="100%" height="100%" fill="url(#green)"/>
    <rect width="100%" height="100%" fill="url(#purple)"/>
    ${shadows}
  </svg>`);
}

const frameMs = 33;
const motion = { width: 1280, height: 720 };

function ease(t) {
  return t * t * (3 - 2 * t);
}

// The two phones use the same viewport but sit at different offsets in the banner.
async function buttonCenter(button, placement = placements.settings) {
  const box = await button.boundingBox();
  if (!box) throw new Error("Cannot locate the tapped button in the demo");
  return {
    x: placement.x + ((box.x + box.width / 2) * placement.width) / phone.width,
    y: panel.y + ((box.y + box.height / 2) * panel.height) / phone.height,
  };
}

function touchOverlay({ x, y, opacity, scale }) {
  const circle =
    '<svg width="72" height="72" xmlns="http://www.w3.org/2000/svg">' +
    '<circle cx="36" cy="36" r="' +
    20 * scale +
    '" opacity="' +
    opacity +
    '" stroke="white" stroke-width="2.5" fill="white" fill-opacity="0.3"/></svg>';
  return { input: Buffer.from(circle), left: Math.round(x) - 36, top: Math.round(y) - 36 };
}

// Render a tap and the app's short fade-up at fixed positions in time. Keep
// the actual nav and its active state in the page, outside the moving content.
async function captureTour(user, admin, revenue, renew, renewPoint) {
  const screenshot = { animations: "disabled", caret: "hide" };
  let phoneFrame = await user.screenshot(screenshot);
  let dashboard = revenue;
  const frames = [];
  const append = (duration = frameMs, touch) =>
    frames.push({ phoneFrame, dashboard, duration, touch });
  const hold = (ms) => {
    frames.at(-1).duration = ms;
  };
  const nav = user.locator(".bottom-nav");
  const content = ".phone-screen > .content";
  const dialog = ".dialog";

  async function tap(point, action, { leave, enter } = {}) {
    async function sample(selector, progress, opacity, scale) {
      if (selector) {
        await user.locator(selector).evaluateAll((elements, progress) => {
          for (const element of elements) {
            element.style.opacity = String(0.3 + 0.7 * progress);
            element.style.transform = "translateY(" + 8 * (1 - progress) + "px)";
          }
        }, progress);
      }
      phoneFrame = await user.screenshot(screenshot);
      append(frameMs, opacity ? { ...point, opacity, scale } : undefined);
    }

    for (let i = 1; i <= 6; i++) {
      const t = ease(i / 6);
      await sample(leave, 1 - t * t, t, 1.15 - 0.45 * t);
    }
    await action();
    await user.mouse.move(0, 0);
    for (let i = 1; i <= 8; i++) {
      const t = 1 - (1 - i / 8) ** 2;
      await sample(enter, t, 1 - t, 0.7 + 0.8 * t);
    }
    if (enter)
      await user.locator(enter).evaluateAll((elements) => {
        for (const element of elements) {
          element.style.removeProperty("opacity");
          element.style.removeProperty("transform");
        }
      });
  }

  async function tab(name, ready) {
    const button = nav.getByRole("button", { name, exact: true });
    await tap(
      await buttonCenter(button),
      async () => {
        await button.click();
        await ready.waitFor();
      },
      { leave: content, enter: content }
    );
  }

  const main = admin.locator(".admin-main");
  const origin = await main.evaluate((element) => element.scrollTop);
  async function scrollTo(y, steps) {
    const from = await main.evaluate((element) => element.scrollTop);
    for (let i = 1; i <= steps; i++) {
      await main.evaluate(
        (element, top) => {
          element.scrollTop = top;
        },
        Math.round(from + (y - from) * ease(i / steps))
      );
      dashboard = await admin.screenshot(screenshot);
      append();
    }
  }

  append(1400);
  await tab("Устройства", user.locator(".devices-summary-card"));
  hold(650);
  await scrollTo(0, 48);
  hold(1200);
  await tab("Поддержка", user.getByRole("button", { name: "Новое обращение" }));
  hold(1650);
  // The left phone already shows home. Tap its renewal button and record
  // only the period dialog in the center, skipping both trips through home.
  const quarter = user.locator(".period-card").filter({ hasText: "3 мес." });
  await tap(
    renewPoint,
    async () => {
      await nav.getByRole("button", { name: "Главная", exact: true }).click();
      await renew.click();
      await quarter.waitFor();
      await user.locator(".home-layout").evaluate((home) => {
        home.style.visibility = "hidden";
      });
    },
    { leave: content, enter: dialog }
  );
  hold(1150);
  await tap(await buttonCenter(quarter), async () => {
    await quarter.click();
    await user.locator(".period-card.active").filter({ hasText: "3 мес." }).waitFor();
  });
  hold(650);
  await scrollTo(origin + 300, 66);
  hold(1050);
  const close = user.locator(".dialog-close-button");
  await tap(
    await buttonCenter(close),
    async () => {
      await close.click();
      await user.locator(dialog).waitFor({ state: "hidden" });
      await nav.getByRole("button", { name: "Настройки", exact: true }).click();
      await user.getByText("@u3252a8", { exact: true }).waitFor();
    },
    { leave: dialog, enter: content }
  );
  hold(550);
  await scrollTo(origin, 31);
  // Close the loop on the exact poster, including the initial chart pixels.
  frames[frames.length - 1] = { ...frames[0], duration: frameMs };
  return frames;
}

async function compose(sharp, frames, originalHome) {
  const background = await sharp(backgroundSvg()).png().toBuffer();
  const home = await roundedScreenshot(sharp, originalHome, placements.home.width);
  const frameSize = motion.width * motion.height * 3;
  const buffer = Buffer.alloc(frameSize * frames.length);
  let center, admin;
  for (const [i, frame] of frames.entries()) {
    // Only one panel moves at a time. Reuse the stationary panel.
    if (frame.phoneFrame !== frames[i - 1]?.phoneFrame) {
      center = await roundedScreenshot(sharp, frame.phoneFrame, placements.settings.width);
    }
    if (frame.dashboard !== frames[i - 1]?.dashboard) {
      admin = await roundedScreenshot(sharp, frame.dashboard, placements.admin.width);
    }
    const composite = sharp(background).composite([
      { input: home, left: placements.home.x, top: panel.y },
      { input: center, left: placements.settings.x, top: panel.y },
      { input: admin, left: placements.admin.x, top: panel.y },
      ...(frame.touch ? [touchOverlay(frame.touch)] : []),
    ]);
    if (i === 0) {
      await composite.clone().webp({ quality: 92, smartSubsample: true }).toFile(outputPath);
    }
    const { data, info } = await composite
      .removeAlpha()
      .raw()
      .toBuffer({ resolveWithObject: true });
    const pixels = await sharp(data, { raw: info })
      .removeAlpha()
      .resize(motion.width)
      .raw()
      .toBuffer();
    pixels.copy(buffer, i * frameSize);
  }
  await sharp(buffer, {
    raw: {
      width: motion.width,
      height: motion.height * frames.length,
      channels: 3,
      pageHeight: motion.height,
    },
  })
    .webp({ quality: 90, delay: frames.map((frame) => frame.duration), loop: 0, effort: 3 })
    .toFile(motionPath);
}

await ensureFrontendDependencies();
const [{ chromium }, { default: sharp }] = await Promise.all([
  import("@playwright/test"),
  import("sharp"),
]);

await buildDemoRuntime();

const server = await startServer();
try {
  const screenshots = await captureScreens(chromium, sharp, server.baseUrl);
  await compose(sharp, screenshots.frames, screenshots.home);
} finally {
  await server.close();
}

for (const file of [outputPath, motionPath]) {
  const { width, height, pages = 1 } = await sharp(file).metadata();
  console.log(`Generated ${path.relative(repoRoot, file)} (${width}x${height}, ${pages} frames).`);
}
