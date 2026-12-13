import { expect, test } from "@playwright/test";

const dashboard = "/demo/runtime/admin/stats";
const updater = `${dashboard}/updater`;

for (const width of [390, 1440]) {
  test(`a bundled dev dashboard shows newly published updates at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
    await page.clock.install();
    await page.goto(dashboard + "?mock=core-update-bundled-dev");
    await expect(page.getByRole("button", { name: "Check for updates" })).toBeVisible();
    const banner = page.getByRole("region", { name: "Minishop updates" });
    await expect(banner).toHaveCount(0);
    await page.evaluate(() => {
      const current = new URL(location.href);
      current.searchParams.set("published", "1");
      history.replaceState(null, "", current);
    });
    await page.clock.fastForward(60_000);
    await expect(banner).toBeVisible();
    await expect(page.getByRole("dialog", { name: "Minishop updates" })).toHaveCount(0);
  });
}

for (const width of [390, 1440]) {
  test(`an administrator connects an offline updater at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 });
    await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
    await page.goto("/demo/runtime/admin/stats?theme_preview=dark&mock=core-update-offline");
    await page.getByRole("button", { name: "Update Minishop", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText("The update service is offline", { exact: true })).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Copy command" })).toBeVisible();
    await expect(dialog.locator("pre").first()).toContainText(
      "/-/raw/main/deploy/docker/install-updater.sh"
    );
    await expect(dialog.getByRole("link", { name: "Installer script on GitLab" })).toHaveAttribute(
      "href",
      /\/-\/blob\/main\/deploy\/docker\/install-updater\.sh$/
    );
    await expect(dialog.locator("pre").first()).toContainText("--channel latest");
    await expect(dialog.getByText(/--directory PATH/)).toBeVisible();
    await expect(
      dialog.getByRole("link", { name: "Compatibility and troubleshooting" })
    ).toHaveAttribute("href", /\/troubleshooting\/maintenance\/#/);
    const recheck = dialog.getByRole("button", { name: "Check connection" });
    await recheck.click();
    await expect(dialog.getByText(/No response yet/)).toBeVisible();
    expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    await page.evaluate(() => {
      const current = new URL(location.href);
      current.searchParams.set("mock", "core-update");
      history.replaceState(null, "", current);
    });
    await recheck.click();
    await expect(dialog.getByRole("button", { name: "Start update" })).toBeEnabled();
    await expect(dialog.getByText("Update queued", { exact: true })).toHaveCount(0);
  });

  test(`the up-to-date dashboard opens the installer by URL at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
    const query = "?theme_preview=light&mock=core-update-current";
    await page.goto(dashboard + query);
    const check = page.getByRole("button", { name: "Check for updates" });
    await expect(check.locator("..").getByRole("button", { name: "Synchronize" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Minishop updates" })).toHaveCount(0);
    await check.click();
    const dialog = page.getByRole("dialog", { name: "Minishop updates" });
    await expect(page).toHaveURL(updater + query);
    await expect(
      dialog.getByRole("status").filter({ hasText: "This tag is up to date." })
    ).toBeVisible();
    await page.goBack();
    await expect(dialog).toHaveCount(0);
    await expect(check).toBeFocused();
    await page.goForward();
    await expect(dialog).toBeVisible();
    await page.reload();
    await expect(dialog.getByText("This tag is up to date.")).toBeVisible();
    await expect(dialog.getByRole("button", { name: "View changes" })).toHaveCount(0);
    await expect(dialog.getByRole("link", { name: "Installer script on GitLab" })).toHaveAttribute(
      "href",
      /\/-\/blob\/dev\/deploy\/docker\/install-updater\.sh$/
    );
    const code = dialog.locator("pre code").first();
    await expect(code).toBeVisible();
    const command = await code.textContent();
    expect(command).toContain("/-/raw/dev/deploy/docker/install-updater.sh");
    expect(command).toContain("--channel dev");
    expect(command).not.toContain("/opt/remnawave-minishop");
    await expect(dialog.getByRole("switch")).toHaveAttribute("aria-checked", "false");
    expect(command).not.toContain("\n");
    await dialog.getByRole("button", { name: "Copy command" }).click();
    await expect(dialog.getByText("Command copied.")).toBeVisible();
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(command);
    expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL(dashboard + query);
    await expect(dialog).toHaveCount(0);
  });

  test(`the changelog preserves the checked tag and focus at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 740 });
    await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
    await page.goto(updater + "?mock=core-update&theme_preview=dark");
    const dialog = page.getByRole("dialog", { name: "Minishop updates" });
    const tag = dialog.getByRole("textbox");
    await tag.fill("dev");
    const open = dialog.getByRole("button", { name: "View changes" });
    await expect(open).toHaveCount(0);
    await dialog.getByRole("button", { name: "Check", exact: true }).click();
    await open.click();
    const notes = page.getByRole("dialog", { name: "What’s changing" });
    await expect(notes.getByRole("listitem").first()).toContainText("Upgrade notes");
    await notes.getByText("More details", { exact: true }).click();
    await expect(notes.getByText("Show less", { exact: true })).toBeVisible();
    const search = notes.getByRole("searchbox");
    await search.fill("missing");
    await notes.getByRole("button", { name: "Reset filters" }).click();
    await search.fill("#157");
    await expect(notes.getByRole("link", { name: "PR #157" })).toHaveAttribute(
      "href",
      "https://github.com/3252a8/remnawave-minishop/pull/157"
    );
    await expect(notes.getByRole("link", { name: /Commit b4c7cd7c/ })).toHaveAttribute(
      "href",
      /\/-\/commit\/b4c7cd7c[0-9a-f]{32}$/
    );
    await notes.getByRole("tab", { name: /Commits/ }).click();
    await expect(notes.getByRole("listitem")).toHaveCount(2);
    await expect(search).toHaveValue("");
    expect(await notes.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    await page.keyboard.press("Escape");
    await expect(notes).toHaveCount(0);
    await expect(open).toBeFocused();
    await expect(tag).toHaveValue("dev");
    await expect(dialog.getByRole("button", { name: "Start update" })).toBeEnabled();
  });

  test(`an administrator previews a tag before updating at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
    await page.goto("/demo/runtime/admin/stats?theme_preview=dark&mock=core-update");
    await page.getByRole("button", { name: "Update Minishop", exact: true }).click();
    const dialog = page.getByRole("dialog");
    const start = dialog.getByRole("button", { name: "Start update" });
    const field = dialog.getByRole("textbox", { name: "Image tag (IMAGE_TAG)" });
    await field.fill("dev");
    await expect(start).toBeDisabled();
    await dialog.getByRole("button", { name: "Check", exact: true }).click();
    await expect(start).toBeEnabled();
    const notify = dialog.getByRole("switch");
    await notify.click();
    await expect(notify).toHaveAttribute("aria-checked", "false");
    await start.click();
    await expect(dialog.getByText("Update queued", { exact: true })).toBeVisible();
    await dialog.getByRole("button", { name: "Close", exact: true }).last().click();
    await page.getByRole("button", { name: "View progress" }).click();
    await expect(dialog.getByText("Update complete", { exact: true })).toBeVisible({
      timeout: 25_000,
    });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width
    );
  });

  test(`a completed update rechecks the updater connection at ${width}px`, async ({ page }) => {
    const mobile = width === 390;
    await page.setViewportSize({ width, height: mobile ? 844 : 900 });
    await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
    await page.clock.install();
    await page.goto(dashboard + `?theme_preview=${mobile ? "dark" : "light"}&mock=core-update`);
    await page.getByRole("button", { name: "Update Minishop", exact: true }).click();
    const dialog = page.getByRole("dialog");
    const offline = dialog.getByText("The update service is offline", { exact: true });
    await dialog.getByRole("button", { name: "Start update" }).click();
    await expect(dialog.getByText("Update queued", { exact: true })).toBeVisible();
    await page.evaluate(() => {
      const current = new URL(location.href);
      current.searchParams.set("mock", "core-update-offline");
      history.replaceState(null, "", current);
    });
    await page.clock.fastForward(13_000);
    await expect(dialog.getByText("Update complete", { exact: true })).toBeVisible();
    await expect(dialog.getByText("This tag is up to date.")).toBeVisible();
    await expect(offline).toHaveCount(0);

    if (mobile) {
      await page.evaluate(() => {
        const current = new URL(location.href);
        current.searchParams.set("mock", "core-update");
        history.replaceState(null, "", current);
      });
    }
    await page.clock.runFor(15_000);
    // At 390px the old updater recovered on its own. At 1440px it stayed offline.
    await expect(offline).toHaveCount(mobile ? 0 : 1);
    if (!mobile)
      await expect(dialog.getByRole("button", { name: "Check connection" })).toBeVisible();
    expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  });
}

test("a bundled build shows Minishop publication times and upgrade instructions", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
  await page.goto(dashboard + "?mock=core-update-bundled");
  const banner = page.getByRole("region", { name: "Minishop updates" });
  await expect(banner.getByText("Minishop v3.8.6 · bbbbbbbb has been published")).toBeVisible();
  await expect(banner.locator("time")).toHaveAttribute("datetime", "2026-11-20T20:38:56Z");
  await banner.getByRole("button", { name: "Minishop updates" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Minishop in your build")).toBeVisible();
  await expect(dialog.getByText("Published Minishop version")).toBeVisible();
  await expect(dialog.locator("time").first()).toHaveAttribute("datetime", "2026-11-13T10:39:34Z");
  await expect(dialog.locator("time").last()).toHaveAttribute("datetime", "2026-11-20T20:38:56Z");
  await expect(
    dialog.getByRole("link", { name: "Update instructions for this build" })
  ).toHaveAttribute("href", /\/maintenance\/#bundled-updates$/);
  await expect(dialog.getByRole("button", { name: "Start update" })).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "Copy command" })).toHaveCount(0);
});
