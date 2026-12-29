import { test, expect, type Page } from "@playwright/test";
import { build } from "esbuild";
import { readFileSync } from "node:fs";
import ru from "../../locales/ru.json" with { type: "json" };
import en from "../../locales/en.json" with { type: "json" };
import { DEFAULT_DARK_THEME } from "../src/lib/webapp/previewMock/themes";
import type { createThemeEffectsRuntime } from "../src/lib/webapp/themeEffectsRuntime";
import type { createThemeEffectHost, ThemeEffectModule } from "../src/lib/webapp/themeEffectsSdk";

declare global {
  interface Window {
    EffectRuntime: { createThemeEffectsRuntime: typeof createThemeEffectsRuntime };
    EffectSdk: { createThemeEffectHost: typeof createThemeEffectHost };
    EffectExample: ThemeEffectModule;
  }
}

async function bundle(file: string, globalName: string) {
  const result = await build({
    entryPoints: [file],
    bundle: true,
    write: false,
    format: "iife",
    globalName,
  });
  return result.outputFiles[0].text;
}

async function installViewerFixture(
  page: Page,
  viewer: {
    isAdmin: boolean;
    enabled: boolean;
    language?: "ru" | "en";
    legacyUserToggleEnabled?: boolean;
  }
) {
  const state = {
    requests: 0,
    themeKey: "dark",
    digest: "b".repeat(64),
    failMount: false,
    /** `watchState` of the running effect: absent unless a test sets it. */
    watchState: undefined as boolean | undefined,
    failUpdateOn: "",
    /** Parts the effect lays a layer over, besides the header's surface. */
    layers: [] as string[],
    failCheck: false,
    leaseSeconds: 60,
    hasEffect: true,
    mergeError: "",
    emailError: "",
    mergeProvider: "telegram",
    confirmRequests: 0,
    cancelRequests: 0,
  };
  await page.route("**/demo/runtime/**", async (route) => {
    if (route.request().resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const config = {
      title: "Theme effects fixture",
      adminThemeEffectsEnabled: viewer.enabled,
      userThemeEffectsToggleEnabled: viewer.legacyUserToggleEnabled,
      authProviders: ["telegram", "email", "google", "yandex", "passkey"],
    };
    const body = (await response.text()).replace(
      "</head>",
      `<script id="webapp-config" type="application/json">${JSON.stringify(config)}</script></head>`
    );
    await route.fulfill({ response, body });
  });
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.startsWith("/api/theme-effects/assets/")) {
      if (path.endsWith("/tilt.js"))
        return route.fulfill({
          contentType: "text/javascript",
          body: readFileSync("../examples/theme-effects/tilt/effects/main.js", "utf8"),
        });
      return route.fulfill({
        contentType: "text/javascript",
        body: `import { mount as mountTilt } from './tilt.js';
          export async function mount(host, context) {
            if (${state.failMount}) throw new Error('Fixture mount failed');
            const instance = await mountTilt(host, context);
            document.documentElement.dataset.themeViewerEffect = 'mounted';
            document.documentElement.dataset.themeViewerMounts = String(Number(document.documentElement.dataset.themeViewerMounts || 0) + 1);
            document.documentElement.dataset.themeViewerDigest = ${JSON.stringify(state.digest)};
            const drawLayers = () => {
              for (const name of ${JSON.stringify(state.layers)})
                for (const layer of host.targets(name))
                  if (!layer.firstChild) layer.append(document.createElement('i'));
            };
            drawLayers();
            host.watchTargets(drawLayers);
            const seen = (next) => { document.documentElement.dataset.themeViewerScreens =
              (document.documentElement.dataset.themeViewerScreens || '') + ' ' + next.screen; };
            return {
              ...instance,
              update(next) {
                if (next.screen === ${JSON.stringify(state.failUpdateOn)}) throw new Error('Fixture update failed');
                seen(next);
                return instance.update(next);
              },
              ...(${JSON.stringify(state.watchState ?? null)} === null ? {} : { watchState: ${String(state.watchState)} }),
            };
          }`,
      });
    }
    let response: Record<string, unknown> = { ok: true };
    if (path === "/api/auth/session")
      response = { ok: true, authenticated: true, csrf_token: "fixture-csrf" };
    if (path.startsWith("/api/i18n")) response = { ok: true, i18n: { ru, en } };
    if (path === "/api/me")
      response = {
        ok: true,
        user: { id: 42, language_code: viewer.language || "ru", is_admin: viewer.isAdmin },
        settings: {
          auth_providers: ["telegram", "email", "google", "yandex", "passkey"],
          email_auth_enabled: true,
        },
        subscription: { active: false },
        themes_catalog: {
          default_theme: state.themeKey,
          themes: [DEFAULT_DARK_THEME, { ...DEFAULT_DARK_THEME, key: "other" }],
        },
        plans: [],
        payment_methods: [],
        referral: {},
      };
    if (path === "/api/extensions/runtime") response = { ok: true, generation: 1, plugins: [] };
    if (path === "/api/gifts") response = { ok: true, enabled: false, gifts: [] };
    if (path === "/api/support/tickets")
      response = { ok: true, tickets: [], total: 0, page: 0, pages: 1 };
    if (path === "/api/account/merge/status")
      response = {
        ok: true,
        provider: state.mergeProvider,
        providers: ["google", "telegram", "passkey"],
        target_confirmed: false,
        email_available: true,
        email: "long.account.address@example.com",
      };
    if (path === "/api/account/merge/request") response = { ok: true, email_code: "123456" };
    if (path === "/api/account/email/request") response = { ok: true, email_code: "123456" };
    if (path === "/api/account/email/verify") {
      state.mergeProvider = "email";
      response = state.emailError ? { ok: false, error: state.emailError } : { ok: true };
    }
    if (path === "/api/account/merge/confirm") {
      state.confirmRequests++;
      response = state.mergeError
        ? { ok: false, error: state.mergeError }
        : { ok: true, csrf_token: "fixture-csrf" };
    }
    if (path === "/api/account/merge/cancel") state.cancelRequests++;
    if (path === "/api/theme-effects" && state.failCheck) {
      state.requests++;
      return route.fulfill({ status: 503, json: { ok: false, error: "unavailable" } });
    }
    if (path === "/api/theme-effects") {
      state.requests++;
      response = {
        ok: true,
        effect: state.hasEffect
          ? {
              key: state.themeKey,
              digest: state.digest,
              effects_digest: state.digest,
              lease_seconds: state.leaseSeconds,
              entry: `/api/theme-effects/assets/${state.themeKey}/${state.digest}/main.js`,
              styles: [],
              assets: {},
              manifest: {
                api_version: 1,
                runtime: "trusted-dom",
                entry: "main.js",
                description: {},
                targets: ["home.header.surface", ...state.layers],
              },
            }
          : null,
      };
    }
    await route.fulfill({ json: response });
  });
  return state;
}

for (const viewer of [
  { label: "visitor", isAdmin: false, enabled: false, allowed: true },
  { label: "administrator without consent", isAdmin: true, enabled: false, allowed: false },
  { label: "administrator with consent", isAdmin: true, enabled: true, allowed: true },
]) {
  test(`the app starts theme effects for ${viewer.label} with the real account shape`, async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const state = await installViewerFixture(page, viewer);
    await page.goto("/demo/runtime/app/");
    await expect(page.locator(".bottom-nav")).toBeVisible();
    if (viewer.allowed) {
      await expect(page.locator("html")).toHaveAttribute("data-theme-viewer-effect", "mounted");
      expect(state.requests).toBeGreaterThan(0);
    } else {
      await expect(page.locator("html")).not.toHaveAttribute("data-theme-viewer-effect", "mounted");
      expect(state.requests).toBe(0);
    }
    expect(errors).toEqual([]);
  });
}

for (const [width, colorScheme, language] of [
  [1440, "dark", "en"],
  [1440, "light", "en"],
  [390, "dark", "ru"],
  [390, "light", "ru"],
] as const) {
  test(`theme effects have no user controls at ${width}px in ${colorScheme} mode`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 844 });
    await page.emulateMedia({ colorScheme });
    await page.addInitScript(() =>
      localStorage.setItem("minishop-theme-effects-disabled:dark", "1")
    );
    await installViewerFixture(page, {
      isAdmin: false,
      enabled: false,
      language,
      legacyUserToggleEnabled: true,
    });
    const copy = language === "ru" ? ru : en;
    const html = page.locator("html");
    await page.goto("/demo/runtime/settings?theme_effects_disabled=dark");
    await expect(html).toHaveAttribute("data-theme-viewer-effect", "mounted");
    await expect(page.locator(".settings-row-effects, .theme-effects-control")).toHaveCount(0);
    if (width === 390) {
      await page.evaluate(() => {
        const style = document.documentElement.style;
        style.setProperty("--telegram-fullscreen-fallback-top", "96px");
        style.setProperty("--tg-content-safe-area-inset-bottom", "30px");
      });
    }
    const themeMenu = page.getByRole("combobox", { name: copy.wa_settings_theme });
    await themeMenu.click();
    await page.screenshot({
      path: testInfo.outputPath(`theme-menu-${colorScheme}-${width}.png`),
      animations: "disabled",
    });
    await page
      .getByRole("option", {
        name: colorScheme === "light" ? copy.wa_settings_theme_light : copy.wa_settings_theme_dark,
        exact: true,
      })
      .click();
    await expect(page.locator(`.app-shell.theme-${colorScheme}`)).toBeVisible();
    await expect(page.locator(".theme-select-content")).toBeHidden();
    await page.screenshot({
      path: testInfo.outputPath(`theme-effects-settings-${colorScheme}-${width}.png`),
      animations: "disabled",
    });
    await page.locator(".bottom-nav").getByRole("button", { name: copy.wa_nav_home }).click();
    await expect(page.locator(".settings-list")).toHaveCount(0);
    await expect(html).toHaveAttribute("data-theme-viewer-effect", "mounted");
  });
}

async function setHidden(page: Page, hidden: boolean) {
  await page.evaluate((value) => {
    Object.defineProperty(document, "hidden", { configurable: true, get: () => value });
    document.dispatchEvent(new Event("visibilitychange"));
  }, hidden);
}

test("an updated effect replaces the running version and revocation stops it", async ({ page }) => {
  const state = await installViewerFixture(page, { isAdmin: false, enabled: false });
  const html = page.locator("html");
  await page.goto("/demo/runtime/home");
  const first = state.digest;
  await expect(html).toHaveAttribute("data-theme-viewer-digest", first);
  state.digest = "c".repeat(64);
  // Hiding the document cancels an unfinished check. Wait for the new descriptor.
  const update = page.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/theme-effects" && response.ok()
  );
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await (await update).finished();
  // The reload that swaps versions waits until the customer leaves the Mini App.
  await expect(html).toHaveAttribute("data-theme-viewer-digest", first);
  await setHidden(page, true);
  await expect(html).toHaveAttribute("data-theme-viewer-digest", state.digest);
  await expect(page).not.toHaveURL(/theme_effects=off/);
  // A revoked permission stops the effect at once.
  state.hasEffect = false;
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect(html).not.toHaveAttribute("data-theme-viewer-effect", "mounted");
  await page.goto("/demo/runtime/settings");
  await expect(page.locator(".settings-row-effects")).toHaveCount(0);
});

function sameDocument(page: Page) {
  return page
    .evaluate(() => (window as unknown as { sameDocument?: boolean }).sameDocument === true)
    .catch(() => false);
}

async function markDocument(page: Page) {
  await page.evaluate(() => ((window as unknown as { sameDocument: boolean }).sameDocument = true));
}

test("a return restarts the confirmed effect at once and a failed check keeps it", async ({
  page,
}) => {
  const state = await installViewerFixture(page, { isAdmin: false, enabled: false });
  const html = page.locator("html");
  await page.goto("/demo/runtime/home");
  await expect(html).toHaveAttribute("data-theme-viewer-mounts", "1");
  await markDocument(page);
  // A hidden document stops the effect. The return mounts the confirmed version
  // again without waiting for the check, so a failing check neither delays it
  // nor resets the page while the lease lasts.
  state.failCheck = true;
  const checks = state.requests;
  await setHidden(page, true);
  await setHidden(page, false);
  await expect(html).toHaveAttribute("data-theme-viewer-mounts", "2");
  await expect.poll(() => state.requests).toBeGreaterThan(checks);
  expect(await sameDocument(page)).toBe(true);
});

test("a change of the screen updates only an effect that asked for it", async ({ page }) => {
  const state = await installViewerFixture(page, { isAdmin: false, enabled: false });
  const html = page.locator("html");
  const settings = () =>
    page.locator(".bottom-nav").getByRole("button", { name: ru.wa_nav_settings }).click();
  await page.goto("/demo/runtime/home");
  await expect(html).toHaveAttribute("data-theme-viewer-screens", " home");
  await settings();
  await expect(html).toHaveAttribute("data-screen", "settings");
  await expect(html).toHaveAttribute("data-theme-viewer-screens", " home");
  state.watchState = true;
  await page.goto("/demo/runtime/home");
  await expect(html).toHaveAttribute("data-theme-viewer-screens", " home");
  await settings();
  await expect(html).toHaveAttribute("data-theme-viewer-screens", " home settings");
});

test("a failure on a change of the screen turns the effect off without a reload", async ({
  page,
}) => {
  const state = await installViewerFixture(page, { isAdmin: false, enabled: false });
  state.watchState = true;
  state.failUpdateOn = "settings";
  const html = page.locator("html");
  await page.goto("/demo/runtime/home");
  await expect(html).toHaveAttribute("data-theme-viewer-mounts", "1");
  await markDocument(page);
  await page.locator(".bottom-nav").getByRole("button", { name: ru.wa_nav_settings }).click();
  await expect(html).toHaveAttribute("data-screen", "settings");
  // The next check of the permission does not bring it back, nor resets the page.
  const checks = state.requests;
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect.poll(() => state.requests).toBeGreaterThan(checks);
  await page.locator(".bottom-nav").getByRole("button", { name: ru.wa_nav_home }).click();
  await expect(html).toHaveAttribute("data-screen", "home");
  await expect(html).toHaveAttribute("data-theme-viewer-mounts", "1");
  await expect(page.locator('[data-theme-effect-target="home.header.surface"] > *')).toHaveCount(0);
  expect(await sameDocument(page)).toBe(true);
});

test("a layer over a part follows the screens and lets the clicks through", async ({ page }) => {
  const state = await installViewerFixture(page, { isAdmin: false, enabled: false });
  state.layers = ["nav", "settings.profile"];
  await page.goto("/demo/runtime/home");
  const layer = (name: string) => page.locator(`[data-part="${name}"] > theme-layer`);
  await expect(layer("nav").locator("i")).toHaveCount(1);
  await expect(layer("nav")).toHaveAttribute("aria-hidden", "true");
  // As large as the part, over it, and the click still reaches the menu.
  const [over, under] = await Promise.all([
    layer("nav").boundingBox(),
    page.locator('[data-part="nav"]').boundingBox(),
  ]);
  expect(Math.abs(over!.width - under!.width)).toBeLessThanOrEqual(2);
  expect(Math.abs(over!.height - under!.height)).toBeLessThanOrEqual(2);
  await page.locator(".bottom-nav").getByRole("button", { name: ru.wa_nav_settings }).click();
  // The new screen brings its part; the layer comes with it.
  await expect(layer("settings.profile").locator("i")).toHaveCount(1);
  // The Core draws a part anew: the layer comes back once.
  await layer("settings.profile").evaluate((node) => node.remove());
  await expect(layer("settings.profile").locator("i")).toHaveCount(1);
  // Turned off, the effect leaves nothing on the parts.
  await setHidden(page, true);
  await expect(page.locator("theme-layer, [data-theme-layered]")).toHaveCount(0);
});

test("the lease counts time in the Mini App, not in the background", async ({ page }) => {
  const state = await installViewerFixture(page, { isAdmin: false, enabled: false });
  state.leaseSeconds = 3;
  const html = page.locator("html");
  await page.goto("/demo/runtime/home");
  await expect(html).toHaveAttribute("data-theme-viewer-mounts", "1");
  await markDocument(page);
  // Away for longer than the lease and back while the network still fails: the
  // background used none of the lease, so the check is retried and the page stays.
  await setHidden(page, true);
  await page.waitForTimeout(3_500);
  state.failCheck = true;
  let checks = state.requests;
  await setHidden(page, false);
  await expect.poll(() => state.requests).toBeGreaterThan(checks);
  state.failCheck = false;
  checks = state.requests;
  await expect.poll(() => state.requests, { timeout: 5_000 }).toBeGreaterThan(checks);
  expect(await sameDocument(page)).toBe(true);
  // Checks that keep failing stop the effect after one lease of visible time,
  // also when every visit is shorter than the lease.
  state.failCheck = true;
  for (let visit = 0; visit < 6 && (await sameDocument(page)); visit++) {
    await setHidden(page, true).catch(() => {});
    await setHidden(page, false).catch(() => {});
    await page.waitForTimeout(1_000);
  }
  await expect.poll(() => sameDocument(page), { timeout: 10_000 }).toBe(false);
});

test("the visible lease expires without waiting for another server check", async ({ page }) => {
  const state = await installViewerFixture(page, { isAdmin: false, enabled: false });
  state.leaseSeconds = 3;
  await page.clock.install();
  await page.goto("/demo/runtime/home");
  await expect(page.locator("html")).toHaveAttribute("data-theme-viewer-mounts", "1");
  await markDocument(page);
  state.failCheck = true;
  await page.clock.fastForward(3_100);
  await expect.poll(() => sameDocument(page)).toBe(false);
  await expect(page.locator("html")).not.toHaveAttribute("data-theme-viewer-effect", "mounted");
});

test("a failed effect stays paused for its version and respects reduced motion and safe mode", async ({
  page,
}) => {
  const state = await installViewerFixture(page, {
    isAdmin: false,
    enabled: false,
  });
  state.failMount = true;
  const html = page.locator("html");
  const failedDigest = state.digest;
  await page.goto("/demo/runtime/settings");
  await expect
    .poll(() =>
      page
        .evaluate(() => sessionStorage.getItem("minishop-theme-effects-failed:dark"))
        .catch(() => null)
    )
    .toBe(failedDigest);
  await expect(page.locator(".settings-list")).toBeVisible();
  await expect(html).not.toHaveAttribute("data-theme-viewer-effect", "mounted");
  state.failMount = false;
  await page.reload();
  await expect(page.locator(".settings-list")).toBeVisible();
  await expect(html).not.toHaveAttribute("data-theme-viewer-effect", "mounted");
  state.digest = "d".repeat(64);
  await page.reload();
  await expect(html).toHaveAttribute("data-theme-viewer-digest", state.digest);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(html).not.toHaveAttribute("data-theme-viewer-effect", "mounted");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await expect(html).toHaveAttribute("data-theme-viewer-effect", "mounted");
  await page.goto("/demo/runtime/settings?theme_effects=off");
  await expect(page.locator(".settings-list")).toBeVisible();
  await expect(html).not.toHaveAttribute("data-theme-viewer-effect", "mounted");
  await page.goto("/demo/runtime/settings");
  await expect(html).toHaveAttribute("data-theme-viewer-effect", "mounted");
});

for (const width of [1280, 390]) {
  for (const language of ["ru", "en"] as const) {
    test(`theme effects leave account merge unobstructed at ${width} in ${language}`, async ({
      page,
    }, testInfo) => {
      await page.setViewportSize({ width, height: 844 });
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      const copy = language === "ru" ? ru : en;
      const state = await installViewerFixture(page, { isAdmin: true, enabled: true, language });
      state.mergeError = "account_merge_privileged_source";
      await page.goto("/demo/runtime/app/?external_auth=telegram:account_merge_required");
      const dialog = page.getByRole("dialog", { name: copy.wa_account_merge_title });
      const control = page.locator(".theme-effects-control");
      await expect(dialog).toBeVisible();
      await expect(page.locator("html")).toHaveAttribute("data-theme-viewer-effect", "mounted");
      await expect(page.locator("body")).toHaveAttribute("data-scroll-locked", "");
      await page.screenshot({
        path: testInfo.outputPath(`merge-effects-${width}-${language}.png`),
      });
      await expect(control).toBeHidden();
      const confirm = dialog.getByRole("button", {
        name: copy.wa_account_merge_confirm,
        exact: true,
      });
      await expect(confirm).toBeEnabled();
      await confirm.scrollIntoViewIfNeeded();
      await confirm.click();
      const error = dialog.locator(".status-line.error");
      await expect(error).toHaveText(copy.wa_account_merge_privileged_source);
      await error.scrollIntoViewIfNeeded();
      await expect(error).toBeInViewport();
      await expect(dialog).toBeVisible();
      expect(state.confirmRequests).toBe(1);
      await page.screenshot({
        path: testInfo.outputPath(`merge-protected-${width}-${language}.png`),
      });
      await dialog.locator(".dialog-close-button").click();
      await expect(dialog).toBeHidden();
      await expect(control).toBeHidden();
      expect(state.cancelRequests).toBe(1);
      await expect(page.locator("html")).toHaveAttribute("data-theme-viewer-effect", "mounted");

      state.mergeError = "";
      await page.goto("/demo/runtime/app/?external_auth=telegram:account_merge_required");
      await expect(dialog).toBeVisible();
      await expect(confirm).toBeEnabled();
      await confirm.click();
      await expect(dialog).toContainText(copy.wa_account_merge_done);
      await expect(control).toBeHidden();
      await dialog.getByRole("button", { name: copy.wa_done, exact: true }).click();
      await expect(dialog).toBeHidden();
      await expect(control).toBeHidden();
      expect(state.confirmRequests).toBe(2);
      expect(state.cancelRequests).toBe(1);
      expect(errors).toEqual([]);
    });
  }
}

for (const width of [1280, 390]) {
  test(`administrator can start provider and email linking at ${width}`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 844 });
    const state = await installViewerFixture(page, { isAdmin: true, enabled: true });
    const securityUrl = "/demo/runtime/settings/security";
    for (const provider of ["google", "yandex"]) {
      await page.goto(securityUrl);
      await page.route(`**/auth/${provider}/start?*`, (route) => route.fulfill({ body: "" }));
      const request = page.waitForRequest(`**/auth/${provider}/start?*`);
      await page
        .locator(".security-methods .settings-row")
        .filter({ has: page.locator(`[data-provider-logo="${provider}"]`) })
        .click();
      const url = new URL((await request).url());
      expect(url.searchParams.get("purpose")).toBe("link");
      expect(url.searchParams.get("lang")).toBe("ru");
    }

    await page.goto(securityUrl);
    await page.getByRole("button", { name: ru.wa_settings_link_email_action, exact: true }).click();
    const email = page.locator(".webapp-link-email-dialog");
    await email.locator('input[type="email"]').fill("another@example.com");
    await email.getByRole("button", { name: ru.wa_send_code_email, exact: true }).click();
    const code = page.locator(".webapp-link-email-code-dialog");
    await expect(code).toBeVisible();
    await expect(page.locator(".theme-effects-control")).toBeHidden();
    state.emailError = "account_merge_privileged_source";
    await code.getByRole("button", { name: ru.wa_confirm, exact: true }).click();
    await expect(code.locator(".status-line.error")).toHaveText(
      ru.wa_account_merge_privileged_source
    );
    await expect(code).toHaveCSS("opacity", "1");
    await page.screenshot({ path: testInfo.outputPath(`admin-email-link-${width}.png`) });

    state.emailError = "account_merge_required";
    await code.getByRole("button", { name: ru.wa_confirm, exact: true }).click();
    await expect(code).toBeHidden();
    const merge = page.getByRole("dialog", { name: ru.wa_account_merge_title });
    await expect(merge).toBeVisible();
    await expect(merge.locator(".account-merge-source")).toHaveText(
      ru.wa_account_merge_source.replace("{provider}", ru.wa_security_email_source)
    );
    await expect(page.locator(".theme-effects-control")).toBeHidden();
    await merge.locator(".dialog-close-button").click();
    await expect(merge).toBeHidden();
    await expect(page.locator(".theme-effects-control")).toBeHidden();
  });
}

test("runtime disposes listeners, RAF, nodes, styles and late mounts", async ({ page }) => {
  await page.goto("/demo/runtime/app/?theme_effects=off");
  await page.setContent('<div data-theme-effect-target="home.header.surface"></div>');
  await page.addScriptTag({
    content: await bundle("src/lib/webapp/themeEffectsRuntime.ts", "EffectRuntime"),
  });
  const result = await page.evaluate(async () => {
    let events = 0,
      frames = 0,
      disposed = 0;
    const context = { variant: "dark" as const, colors: {}, language: "en", reducedMotion: false };
    const digest = "a".repeat(64);
    const descriptor = {
      key: "sample",
      digest,
      effects_digest: digest,
      lease_seconds: 60,
      entry: `/api/theme-effects/assets/sample/${digest}/main.js`,
      styles: [],
      assets: {},
      manifest: {
        api_version: 1 as const,
        runtime: "trusted-dom" as const,
        entry: "main.js",
        description: {},
        targets: ["home.header.surface" as const],
      },
    };
    const module: ThemeEffectModule = {
      mount(host) {
        const node = document.createElement("canvas");
        host.targets("home.header.surface")[0].append(node);
        host.listen(window, "test-effect", () => events++);
        host.animation(() => frames++);
        return {
          update() {},
          dispose() {
            disposed++;
          },
        };
      },
    };
    const runtime = window.EffectRuntime.createThemeEffectsRuntime(async () => module);
    await runtime.start(descriptor, context);
    window.dispatchEvent(new Event("test-effect"));
    await new Promise(requestAnimationFrame);
    await runtime.dispose();
    const before = frames;
    window.dispatchEvent(new Event("test-effect"));
    await new Promise(requestAnimationFrame);
    let finish: ((value: Awaited<ReturnType<ThemeEffectModule["mount"]>>) => void) | undefined;
    const late = window.EffectRuntime.createThemeEffectsRuntime(async () => ({
      mount() {
        return new Promise((resolve) => {
          finish = resolve;
        });
      },
    }));
    const starting = late.start(descriptor, context);
    while (!finish) await new Promise((resolve) => setTimeout(resolve, 0));
    await late.dispose();
    finish({
      update() {},
      dispose() {
        disposed++;
      },
    });
    await starting;
    return {
      events,
      stopped: before === frames,
      disposed,
      canvases: document.querySelectorAll("canvas").length,
    };
  });
  expect(result).toEqual({ events: 1, stopped: true, disposed: 2, canvases: 0 });
});

for (const width of [1280, 390]) {
  test(`administrator theme effects setting persists at ${width}`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 844 });
    const group = page.locator("#appearance-settings");
    const open = async () => {
      await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
      await group.locator("button[aria-expanded]").click();
      return group.getByRole("switch", {
        name: "JavaScript темы для администраторов",
        exact: true,
      });
    };
    const save = group.getByRole("button", { name: "Сохранить", exact: true });
    /** The demo wrote the value: the page may be left. */
    const saved = (on: boolean) =>
      expect
        .poll(() => page.evaluate(() => sessionStorage.getItem("minishop-demo-settings-changes")))
        .toContain(`"WEBAPP_ADMIN_THEME_EFFECTS_ENABLED",{"value":${on}`);
    let toggle = await open();
    await expect(toggle).not.toBeChecked();
    await toggle.click();
    await save.click();
    await expect(save).toBeDisabled();
    await saved(true);
    toggle = await open();
    await expect(toggle).toBeChecked();
    await toggle.scrollIntoViewIfNeeded();
    await expect(toggle).toBeInViewport();
    await page.screenshot({
      path: testInfo.outputPath(`admin-effects-${width}.png`),
      fullPage: true,
    });
    await toggle.click();
    await save.click();
    await expect(save).toBeDisabled();
    await saved(false);
    toggle = await open();
    await expect(toggle).not.toBeChecked();
  });

  test(`theme consent dialogs at ${width}`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
    const library = page.locator(".appearance-library");
    await library.getByRole("button", { name: "Добавить темы", exact: true }).click();
    const dialog = page.locator(".appearance-import-dialog");
    await dialog.locator('input[type="file"]').setInputFiles("../examples/theme-effects/tilt.zip");
    const consent = dialog.locator(".effects-consent");
    await expect(consent).toContainText("читать данные страницы");
    await expect(consent.getByRole("checkbox")).not.toBeChecked();
    await page.screenshot({ path: testInfo.outputPath(`consent-${width}.png`), fullPage: true });
    await dialog.getByRole("button", { name: /Установить/ }).click();
    await expect(dialog).toBeHidden();
    const card = library.locator('[data-theme-key="tilt"]');
    await card.getByRole("button", { name: "JavaScript выключен", exact: true }).click();
    const settings = page.getByRole("dialog").filter({ has: page.locator(".effects-consent") });
    const enable = settings.getByRole("button", { name: "Разрешить эффекты", exact: true });
    await expect(enable).toBeDisabled();
    await settings.locator(".effects-consent").getByRole("checkbox").check();
    await expect(enable).toBeEnabled();
    await expect
      .poll(async () => (await settings.locator(".dialog-card").boundingBox())?.y ?? -1)
      .toBeGreaterThanOrEqual(0);
    await expect(
      settings.getByRole("heading", { name: "Эффекты JavaScript", exact: true })
    ).toBeInViewport();
    await page.screenshot({ path: testInfo.outputPath(`settings-${width}.png`), fullPage: true });
    await enable.click();
    await expect(
      card.getByRole("button", { name: "JavaScript включён", exact: true })
    ).toBeVisible();
  });

  test(`Tilt adapter mounts and releases its layers at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/demo/runtime/app/?theme_effects=off");
    await page.setContent(
      '<main style="width:320px;background:#142438;padding:20px"><div data-theme-effect-target="home.header.surface" style="width:300px;height:200px"></div></main>'
    );
    await page.addScriptTag({
      content: await bundle("src/lib/webapp/themeEffectsSdk.ts", "EffectSdk"),
    });
    await page.addScriptTag({
      content: await bundle("../examples/theme-effects-src/tilt.ts", "EffectExample"),
    });
    const result = await page.evaluate(async () => {
      const scope = window.EffectSdk.createThemeEffectHost(["home.header.surface"], {});
      const instance = await window.EffectExample.mount(scope.host, {
        variant: "dark",
        colors: {},
        language: "en",
        reducedMotion: false,
      });
      const layers = document.querySelectorAll("[data-theme-effect-target] > div").length;
      await instance.dispose();
      scope.dispose();
      return {
        layers,
        remaining: document.querySelectorAll("[data-theme-effect-target] > div").length,
      };
    });
    expect(result).toEqual({ layers: 1, remaining: 0 });
  });
}

test("prebuilt example contains the ESM lifecycle exports", () => {
  const script = readFileSync("../examples/theme-effects/tilt/effects/main.js", "utf8");
  expect(script).toContain("export{");
  expect(script).not.toContain("html2canvas");
});
