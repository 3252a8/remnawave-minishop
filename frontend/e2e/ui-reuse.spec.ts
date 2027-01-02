import { expect, test, type Locator, type Page } from "@playwright/test";
import type { Core } from "cytoscape";

type RelationshipViewport = { pan: { x: number; y: number }; zoom: number };
type RelationshipCanvas = HTMLDivElement & {
  _cyreg: { cy: Core };
  testReleaseViewport?: RelationshipViewport;
};

const adminUrl = (route: string) =>
  `/demo/runtime/admin/${route}?theme_preview=dark&mock=checkout-addons`;

for (const width of [1440, 390]) {
  test(`bulk actions keep rejected users and reset trials only for confirmed targets at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(() => {
      type Api = (path: string, options?: RequestInit) => Promise<unknown>;
      type Bundle = { mount: (target: HTMLElement, props: { api: Api }) => unknown };
      let bundle: Bundle | undefined;
      const grants: { path: string; body: unknown }[] = [];
      const resets: string[] = [];
      Object.defineProperty(window, "SubscriptionWebAppAdmin", {
        configurable: true,
        get: () => bundle,
        set(value: Bundle) {
          const mount = value.mount;
          value.mount = (target, props) =>
            mount(target, {
              ...props,
              api: async (path, options) => {
                if (path.endsWith("/reset-trial")) {
                  resets.push(`${options?.method} ${path}`);
                  document.documentElement.dataset.testResets = JSON.stringify(resets);
                  return { ok: true };
                }
                if (!path.endsWith("/traffic-grant")) return props.api(path, options);
                grants.push({ path, body: JSON.parse(String(options?.body)) });
                document.documentElement.dataset.testGrants = JSON.stringify(grants);
                if (grants.length === 3) throw new Error("connection closed");
                if (grants.length === 2) return { ok: false, error: "no_active_subscription" };
                return { ok: true, grant: { kind: "regular", granted_bytes: 2 ** 32 } };
              },
            });
          bundle = value;
        },
      });
    });
    await page.goto("/demo/runtime/admin/users");
    const checkboxes = page.getByRole("checkbox", { name: /^Выбрать пользователя / });
    const selectPage = page.getByRole("checkbox", { name: "Выбрать всех на странице" });
    const bulk = page.locator("[data-users-bulk-actions]");
    await selectPage.click();
    await expect(selectPage).toBeChecked();
    await expect(bulk.getByRole("status")).toHaveText("Выбрано: 25");
    await bulk.getByRole("button", { name: "Снять выделение" }).click();
    for (let index = 0; index < 3; index++) {
      await checkboxes.nth(index).press("Space");
    }
    await expect(selectPage).toHaveAttribute("aria-checked", "mixed");
    await expect(page).toHaveURL(/\/admin\/users\/?$/);
    const actionMenu = bulk.locator("[data-users-bulk-trigger]");
    const grant = page.locator('[data-users-bulk-action="traffic-grant"]');
    await actionMenu.click();
    await grant.click();
    const dialog = page.getByRole("dialog", { name: "Начислить трафик" });
    await expect(dialog.and(page.locator(":focus-within"))).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(actionMenu).toBeFocused();
    await actionMenu.click();
    await grant.click();
    await dialog.getByRole("spinbutton").fill("4");
    await dialog.getByRole("button", { name: "Начислить трафик" }).click();
    const result = dialog.locator("[data-users-bulk-result]");
    await expect(result).toContainText("Выполнено: 1");
    await expect(result).toContainText("Отклонено: 1");
    await expect(result).toContainText("Без подтверждения: 1");
    const requests = await page.locator("html").getAttribute("data-test-grants");
    expect(requests).not.toBeNull();
    const grants = JSON.parse(requests ?? "[]") as { path: string; body: unknown }[];
    expect(new Set(grants.map(({ path }) => path)).size).toBe(3);
    expect(grants.map(({ body }) => body)).toEqual(
      Array.from({ length: 3 }, () => ({ kind: "regular", gb: 4 }))
    );
    await dialog.getByRole("button", { name: "Закрыть", exact: true }).last().click();
    await expect(bulk.getByRole("status")).toHaveText("Выбрано: 1");
    await expect(checkboxes.nth(0)).not.toBeChecked();
    await expect(checkboxes.nth(1)).toBeChecked();
    await expect(checkboxes.nth(2)).not.toBeChecked();
    await checkboxes.first().press("Space");
    const reset = page.locator('[data-users-bulk-action="reset-trial"]');
    const trial = page.getByRole("dialog", { name: "Сбросить триал" });
    const submit = trial.getByRole("button", { name: "Сбросить триал" });
    const review = trial.getByRole("button", { name: "Проверить выбор" });
    const targets = trial.getByRole("checkbox");
    await actionMenu.click();
    await reset.click();
    await expect(trial).toContainText("Активные триалы завершатся сразу");
    await expect(submit).toBeDisabled();
    await review.click();
    await targets.last().click();
    await page.keyboard.press("Escape");
    await expect(actionMenu).toBeFocused();
    await expect(bulk.getByRole("status")).toHaveText("Выбрано: 2");
    await actionMenu.click();
    await reset.click();
    await review.click();
    const word = trial.getByRole("textbox", { name: /СБРОС/ });
    await word.fill("СБРОС");
    await expect(submit).toBeEnabled();
    await trial.getByRole("listitem").last().click();
    await expect(targets.last()).not.toBeChecked();
    await expect(word).toHaveValue("");
    await targets.first().click();
    await word.fill("СБРОС");
    await expect(submit).toBeDisabled();
    await targets.first().click();
    await expect(trial).toContainText("Выбрано: 1");
    await word.fill("сброс");
    await submit.click();
    await expect(trial.locator("[data-users-bulk-result]")).toContainText("Выполнено: 1");
    await expect(page.locator("html")).toHaveAttribute(
      "data-test-resets",
      JSON.stringify([`POST ${grants[1].path.replace("/traffic-grant", "/reset-trial")}`])
    );
    await trial.getByRole("button", { name: "Закрыть", exact: true }).last().click();
    await expect(bulk).toBeHidden();
    if (width === 390) {
      const card = page.locator("[data-mobile-user-id]").first();
      const checkbox = card.locator(".admin-user-mobile-status").getByRole("checkbox");
      await checkbox.click();
      await expect(checkbox).toBeChecked();
      await expect(page).toHaveURL(/\/admin\/users\/?$/);
      await card.locator(".admin-user-cell-name").click();
      await expect(page).toHaveURL(/\/admin\/users\/[^/?]+/);
    }
  });
}

test("user columns and scroll position stay stable while sorting", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 900 });
  await page.addInitScript(() => {
    type Api = (path: string, options?: RequestInit) => Promise<unknown>;
    type Bundle = { mount: (target: HTMLElement, props: { api: Api }) => unknown };
    let bundle: Bundle | undefined;
    Object.defineProperty(window, "SubscriptionWebAppAdmin", {
      configurable: true,
      get: () => bundle,
      set(value: Bundle) {
        const mount = value.mount;
        value.mount = (target, props) =>
          mount(target, {
            ...props,
            api: async (path, options) => {
              if (
                path.startsWith("/admin/users?") &&
                new URL(path, location.origin).searchParams.get("sort") === "registered_desc"
              ) {
                await new Promise<void>((resolve) => {
                  document.addEventListener("release-user-sort", () => resolve(), { once: true });
                  document.documentElement.dataset.userSortPending = "true";
                });
              }
              return props.api(path, options);
            },
          });
        bundle = value;
      },
    });
  });
  await page.goto("/demo/runtime/admin/users?theme_preview=dark&users_extensions_demo=1");
  const table = page.locator("table.admin-users-table");
  const sort = table.getByRole("button", { name: "Регистрация" });
  await sort.scrollIntoViewIfNeeded();
  await sort.focus();
  const geometry = () =>
    table.evaluate((element) => ({
      widths: [...element.querySelectorAll("th")].map((cell) => cell.getBoundingClientRect().width),
      scroll: element.parentElement!.scrollLeft,
    }));
  const before = await geometry();
  expect(before.scroll).toBeGreaterThan(0);
  await sort.press("Enter");
  await expect(page.locator("html")).toHaveAttribute("data-user-sort-pending", "true");
  expect(await geometry()).toEqual(before);
  await expect(sort).toBeFocused();
  await page.evaluate(() => document.dispatchEvent(new Event("release-user-sort")));
  await expect(page.locator(".admin-users-table-wrap")).not.toHaveAttribute("aria-busy", "true");
  await expect(table.getByRole("columnheader", { name: "Регистрация" })).toHaveAttribute(
    "aria-sort",
    "descending"
  );
  expect(await geometry()).toEqual(before);
});

for (const width of [1440, 390]) {
  test(`user table plugin columns and filters work at ${width}px`, async ({ page }, testInfo) => {
    const mobile = width < 720;
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/users?theme_preview=dark&users_extensions_demo=1");
    if (!mobile) {
      await expect(page.getByRole("columnheader", { name: "Demo segment" })).toBeVisible();
    }
    const filter = page.getByRole("combobox", { name: "Demo segment", exact: true });
    if (mobile) await page.locator(".admin-users-filter-toggle").click();
    await filter.click();
    await expect(page.getByRole("option", { name: "Staff", exact: true })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`users-extension-menu-${width}.png`) });
    await page.getByRole("option", { name: "Staff", exact: true }).click();
    await expect(page).toHaveURL(/extension_filter=example%3Asegment%3Dstaff/);
    if (mobile) {
      await page.keyboard.press("Escape");
      await expect(page.getByRole("button", { name: "Фильтры (1)", exact: true })).toBeVisible();
    }

    const row = page.locator(mobile ? '[data-mobile-user-id="910001"]' : '[data-user-id="910001"]');
    const cell = row.getByText("Staff", { exact: true });
    await cell.scrollIntoViewIfNeeded();
    await expect(cell).toBeVisible();
    await expect(page.locator(mobile ? "[data-mobile-user-id]" : "tr[data-user-id]")).toHaveCount(
      1
    );
    await page.screenshot({ path: testInfo.outputPath(`users-extension-value-${width}.png`) });

    await page.reload();
    await expect(cell).toBeVisible();
    if (mobile) await page.locator(".admin-users-filter-toggle").click();
    await expect(filter).toContainText("Staff");
    await filter.click();
    await page.getByRole("option", { name: /^(Все|All)$/ }).click();
    await expect(page).not.toHaveURL(/extension_filter/);
    if (mobile) {
      await page.keyboard.press("Escape");
      await expect(page.getByRole("button", { name: "Открыть фильтры" })).toHaveText("Фильтры");
    }
  });
}

for (const [width, language, theme] of [
  [1440, "ru", "light"],
  [1366, "ru", "dark"],
  [390, "en", "dark"],
  [320, "ru", "light"],
] as const) {
  test(`user toolbar and partner column adapt at ${width}px`, async ({ page }, testInfo) => {
    const ru = language === "ru";
    const blacklistLabel = ru ? "Чёрный список" : "Blacklist";
    const matchLabel = ru ? "Есть совпадение" : "Match found";
    const partnerLabel = ru ? "Партнерка" : "Partner";
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(
      ({ language, blacklistLabel, matchLabel }) => {
        localStorage.setItem("rw_minishop_demo_language", language);
        type Api = (path: string, options?: RequestInit) => Promise<unknown>;
        type Bundle = { mount: (target: HTMLElement, props: { api: Api }) => unknown };
        let bundle: Bundle | undefined;
        Object.defineProperty(window, "SubscriptionWebAppAdmin", {
          configurable: true,
          get: () => bundle,
          set(value: Bundle) {
            const mount = value.mount;
            value.mount = (target, props) =>
              mount(target, {
                ...props,
                api: async (path, options) => {
                  const response = await props.api(path, options);
                  if (new URL(path, location.origin).pathname !== "/admin/users") return response;
                  const data = response as { users: object[] };
                  const id = "minishop-blacklist:status";
                  const enabled = new URL(location.href).searchParams.has("test_blacklist");
                  return {
                    ...data,
                    user_balance_enabled: true,
                    partner_balance_enabled: true,
                    users: data.users.map((user, index) => ({
                      ...user,
                      partner_balance_amount_minor: 1250,
                      extension_values: enabled ? { [id]: index ? "❎" : "⛔️" } : {},
                    })),
                    extension_columns: enabled
                      ? [{ id, label: language === "ru" ? "ЧС" : "BL" }]
                      : [],
                    extension_filters: enabled
                      ? [
                          {
                            id,
                            label: blacklistLabel,
                            options: [{ value: "match", label: matchLabel }],
                          },
                        ]
                      : [],
                  };
                },
              });
            bundle = value;
          },
        });
      },
      { language, blacklistLabel, matchLabel }
    );

    const url = `/demo/runtime/admin/users?theme_preview=${theme}`;
    const toolbar = page.locator(".admin-users-toolbar");
    const blacklist = toolbar.getByRole("combobox", { name: blacklistLabel, exact: true });
    const graph = toolbar.locator('[data-admin-action="open-relationships-graph"]');
    const filters = toolbar.locator(".admin-list-toolbar-filters");
    const partner =
      width > 720
        ? page.getByRole("columnheader", { name: partnerLabel, exact: true })
        : page.locator(".admin-users-mobile-list").getByText(partnerLabel, { exact: true }).first();
    const viewport = page.locator("html");

    await page.goto(url);
    await expect(graph).toBeVisible();
    await expect(blacklist).toHaveCount(0);
    await expect(toolbar).not.toHaveAttribute("style", /420px/);
    await page.goto(`${url}&test_blacklist=1`);
    await expect(blacklist).toBeVisible();
    const [buttonBox, graphBox] = await Promise.all([blacklist.boundingBox(), graph.boundingBox()]);
    expect(buttonBox).toMatchObject({ width: 36, height: 36, y: graphBox!.y });
    expect(buttonBox!.x).toBeGreaterThan(graphBox!.x + graphBox!.width);
    await noOverflow(viewport);
    if (width > 720) {
      const filterBox = (await filters.boundingBox())!;
      expect(filterBox.y + filterBox.height).toBeCloseTo(buttonBox!.y + buttonBox!.height);
      expect(filterBox.x + filterBox.width).toBeLessThan(graphBox!.x);
      await expect(page.getByRole("columnheader", { name: "Тариф", exact: true })).toBeVisible();
      await expect(page.getByRole("columnheader", { name: "Рефы", exact: true })).toBeVisible();
      await noOverflow(page.locator(".admin-table-wrap:has(table.admin-users-table)"));
    }

    await blacklist.press("Enter");
    const match = page.getByRole("option", { name: matchLabel, exact: true });
    await expect(match).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("blacklist-open.png") });
    await page.keyboard.press("Escape");
    await expect(blacklist).toBeFocused();
    await blacklist.click();
    await match.click();
    await expect(page).toHaveURL(/extension_filter=minishop-blacklist%3Astatus%3Dmatch/);
    await expect(partner).toBeHidden();
    await toolbar.locator(".admin-users-filter-toggle").click();
    const dialog = page.getByRole("dialog");
    const balanceToggle = dialog.getByRole("checkbox", {
      name: ru ? "Показывать баланс партнёрки" : "Show partner balance",
    });
    await expect(balanceToggle).not.toBeChecked();
    await balanceToggle.click();
    await page.screenshot({ path: testInfo.outputPath("user-filters.png") });
    await dialog.getByRole("button", { name: ru ? "Готово" : "Done", exact: true }).click();
    await expect(partner).toBeVisible();
    if (width === 1440)
      await noOverflow(page.locator(".admin-table-wrap:has(table.admin-users-table)"));

    await page.goto(url);
    await expect(partner).toBeVisible();
    await expect(blacklist).toHaveCount(0);
    await expect(toolbar).not.toHaveAttribute("style", /420px/);
    await page.screenshot({ path: testInfo.outputPath("blacklist-disabled.png") });
  });
}

for (const width of [1440, 390]) {
  test(`invitation link prefix can be edited and saved at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(adminUrl("settings/referral"));
    const field = page.locator('[data-settings-anchor="settings-field:INVITE_LINK_PREFIX"]');
    const input = field.getByRole("textbox", { name: "Префикс ссылок приглашения" });
    await expect(input).toBeVisible();
    await input.fill("join");
    await expect(input).toHaveValue("join");
    await noOverflow(field);
    await field.screenshot({ path: testInfo.outputPath(`invitation-link-prefix-${width}.png`) });
    await page.locator("header").getByRole("button", { name: "Сохранить", exact: true }).click();
    await expect(
      page.locator("header").getByRole("button", { name: "Сохранить", exact: true })
    ).toBeHidden();
    await expect(input).toHaveValue("join");
  });

  test(`required channel diagnostics follow saved settings at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(adminUrl("settings/bot"));
    const field = page.locator('[data-settings-anchor="settings-field:REQUIRED_CHANNEL_ID"]');
    const diagnostic = field.getByRole("status");
    await expect(diagnostic).toContainText("Проверка подписки доступна");
    await expect(diagnostic.locator("time")).toBeVisible();
    await expect(diagnostic.locator("time")).toHaveAttribute("datetime", /T.*Z$/);
    await noOverflow(field);
    await field.screenshot({
      path: testInfo.outputPath(`required-channel-available-${width}.png`),
    });

    await field.locator("input").fill("0");
    await expect(diagnostic).toContainText("Сохраните настройку канала");
    await expect(diagnostic.locator("time")).toHaveCount(0);
    await expect(diagnostic).not.toContainText("Проверка подписки доступна");
    await page.locator("header").getByRole("button", { name: "Сохранить", exact: true }).click();
    await expect(diagnostic).toContainText("Обязательный канал не настроен");
    await expect(diagnostic).toContainText("Проверка ещё не выполнялась");
    await noOverflow(field);
    await field.screenshot({ path: testInfo.outputPath(`required-channel-disabled-${width}.png`) });
  });
}

for (const width of [1440, 768, 390, 320]) {
  for (const theme of ["dark", "light"]) {
    test(`relationship graph supports complete referral and partner navigation at ${width}px ${theme}`, async ({
      page,
    }, testInfo) => {
      const errors: string[] = [];
      let workers = 0;
      let graphRequests = 0;
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("worker", () => workers++);
      page.on("request", (request) => {
        if (new URL(request.url()).pathname.endsWith("/api/admin/users/relationships"))
          graphRequests++;
      });
      await page.setViewportSize({ width, height: width < 600 ? 844 : 900 });
      await page.goto(`/demo/runtime/admin/users/910083?theme_preview=${theme}`);
      await page.locator('[data-admin-action="show-in-relationships-graph"]').click();
      const graph = page.locator("[data-relationships-graph]");
      await expect(graph).toBeVisible();
      await expect(graph.locator(".relationships-stage")).toHaveAttribute("aria-busy", "false");
      await expect(page).toHaveURL(/view=relationships.*focus=910083/);
      const activeNode = graph.locator('[data-graph-user-id="910083"]');
      await expect(activeNode).toBeVisible();
      await expect(activeNode).toHaveCSS("opacity", "1");
      const edgeAppearance = await graph.locator(".relationships-canvas").evaluate((element) => {
        const { cy } = (element as RelationshipCanvas)._cyreg;
        return ["910083", "910094", "910154"].map((target) => {
          const edge = cy.edges(`edge[kind="referral"][target="${target}"]`).first();
          return [edge.style("line-color"), edge.style("target-arrow-color")];
        });
      });
      expect(edgeAppearance).toEqual([
        ["rgb(59,130,246)", "rgb(59,130,246)"],
        ["rgb(59,130,246)", "rgb(59,130,246)"],
        ["rgb(128,128,128)", "rgb(128,128,128)"],
      ]);
      const search = graph.locator('input[type="search"]');
      await search.fill("910154");
      await search.press("Enter");
      await expect(graph.locator('[data-graph-user-id="910154"]')).toHaveCSS("opacity", "0.8");
      await search.fill("910083");
      await search.press("Enter");
      // A middle generation includes both its inviter and its own invitees.
      await expect(
        graph.locator('.relationships-selection li[data-relationship-kind="referral"]')
      ).toHaveCount(5);
      await search.fill("910001");
      await search.press("Enter");
      await expect(graph.locator('[data-graph-user-id="910001"]')).toHaveClass(/selected/);
      const selectedDetails = graph.locator(".relationships-selection dl");
      await expect(selectedDetails.getByText(/^(Доход|Revenue)$/)).toBeVisible();
      await expect(selectedDetails.locator("dd").last()).toHaveText(/\d.*₽/);
      const nodeDetails = graph.locator('[data-graph-user-id="910001"] dl');
      await expect(nodeDetails.getByText(/^(Доход|Revenue)$/)).toBeVisible();
      await expect(nodeDetails.locator("dd").last()).toHaveText(/\d.*₽/);
      expect(
        await graph
          .locator('.relationships-selection li[data-relationship-kind="referral"]')
          .count()
      ).toBeGreaterThan(0);
      expect(
        await graph.locator('.relationships-selection li[data-relationship-kind="partner"]').count()
      ).toBeGreaterThan(0);
      await expect(graph.locator(".relationships-stage canvas").first()).toBeVisible();
      const backgrounds = await graph
        .locator(
          ".relationships-stage, .relationships-node, .admin-list-toolbar, .relationships-selection, .admin-btn"
        )
        .evaluateAll((elements) =>
          elements.map((element) => getComputedStyle(element).backgroundImage)
        );
      expect(backgrounds.every((background) => background === "none")).toBe(true);
      if (width === 1440 && theme === "dark") {
        await page.setViewportSize({ width: 390, height: 844 });
        await expect
          .poll(() =>
            graph.locator(".relationships-node.selected").evaluate((node) => {
              const bounds = node.getBoundingClientRect(),
                stage = node.closest(".relationships-stage")!.getBoundingClientRect();
              return bounds.left >= stage.left && bounds.right <= stage.right;
            })
          )
          .toBe(true);
        await page.screenshot({
          path: testInfo.outputPath("relationships-resized-mobile.png"),
          fullPage: true,
          animations: "disabled",
        });
        await page.setViewportSize({ width, height: 900 });
      }
      const geometry = await graph.locator(".relationships-canvas").evaluate((element) => {
        const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
        return cy.edges().map((edge) => ({
          source: edge.source().id(),
          target: edge.target().id(),
          points: [edge.sourceEndpoint(), ...(edge.segmentPoints() || []), edge.targetEndpoint()],
        }));
      });
      expect(geometry.length).toBeGreaterThan(10);
      const layoutBounds = await graph.locator(".relationships-canvas").evaluate((element) => {
        const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
        const bounds = cy.elements().boundingBox();
        const targets = new Set(cy.edges().map((edge) => edge.target().id()));
        return {
          aspectRatio: bounds.w / bounds.h,
          rootRows: new Set(
            cy
              .nodes()
              .toArray()
              .filter((node) => !targets.has(node.id()))
              .map((node) => Math.round(node.position("y")))
          ).size,
        };
      });
      // Independent families must occupy several rows, even in the overview.
      // INCLUDE_CHILDREN previously flattened this fixture into a 30k-pixel strip.
      expect(layoutBounds.aspectRatio).toBeLessThan(3);
      expect(layoutBounds.rootRows).toBeGreaterThan(2);
      for (const route of geometry) {
        expect(Math.abs(route.points[0].x - route.points[1].x)).toBeLessThan(0.01);
        expect(Math.abs(route.points.at(-1)!.x - route.points.at(-2)!.x)).toBeLessThan(0.01);
        for (let index = 1; index < route.points.length; index++) {
          const before = route.points[index - 1],
            after = route.points[index];
          expect(Math.abs(before.x - after.x) < 0.01 || Math.abs(before.y - after.y) < 0.01).toBe(
            true
          );
        }
      }
      const uuid = graph.locator(".relationships-node.selected dl > div:first-child dd");
      await expect(uuid).toHaveText(/^ms_[0-9a-f]{32}$/);
      expect(await uuid.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(
        true
      );
      const identityGeometry = await graph
        .locator(".relationships-node.selected")
        .evaluate((node) => {
          const avatar = node.querySelector(".admin-avatar")!.getBoundingClientRect();
          const values = Array.from(node.querySelectorAll("dl dd, .admin-user-cell-name")).map(
            (value) => value.getBoundingClientRect()
          );
          return {
            rightOfAvatar: values.every((value) => value.left >= avatar.right),
            fitsHeight: node.scrollHeight <= node.clientHeight,
            height: node.clientHeight,
          };
        });
      expect(identityGeometry.rightOfAvatar).toBe(true);
      expect(identityGeometry.fitsHeight).toBe(true);
      expect(identityGeometry.height).toBeLessThanOrEqual(160);
      if (width === 1440 && theme === "dark") {
        const focusBefore = new URL(page.url()).searchParams.get("focus");
        await graph.locator(".relationships-node").first().focus();
        await page.keyboard.press("Tab");
        await expect
          .poll(() =>
            graph.evaluate((element) => {
              const active = document.activeElement;
              const stage = element.querySelector(".relationships-stage")!,
                overlay = element.querySelector(".relationships-overlays")!;
              if (!active?.matches(".relationships-node")) return false;
              const bounds = active.getBoundingClientRect(),
                viewport = stage.getBoundingClientRect();
              return (
                stage.scrollLeft === 0 &&
                stage.scrollTop === 0 &&
                overlay.scrollLeft === 0 &&
                overlay.scrollTop === 0 &&
                bounds.left >= viewport.left &&
                bounds.right <= viewport.right &&
                bounds.top >= viewport.top &&
                bounds.bottom <= viewport.bottom
              );
            })
          )
          .toBe(true);
        expect(new URL(page.url()).searchParams.get("focus")).toBe(focusBefore);
        await graph.locator('input[type="search"]').press("Enter");
      }
      // Pointer gestures over the HTML card must still reach the canvas beneath it.
      const card = graph.locator(".relationships-node.selected");
      const layer = graph.locator(".relationships-node-layer");
      await graph.locator(".relationships-stage").scrollIntoViewIfNeeded();
      await card.scrollIntoViewIfNeeded();
      const before = await layer.getAttribute("style");
      const cardStyle = await card.getAttribute("style");
      await card.evaluate((element) => element.setAttribute("data-pan-preserved", "true"));
      const bounds = (await card.boundingBox())!;
      const stageBounds = (await graph.locator(".relationships-stage").boundingBox())!;
      const point = {
        x:
          (Math.max(bounds.x, stageBounds.x, 0) +
            Math.min(bounds.x + bounds.width, stageBounds.x + stageBounds.width, width)) /
          2,
        y:
          (Math.max(bounds.y, stageBounds.y, 0) +
            Math.min(
              bounds.y + bounds.height,
              stageBounds.y + stageBounds.height,
              width < 600 ? 844 : 900
            )) /
          2,
      };
      expect(
        await page.evaluate(
          ({ x, y }) => Boolean(document.elementFromPoint(x, y)?.closest(".relationships-canvas")),
          point
        )
      ).toBe(true);
      // Cytoscape deliberately ignores wheel zoom for 250 ms after an ancestor
      // scroll; wait for its real scroll guard instead of sending into it.
      await expect
        .poll(() =>
          graph.locator(".relationships-canvas").evaluate((element) => {
            const cy = (
              element as HTMLDivElement & {
                _cyreg: { cy: Core & { renderer(): { scrollingPage?: boolean } } };
              }
            )._cyreg.cy;
            return Boolean(cy.renderer().scrollingPage);
          })
        )
        .toBe(false);
      // Read the final drag position from the release event. A browser read
      // between move and up can turn a flick into a held release under load.
      await graph.locator(".relationships-canvas").evaluate((element) => {
        const canvas = element as RelationshipCanvas;
        const cy = canvas._cyreg.cy;
        cy.on("tapstart", () => {
          canvas.testReleaseViewport = undefined;
        });
        cy.on("tapend", () => {
          canvas.testReleaseViewport = { pan: { ...cy.pan() }, zoom: cy.zoom() };
        });
      });
      const readReleasedViewport = () =>
        graph.locator(".relationships-canvas").evaluate((element) => {
          const release = (element as RelationshipCanvas).testReleaseViewport;
          if (!release) throw new Error("The graph did not emit tapend for the gesture");
          return release;
        });
      await page.mouse.move(point.x, point.y);
      const panBefore = await graph
        .locator(".relationships-canvas")
        .evaluate((element) =>
          (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy.pan()
        );
      await page.mouse.down();
      await page.mouse.move(point.x + 36, point.y + 24, { steps: 8 });
      await page.mouse.up();
      const panAfter = (await readReleasedViewport()).pan;
      expect(panAfter.x - panBefore.x).toBeCloseTo(36 * 1.5, 0);
      expect(panAfter.y - panBefore.y).toBeCloseTo(24 * 1.5, 0);
      const readPan = () =>
        graph.locator(".relationships-canvas").evaluate((element) => ({
          ...(element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy.pan(),
        }));
      await expect.poll(async () => (await readPan()).x).toBeGreaterThan(panAfter.x + 3);
      // A fresh press stops inertia immediately, without waiting for a drag.
      await page.mouse.down();
      const stopped = await readPan();
      await page.waitForTimeout(100);
      expect(await readPan()).toEqual(stopped);
      await page.mouse.up();
      if (width === 1440 && theme === "dark") {
        await page.emulateMedia({ reducedMotion: "reduce" });
        await page.mouse.down();
        await page.mouse.move(point.x + 48, point.y + 32, { steps: 4 });
        await page.mouse.up();
        const reduced = await readPan();
        await page.waitForTimeout(100);
        expect(await readPan()).toEqual(reduced);
        await page.emulateMedia({ reducedMotion: "no-preference" });
        // Holding a gesture still before release must not cause a stale flick.
        await page.mouse.down();
        await page.mouse.move(point.x + 60, point.y + 40, { steps: 4 });
        await page.waitForTimeout(120);
        await page.mouse.up();
        const held = await readPan();
        await page.waitForTimeout(100);
        expect(await readPan()).toEqual(held);
        // A pause before movement must not dilute the velocity of a fresh flick.
        await page.mouse.down();
        await page.waitForTimeout(150);
        // Cross the native drag threshold far enough to collect several pan
        // samples; a 12px/four-step flick can leave less than 16 ms of movement.
        await page.mouse.move(point.x + 108, point.y + 72, { steps: 8 });
        await page.mouse.up();
        const flick = (await readReleasedViewport()).pan;
        await expect.poll(async () => (await readPan()).x).toBeGreaterThan(flick.x + 3);
        await page.mouse.down();
        await page.mouse.up();
      }
      await expect(layer).not.toHaveAttribute("style", before!);
      await expect(card).toHaveAttribute("style", cardStyle!);
      await expect(card).toHaveAttribute("data-pan-preserved", "true");
      if ((width === 390 || width === 1440) && theme === "dark") {
        const canvas = graph.locator(".relationships-canvas");
        const box = (await canvas.boundingBox())!;
        const touch = { x: box.x + box.width / 2, y: Math.max(70, Math.min(box.y + 120, 760)) };
        const touchInitial = await canvas.evaluate((element) => {
          const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
          return { pan: { ...cy.pan() }, zoom: cy.zoom() };
        });
        const session = await page.context().newCDPSession(page);
        try {
          // A slow CDP round trip can exceed the 80 ms hold threshold. Drive
          // the flick at one move per frame independently of runner load.
          const now = Date.now();
          await page.clock.install({ time: now });
          await page.clock.pauseAt(now + 1000);
          await session.send("Input.dispatchTouchEvent", {
            type: "touchStart",
            touchPoints: [{ ...touch, id: 1 }],
          });
          // Cross the browser/Cytoscape touch threshold before measuring the
          // steady drag: the native initial threshold delta depends on zoom.
          await session.send("Input.dispatchTouchEvent", {
            type: "touchMove",
            touchPoints: [{ x: touch.x + 20, y: touch.y + 10, id: 1 }],
          });
          await expect
            .poll(() =>
              canvas.evaluate(
                (element) =>
                  (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy.pan().x
              )
            )
            .not.toBe(touchInitial.pan.x);
          const touchBefore = await canvas.evaluate((element) => {
            const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
            return { pan: { ...cy.pan() }, zoom: cy.zoom() };
          });
          for (let step = 1; step <= 8; step++) {
            await page.clock.runFor(16);
            await session.send("Input.dispatchTouchEvent", {
              type: "touchMove",
              touchPoints: [{ x: touch.x + 20 + step * 5, y: touch.y + 10 + step * 2.5, id: 1 }],
            });
          }
          await session.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
          await page.clock.resume();
          const touchAfter = await readReleasedViewport();
          expect(touchAfter.pan.x - touchBefore.pan.x).toBeCloseTo(40 * 1.5, 0);
          expect(touchAfter.pan.y - touchBefore.pan.y).toBeCloseTo(20 * 1.5, 0);
          expect(touchAfter.zoom).toBe(touchBefore.zoom);
          await expect.poll(async () => (await readPan()).x).toBeGreaterThan(touchAfter.pan.x + 2);
          // Two fingers retain native 1:1 translation and the exact pinch ratio.
          const start = [
            { x: touch.x - 110, y: touch.y, id: 1 },
            { x: touch.x + 110, y: touch.y, id: 2 },
          ];
          await session.send("Input.dispatchTouchEvent", {
            type: "touchStart",
            touchPoints: start,
          });
          const pinchBefore = await canvas.evaluate((element) => {
            const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
            return { pan: { ...cy.pan() }, zoom: cy.zoom() };
          });
          await session.send("Input.dispatchTouchEvent", {
            type: "touchMove",
            touchPoints: [
              { x: touch.x - 132, y: touch.y, id: 1 },
              { x: touch.x + 132, y: touch.y, id: 2 },
            ],
          });
          await session.send("Input.dispatchTouchEvent", {
            type: "touchMove",
            touchPoints: [
              { x: touch.x - 132 + 10, y: touch.y + 6, id: 1 },
              { x: touch.x + 132 + 10, y: touch.y + 6, id: 2 },
            ],
          });
          await session.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
          const pinched = await canvas.evaluate((element) => {
            const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
            return { pan: { ...cy.pan() }, zoom: cy.zoom() };
          });
          expect(pinched.zoom / pinchBefore.zoom).toBeCloseTo(1.2, 2);
          expect(pinched.pan.x).toBeCloseTo(
            1.2 * pinchBefore.pan.x - 0.2 * (touch.x - box.x) + 10,
            0
          );
          expect(pinched.pan.y).toBeCloseTo(
            1.2 * pinchBefore.pan.y - 0.2 * (touch.y - box.y) + 6,
            0
          );
        } finally {
          await session.detach();
        }
        await expect
          .poll(() =>
            card.evaluate((element) => {
              const canvas = element
                .closest(".relationships-stage")!
                .querySelector(".relationships-canvas") as HTMLDivElement & {
                _cyreg: { cy: Core };
              };
              const point = canvas._cyreg.cy
                .getElementById(element.getAttribute("data-graph-user-id")!)
                .renderedPosition();
              const bounds = element.getBoundingClientRect(),
                viewport = canvas.getBoundingClientRect();
              return Math.max(
                Math.abs(bounds.x + bounds.width / 2 - viewport.x - point.x),
                Math.abs(bounds.y + bounds.height / 2 - viewport.y - point.y)
              );
            })
          )
          .toBeLessThan(1);
        await expect(card).toHaveAttribute("data-pan-preserved", "true");
      }
      await expect
        .poll(() =>
          card.evaluate((element) => {
            const canvas = element
              .closest(".relationships-stage")!
              .querySelector(".relationships-canvas") as HTMLDivElement & { _cyreg: { cy: Core } };
            const point = canvas._cyreg.cy
              .getElementById(element.getAttribute("data-graph-user-id")!)
              .renderedPosition();
            const box = element.getBoundingClientRect(),
              stage = canvas.getBoundingClientRect();
            return Math.max(
              Math.abs(box.x + box.width / 2 - stage.x - point.x),
              Math.abs(box.y + box.height / 2 - stage.y - point.y)
            );
          })
        )
        .toBeLessThan(1);
      const beforeWheel = await layer.getAttribute("style");
      const wheelPoint = { x: Math.round(point.x), y: Math.round(point.y) };
      await page.mouse.move(wheelPoint.x, wheelPoint.y);
      const wheelBefore = await graph
        .locator(".relationships-canvas")
        .evaluate((element, pointer) => {
          const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
          const box = element.getBoundingClientRect();
          return {
            zoom: cy.zoom(),
            x: (pointer.x - box.x - cy.pan().x) / cy.zoom(),
            y: (pointer.y - box.y - cy.pan().y) / cy.zoom(),
          };
        }, wheelPoint);
      await page.mouse.wheel(0, -160);
      await expect(layer).not.toHaveAttribute("style", beforeWheel!);
      await expect
        .poll(() =>
          graph
            .locator(".relationships-canvas")
            .evaluate((element) =>
              (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy.zoom()
            )
        )
        .toBeGreaterThanOrEqual(wheelBefore.zoom * 1.12);
      const wheelAfter = await graph
        .locator(".relationships-canvas")
        .evaluate((element, pointer) => {
          const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
          const box = element.getBoundingClientRect();
          return {
            zoom: cy.zoom(),
            x: (pointer.x - box.x - cy.pan().x) / cy.zoom(),
            y: (pointer.y - box.y - cy.pan().y) / cy.zoom(),
          };
        }, wheelPoint);
      expect(wheelAfter.zoom).toBeLessThanOrEqual(wheelBefore.zoom * 1.25 + 0.000001);
      expect(wheelAfter.x).toBeCloseTo(wheelBefore.x, 4);
      expect(wheelAfter.y).toBeCloseTo(wheelBefore.y, 4);
      await page.mouse.wheel(0, 160);
      await expect
        .poll(() =>
          graph
            .locator(".relationships-canvas")
            .evaluate((element) =>
              (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy.zoom()
            )
        )
        .toBeCloseTo(wheelBefore.zoom, 4);
      await expect(card).toHaveAttribute("style", cardStyle!);
      await expect(card).toHaveAttribute("data-pan-preserved", "true");
      const focusedCards = await graph.locator(".relationships-node").count();
      await graph.getByRole("button", { name: /Весь граф|Fit graph/, exact: true }).click();
      expect(focusedCards).toBeGreaterThan(0);
      expect(focusedCards).toBeLessThanOrEqual(150);
      await expect(graph.locator(".relationships-node")).toHaveCount(0);
      const overview = await graph.locator(".relationships-canvas").evaluate((element) => {
        const cy = (element as RelationshipCanvas)._cyreg.cy;
        const nodes = cy.nodes(":visible");
        return { count: nodes.length, opacity: Number(nodes.first().style("background-opacity")) };
      });
      expect(overview.count).toBeGreaterThan(150);
      expect(overview.opacity).toBeGreaterThan(0);
      await page.locator(".admin-main").evaluate((element) => element.scrollTo({ top: 0 }));
      await page.screenshot({
        path: testInfo.outputPath(`relationships-overview-${theme}-${width}.png`),
        fullPage: true,
        animations: "disabled",
      });
      await graph.locator('input[type="search"]').press("Enter");
      await expect(graph.locator(".relationships-node.selected")).toBeVisible();
      expect(await graph.locator(".relationships-node").count()).toBeLessThanOrEqual(150);
      await graph
        .locator(".relationships-stage")
        .screenshot({ path: testInfo.outputPath(`relationships-${theme}-${width}.png`) });
      await graph
        .locator(".relationships-selection")
        .screenshot({ path: testInfo.outputPath(`relationships-user-${theme}-${width}.png`) });
      await page.locator(".admin-main").evaluate((element) => element.scrollTo({ top: 0 }));
      await page.screenshot({
        path: testInfo.outputPath(`relationships-screen-${theme}-${width}.png`),
        fullPage: true,
        animations: "disabled",
      });
      if (width < 1000) {
        await graph.locator(".relationships-selection").scrollIntoViewIfNeeded();
        await page.screenshot({
          path: testInfo.outputPath(`relationships-details-screen-${theme}-${width}.png`),
          fullPage: true,
          animations: "disabled",
        });
      }
      await noOverflow(graph);
      await graph.getByRole("button", { name: /Снять выделение|Clear selection/ }).click();
      await expect(graph.locator(".relationships-selection")).toHaveCount(0);
      await expect(page).not.toHaveURL(/focus=/);
      await graph.locator('input[type="search"]').press("Enter");
      const parallel = geometry.find((route, index) =>
        geometry.some(
          (other, otherIndex) =>
            index !== otherIndex && route.source === other.source && route.target === other.target
        )
      );
      if (parallel) {
        await graph.locator(".relationships-canvas").evaluate((element, pair) => {
          const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
          cy.fit(cy.getElementById(pair.source).union(cy.getElementById(pair.target)), 32);
        }, parallel);
        await page.locator(".admin-main").evaluate((element) => element.scrollTo({ top: 0 }));
        await page.screenshot({
          path: testInfo.outputPath(`relationships-parallel-${theme}-${width}.png`),
          fullPage: true,
          animations: "disabled",
        });
      }
      // Filters reuse the complete layout and hide users without matching edges.
      const loadedWorkers = workers,
        loadedRequests = graphRequests;
      const initial = await graph.locator(".relationships-canvas").evaluate((element) => {
        const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
        const referrals = new Set(
          cy
            .edges('[kind="referral"]')
            .connectedNodes()
            .map((node) => node.id())
        );
        const partners = new Set(
          cy
            .edges('[kind="partner"]')
            .connectedNodes()
            .map((node) => node.id())
        );
        return {
          nodes: cy.nodes().length,
          referrals: referrals.size,
          partners: partners.size,
          referralOnly: [...referrals].find((id) => !partners.has(id))!,
          positions: cy.nodes().map((node) => ({ id: node.id(), ...node.position() })),
        };
      });
      expect(initial.referrals).not.toBe(initial.partners);
      const filter = graph.getByRole("combobox", { name: /Связи|Connections/, exact: true });
      await filter.click();
      await expect(page.getByRole("listbox")).toBeVisible();
      expect(
        await page
          .getByRole("listbox")
          .evaluate((element) => getComputedStyle(element).backgroundImage)
      ).toBe("none");
      await page.screenshot({
        path: testInfo.outputPath(`relationships-filter-menu-${theme}-${width}.png`),
        fullPage: true,
        animations: "disabled",
      });
      await page.getByRole("option", { name: /Рефералы|Referrals/, exact: true }).click();
      await expect(page).toHaveURL(/graph_kind=referral/);
      await expect
        .poll(() =>
          graph.locator(".relationships-canvas").evaluate((element) => {
            const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
            return cy.nodes(":visible").length;
          })
        )
        .toBe(initial.referrals);
      await expect(
        graph.locator('.relationships-selection li[data-relationship-kind="partner"]')
      ).toHaveCount(0);
      await graph.locator('input[type="search"]').fill(initial.referralOnly);
      await graph.locator('input[type="search"]').press("Enter");
      await expect(graph.locator(".relationships-node.selected")).toHaveAttribute(
        "data-graph-user-id",
        initial.referralOnly
      );
      await filter.click();
      await page.getByRole("option", { name: /Партнёры|Partners/, exact: true }).click();
      await expect(page).toHaveURL(/graph_kind=partner/);
      await expect(page).not.toHaveURL(/focus=/);
      await expect(graph.locator(".relationships-selection")).toHaveCount(0);
      await expect(graph.locator(".relationships-list summary")).toContainText("0");
      await expect(graph.getByRole("button", { name: /Найти|Find/, exact: true })).toBeDisabled();
      const filtered = await graph.locator(".relationships-canvas").evaluate((element) => {
        const cy = (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy;
        return {
          nodes: cy.nodes(":visible").length,
          kinds: cy.edges(":visible").map((edge) => edge.data("kind")),
          positions: cy.nodes().map((node) => ({ id: node.id(), ...node.position() })),
        };
      });
      expect(filtered.nodes).toBe(initial.partners);
      expect(filtered.kinds.every((kind) => kind === "partner")).toBe(true);
      expect(filtered.positions).toEqual(initial.positions);
      expect(workers).toBe(loadedWorkers);
      expect(graphRequests).toBe(loadedRequests);
      await page.locator(".admin-main").evaluate((element) => element.scrollTo({ top: 0 }));
      await page.screenshot({
        path: testInfo.outputPath(`relationships-partners-${theme}-${width}.png`),
        fullPage: true,
        animations: "disabled",
      });
      await page.reload();
      // The document loads before the lazy admin view mounts.
      await graph.waitFor({ state: "visible", timeout: 15_000 });
      await expect(filter).toContainText(/Партнёры|Partners/);
      await expect(graph.locator(".relationships-stage")).toHaveAttribute("aria-busy", "false");
      await page.goBack();
      await expect(filter).toContainText(/Рефералы|Referrals/);
      await expect(graph.locator(".relationships-node.selected")).toHaveAttribute(
        "data-graph-user-id",
        initial.referralOnly
      );
      await page.goForward();
      await expect(filter).toContainText(/Партнёры|Partners/);
      await expect(graph.locator(".relationships-selection")).toHaveCount(0);
      await filter.click();
      await page.getByRole("option", { name: /Все|All/, exact: true }).click();
      await expect(page).not.toHaveURL(/graph_kind=/);
      await expect
        .poll(() =>
          graph
            .locator(".relationships-canvas")
            .evaluate(
              (element) =>
                (element as HTMLDivElement & { _cyreg: { cy: Core } })._cyreg.cy.nodes(":visible")
                  .length
            )
        )
        .toBe(initial.nodes);
      await graph.locator('input[type="search"]').fill("910001");
      await graph.locator('input[type="search"]').press("Enter");
      await page.reload();
      await expect(graph.locator(".relationships-node.selected")).toHaveAttribute(
        "data-graph-user-id",
        "910001"
      );
      await graph
        .getByRole("button", { name: /К списку пользователей|Back to users/, exact: true })
        .click();
      await expect(page.locator('[data-admin-action="open-relationships-graph"]')).toBeVisible();
      await expect(page).not.toHaveURL(/graph_kind=/);
      await page.screenshot({
        path: testInfo.outputPath(`users-list-${theme}-${width}.png`),
        fullPage: true,
        animations: "disabled",
      });
      await page.goBack();
      await expect(graph).toBeVisible();
      await page.goto(`/demo/runtime/admin/users?theme_preview=${theme}&view=relationships`);
      await expect(graph.locator(".relationships-stage")).toHaveAttribute("aria-busy", "false");
      await expect(graph.locator(".relationships-node.selected")).toHaveCount(0);
      await page.screenshot({
        path: testInfo.outputPath(`relationships-default-${theme}-${width}.png`),
        fullPage: true,
        animations: "disabled",
      });
      if (width === 320 || width === 1440) {
        await page.goto(
          `/demo/runtime/admin/users?theme_preview=${theme}&view=relationships&focus=910001&relationships_scenario=long-identity`
        );
        await expect(graph.locator(".relationships-selection")).toContainText(
          "alexandra.rozhdestvenskaya+partner.operations@very-long-domain.example.com"
        );
        await noOverflow(graph);
        await page.screenshot({
          path: testInfo.outputPath(`relationships-long-${theme}-${width}.png`),
          fullPage: true,
          animations: "disabled",
        });
        if (width === 320) {
          await graph.locator(".relationships-selection").scrollIntoViewIfNeeded();
          await page.screenshot({
            path: testInfo.outputPath(`relationships-long-details-${theme}-${width}.png`),
            fullPage: true,
            animations: "disabled",
          });
        }
      }
      expect(errors).toEqual([]);
    });
  }
}

for (const [width, theme] of [
  [1440, "dark"],
  [1440, "light"],
  [390, "dark"],
] as const) {
  test(`relationship graph shows who shares a subscription at ${width}px ${theme}`, async ({
    page,
  }, testInfo) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.setViewportSize({ width, height: width < 600 ? 844 : 900 });
    // An owner without invitations of other kinds: the button is there because they share.
    await page.goto(`/demo/runtime/admin/users/910009?theme_preview=${theme}`);
    await page.locator('[data-admin-action="show-in-relationships-graph"]').click();
    const graph = page.locator("[data-relationships-graph]");
    const canvas = graph.locator(".relationships-canvas");
    const ready = () =>
      expect(graph.locator(".relationships-stage")).toHaveAttribute("aria-busy", "false");
    const shared = graph.locator('.relationships-selection li[data-relationship-kind="family"]');
    await ready();
    await expect(shared).toHaveCount(2);
    await expect(shared.first()).toContainText(/Пользуется подпиской|Uses the subscription/);

    // Every kind has a colour and a line of its own.
    const lines = await canvas.evaluate((element) => {
      const { cy } = (element as RelationshipCanvas)._cyreg;
      return ["referral", "partner", "family"].map((kind) => {
        const edge = cy.edges(`[kind="${kind}"]`).not(".expired-target").first();
        return [
          edge.style("line-color"),
          edge.style("target-arrow-color"),
          edge.style("line-style"),
          edge.style("line-cap"),
        ];
      });
    });
    expect(lines).toEqual([
      ["rgb(59,130,246)", "rgb(59,130,246)", "solid", "butt"],
      ["rgb(217,119,6)", "rgb(217,119,6)", "dashed", "butt"],
      ["rgb(22,163,74)", "rgb(22,163,74)", "dashed", "round"],
    ]);
    const legend = graph.locator(".relationships-legend");
    await expect(legend).toContainText(/Близкие|Shared access/);
    await expect(legend.locator("i.family")).toHaveCSS("border-top-color", "rgb(22, 163, 74)");
    await expect(legend.locator("i.family")).toHaveCSS("border-top-style", "dotted");
    await graph
      .locator(".relationships-stage")
      .screenshot({ path: testInfo.outputPath(`relationships-family-${theme}-${width}.png`) });

    // From the side of a person who uses the subscription.
    await shared.first().getByRole("button").click();
    await expect(page).toHaveURL(/focus=91001[23]/);
    await expect(shared).toHaveCount(1);
    await expect(shared).toContainText(/Делится подпиской|Shares the subscription/);

    // The same two people can be connected twice: as a partner's client and through sharing.
    const search = graph.locator('input[type="search"]');
    await search.fill("910008");
    await search.press("Enter");
    await expect(graph.locator('[data-graph-user-id="910008"]')).toHaveClass(/selected/);
    await expect(shared).toHaveCount(1);
    const twice = await canvas.evaluate((element) => {
      const { cy } = (element as RelationshipCanvas)._cyreg;
      return cy
        .edges('[source="910008"][target="910011"]')
        .map((edge) => `${edge.data("kind")} ${Math.round(edge.sourceEndpoint().x)}`);
    });
    expect(twice.map((edge) => edge.split(" ")[0]).sort()).toEqual(["family", "partner"]);
    expect(new Set(twice.map((edge) => edge.split(" ")[1])).size).toBe(2);

    const filter = graph.getByRole("combobox", { name: /Связи|Connections/, exact: true });
    await filter.click();
    await page.getByRole("option", { name: /Близкие|Shared access/, exact: true }).click();
    await expect(page).toHaveURL(/graph_kind=family/);
    const visible = () =>
      canvas.evaluate((element) => {
        const { cy } = (element as RelationshipCanvas)._cyreg;
        return {
          people: cy.nodes(":visible").length,
          kinds: cy.edges(":visible").map((edge) => edge.data("kind")),
        };
      });
    const families = { people: 7, kinds: Array(4).fill("family") };
    await expect.poll(visible).toEqual(families);
    await expect(
      graph.locator('.relationships-selection li:not([data-relationship-kind="family"])')
    ).toHaveCount(0);
    await page.reload();
    await ready();
    await expect(filter).toContainText(/Близкие|Shared access/);
    await expect.poll(visible).toEqual(families);
    await noOverflow(graph);
    await page.locator(".admin-main").evaluate((element) => element.scrollTo({ top: 0 }));
    await page.screenshot({
      path: testInfo.outputPath(`relationships-family-screen-${theme}-${width}.png`),
      fullPage: true,
      animations: "disabled",
    });
    expect(errors).toEqual([]);
  });
}

test("relationship graph omits isolated users and recovers from worker failures", async ({
  page,
}, testInfo) => {
  await page.goto("/demo/runtime/admin/users/910370?theme_preview=dark");
  await expect(page.locator(".admin-user-detail-page")).toBeVisible();
  await expect(page.locator('[data-admin-action="show-in-relationships-graph"]')).toHaveCount(0);
  await page.goto("/demo/runtime/admin/users?theme_preview=dark&view=relationships&focus=910370");
  const graph = page.locator("[data-relationships-graph]");
  await expect(graph.locator(".relationships-stage")).toHaveAttribute("aria-busy", "false");
  await expect(graph.getByRole("status")).toContainText(/нет связей|no connections/);
  await expect(graph.locator('[data-graph-user-id="910370"]')).toHaveCount(0);
  const workerPattern = "**/subscription_webapp_admin.relationships-layout.*.js";
  await page.route(workerPattern, (route) => route.abort());
  await page.reload();
  await expect(graph.getByRole("alert")).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("relationships-error-screen.png"),
    fullPage: true,
    animations: "disabled",
  });
  await page.unroute(workerPattern);
  await graph.getByRole("button", { name: /Обновить|Refresh/, exact: true }).click();
  await expect(graph.getByRole("alert")).toHaveCount(0);
  await expect(graph.locator(".relationships-stage")).toHaveAttribute("aria-busy", "false");
  await expect(graph.locator(".relationships-node").first()).toBeVisible();
  await page.goto("/demo/runtime/admin/partners/partner/10001?theme_preview=dark");
  await page.locator('[data-admin-action="show-partner-in-relationships-graph"]').click();
  await expect(graph.locator(".relationships-node.selected")).toHaveAttribute(
    "data-graph-user-id",
    "910001"
  );
  await page.goto(
    "/demo/runtime/admin/users?theme_preview=light&view=relationships&relationships_scenario=empty"
  );
  await expect(graph.locator(".admin-empty")).toContainText(/связей пока нет|connections yet/);
  await expect(graph.locator(".relationships-stage")).toBeHidden();
  const filter = graph.getByRole("combobox", { name: /Связи|Connections/, exact: true });
  await filter.click();
  await page.getByRole("option", { name: /Партнёры|Partners/, exact: true }).click();
  await expect(filter).toBeEnabled();
  await expect(page).toHaveURL(/graph_kind=partner/);
  await filter.click();
  await page.getByRole("option", { name: /Все|All/, exact: true }).click();
  await expect(page).not.toHaveURL(/graph_kind=/);
  await page.screenshot({
    path: testInfo.outputPath("relationships-empty-screen.png"),
    fullPage: true,
    animations: "disabled",
  });
});

for (const width of [1440, 768, 390]) {
  test(`payment buttons stay inside their payment system at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    for (const [provider, steps] of [
      ["Cryptomus", [["subscription", "CRYPTOMUS_SUBSCRIPTION"]]],
      [
        "CisPay",
        [
          ["subscription-card", "CISPAY_SUBSCRIPTION_CARD"],
          ["subscription-sbp", "CISPAY_SUBSCRIPTION_SBP"],
        ],
      ],
      [
        "YooKassa",
        [
          ["sbp", "YOOKASSA_SBP"],
          ["bank-card", "YOOKASSA_BANK_CARD"],
        ],
      ],
    ] as const) {
      await page.goto(adminUrl("settings/payments"));
      const open = page.locator(`[data-open-provider="${provider}"]`);
      await expect(open).toHaveCount(1);
      await open.click();
      const editor = page.locator(`[data-provider-editor="${provider}"]`);
      for (const [step, key] of steps) {
        await editor.locator(`.cb-rail-item[data-step="${step}"]`).click();
        await expect(editor).toHaveAttribute("data-step", step);
        const fee = editor.locator(
          `[data-settings-anchor="settings-field:${key}_REPORTING_FEE_PERCENT"]`
        );
        await expect(fee.getByRole("spinbutton")).toBeVisible();
        await noOverflow(editor.locator(".cb-editor-middle"));
        await page.screenshot({ path: testInfo.outputPath(`${provider}-${step}-${width}.png`) });
      }
      await page.locator("[data-editor-back]").click();
      await expect(editor).toHaveCount(0);
      await expect(page).toHaveURL(/\/admin\/settings\/payments(\?|$)/);
    }
  });
}

async function noOverflow(element: Locator, vertical = false) {
  const bounds = await element.evaluate((node) => ({
    x: node.scrollWidth - node.clientWidth,
    y: node.scrollHeight - node.clientHeight,
  }));
  expect(bounds.x).toBeLessThanOrEqual(2);
  if (vertical) expect(bounds.y).toBeLessThanOrEqual(2);
}

async function alignedSearch(page: Page) {
  const controls = page.locator(
    ".admin-list-toolbar-search .input, .admin-list-toolbar-search .admin-btn"
  );
  await expect(controls.first()).toBeVisible();
  const heights = await controls.evaluateAll((nodes) =>
    nodes
      .filter((node) => node.getClientRects().length)
      .map((node) => node.getBoundingClientRect().height)
  );
  expect(heights.length).toBeGreaterThanOrEqual(2);
  expect(Math.max(...heights) - Math.min(...heights)).toBeLessThanOrEqual(1);
}

async function copyFullLink(page: Page, field: Locator) {
  const input = field.locator("input");
  const value = await input.inputValue();
  expect(value).toMatch(/^https:\/\//);
  await input.click();
  expect(
    await input.evaluate((node: HTMLInputElement) => node.selectionEnd! - node.selectionStart!)
  ).toBe(value.length);
  await field.locator("button").first().click();
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(value);
  await noOverflow(field);
  const heights = await field
    .locator("input, button")
    .evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().height));
  expect(Math.max(...heights) - Math.min(...heights)).toBeLessThanOrEqual(1);
}

for (const [device, viewport] of [
  ["desktop", { width: 1440, height: 900 }],
  ["mobile", { width: 390, height: 844 }],
] as const) {
  test(`promo balance effect is editable on ${device}`, async ({ page }, testInfo) => {
    await page.setViewportSize(viewport);
    await page.goto(
      `/demo/runtime/admin/promos?theme_preview=${device === "mobile" ? "light" : "dark"}`
    );
    await page.getByRole("button", { name: "Создать код", exact: true }).click();
    const dialog = page.getByRole("dialog");
    const effect = dialog.getByRole("checkbox", { name: "Личный баланс", exact: true });
    const amount = dialog.getByRole("textbox", { name: "Сумма, RUB", exact: true });
    const create = dialog.getByRole("button", { name: "Создать", exact: true });
    await dialog.getByPlaceholder("AUTO").fill("CREDIT231");
    await effect.check();
    await expect(dialog.getByRole("combobox", { name: "Применений на человека" })).toHaveCount(0);
    await expect(dialog.getByRole("checkbox", { name: "Бонусные дни", exact: true })).toBeHidden();
    await expect(create).toBeDisabled();
    await amount.fill("150,555");
    await expect(amount).toHaveAttribute("aria-invalid", "true");
    await expect(create).toBeDisabled();
    await amount.fill("150,50");
    await expect(amount).toHaveValue("150,50");
    await expect(create).toBeEnabled();
    await amount.evaluate((input) => input.scrollIntoView({ block: "center" }));
    await noOverflow(dialog.locator(".dialog-body-scroll > .scroll-area__viewport"));
    await page.screenshot({ path: testInfo.outputPath("balance-code-create.png") });
    await create.click();
    await expect(dialog).toBeHidden();
    await expect(page.getByText(/\+.*150[.,]50.*на личный баланс/).first()).toBeVisible();
    await page.getByRole("button", { name: "Редактировать", exact: true }).first().click();
    await expect(amount).toHaveValue("150.5");
    await amount.fill("175");
    await amount.evaluate((input) => input.scrollIntoView({ block: "center" }));
    await noOverflow(dialog.locator(".dialog-body-scroll > .scroll-area__viewport"));
    await page.screenshot({ path: testInfo.outputPath("balance-code-edit.png") });
    await dialog.getByRole("button", { name: "Сохранить", exact: true }).click();
    await expect(dialog).toBeHidden();
    await expect(page.getByText(/\+.*175[.,]00.*на личный баланс/).first()).toBeVisible();
  });

  test(`promo expiry uses the shared calendar and preserves time on ${device}`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto(adminUrl("promos"));
    await page.getByRole("button", { name: "Редактировать", exact: true }).first().click();
    const dialog = page.locator(".admin-promo-edit-dialog");
    await expect(dialog).toBeVisible();
    await expect(dialog.locator('input[type="datetime-local"]')).toHaveCount(0);
    const trigger = dialog.getByRole("button", { name: "Действует до", exact: true });
    const unlimited = dialog.getByRole("checkbox", { name: "Без ограничения", exact: true });
    await trigger.click();
    const calendar = page.locator(".date-input-popover");
    await expect(calendar).toBeVisible();
    const bounds = await calendar.boundingBox();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(viewport.width);
    await noOverflow(calendar);
    await calendar.locator(".date-input-day:not([data-outside-month])").nth(15).click();
    await expect(calendar).toBeHidden();
    await trigger.click();
    await expect(calendar).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(calendar).toBeHidden();
    await expect(dialog).toBeVisible();
    await expect(trigger).toBeFocused();
    await dialog.getByRole("button", { name: "Очистить дату: Действует до", exact: true }).click();
    await expect(unlimited).toBeChecked();
    await expect(trigger).toBeDisabled();
    await unlimited.uncheck();
    await expect(trigger).toBeEnabled();
    const field = dialog.locator(".date-input-shell");
    await noOverflow(field.locator(".date-input"));
    for (const [part, value] of Object.entries({
      year: "2031",
      month: "05",
      day: "20",
      hour: "14",
      minute: "30",
    })) {
      await field.locator(`[data-segment="${part}"]`).pressSequentially(value);
    }
    await expect(field.locator('[data-segment="year"]')).toHaveAttribute("aria-valuenow", "2031");
    await expect(field.locator('[data-segment="hour"]')).toHaveAttribute("aria-valuenow", "14");
    await expect(field.locator('[data-segment="minute"]')).toHaveAttribute("aria-valuenow", "30");
    await expect(unlimited).not.toBeChecked();
    await expect(dialog.getByRole("button", { name: "Сохранить", exact: true })).toBeEnabled();
    await noOverflow(dialog);
  });

  test(`guest checkout uses shared email validation on ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto("/demo/runtime/login?mock=auth&plan=standard&theme_preview=dark");
    await expect(page.getByRole("heading", { name: "Укажите email", exact: true })).toBeVisible();
    const email = page.locator('.checkout-card input[type="email"]');
    await expect(email).toHaveClass(/input/);
    await expect(email).toHaveAttribute("autocomplete", "email");
    await email.fill("invalid");
    await email.press("Enter");
    await expect(email).toHaveAttribute("aria-invalid", "true");
    await email.fill("ui-regression@example.test");
    await expect(email).not.toHaveAttribute("aria-invalid", "true");
    await expect(email).toHaveValue("ui-regression@example.test");
    await noOverflow(page.locator(".checkout-card"));
  });

  test(`subscription extension uses the shared calendar on ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(
      "/demo/runtime/admin/users/ms_100000000000400080000000000de418?theme_preview=dark"
    );
    const action = page.locator(".admin-user-action-sheet--extend");
    await action.getByRole("button", { name: "Указать дату", exact: true }).click();
    await expect(action.locator('input[type="date"]')).toHaveCount(0);
    const trigger = action.getByRole("button", { name: "Новая дата окончания", exact: true });
    const submit = action.getByRole("button", { name: "Изменить срок", exact: true });
    await expect(submit).toBeDisabled();
    await trigger.press("Enter");
    const calendar = page.locator(".date-input-popover");
    await expect(calendar).toBeVisible();
    await expect(calendar.locator(".date-input-day[data-disabled]").first()).toBeVisible();
    const bounds = await calendar.boundingBox();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(viewport.width);
    await noOverflow(calendar);
    const availableDay = calendar.locator(".date-input-day:not([data-disabled])").first();
    const selectedDate = await availableDay.getAttribute("data-value");
    const tomorrow = new Date();
    tomorrow.setUTCDate(tomorrow.getUTCDate() + 1);
    expect(selectedDate! >= tomorrow.toISOString().slice(0, 10)).toBe(true);
    await availableDay.click();
    await page.keyboard.press("Escape");
    await expect(calendar).toBeHidden();
    await expect(trigger).toBeFocused();
    await expect(submit).toBeEnabled();
    await trigger.click();
    await expect(calendar.locator(".date-input-day[data-selected]")).toHaveAttribute(
      "data-value",
      selectedDate!
    );
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();
    await action
      .getByRole("button", { name: "Очистить дату: Новая дата окончания", exact: true })
      .click();
    await expect(submit).toBeDisabled();
    await expect(trigger).toBeFocused();
    await noOverflow(action);
    expect(errors).toEqual([]);
  });

  test(`account merge with email confirmation fits on ${device}`, async ({ page }, testInfo) => {
    await page.setViewportSize(viewport);
    await page.goto(
      "/demo/runtime/app/?mock=checkout-addons&theme_preview=dark&telegram_auth=account_merge_required"
    );
    const dialog = page.locator(".account-merge-dialog");
    await expect(dialog).toBeVisible();
    await expect(dialog.getByRole("heading", { name: "Объединение аккаунтов" })).toBeVisible();
    await expect(dialog.locator(".account-merge-form input")).toHaveValue("123456");
    await expect(
      dialog.getByRole("button", { name: "Подтвердить через Google", exact: true })
    ).toBeVisible();
    await expect(
      dialog.getByRole("button", { name: "Подтвердить через Discord", exact: true })
    ).toBeVisible();
    await expect(
      dialog.getByRole("button", { name: "Подтвердить через Yandex", exact: true })
    ).toBeVisible();
    await noOverflow(dialog);
    const bounds = await dialog.boundingBox();
    expect(bounds).not.toBeNull();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(viewport.width);
    await dialog.screenshot({ path: testInfo.outputPath(`account-merge-email-${device}.png`) });
    await dialog.locator(".account-merge-form input").fill("000000");
    await dialog.getByRole("button", { name: "Объединить аккаунты", exact: true }).click();
    await expect(dialog).toContainText("Неверный код");
    await dialog.locator(".account-merge-form input").fill("123456");
    await dialog.getByRole("button", { name: "Объединить аккаунты", exact: true }).click();
    await expect(dialog).toContainText("Аккаунты объединены");
  });

  test(`provider merge works with email disabled on ${device}`, async ({ page }, testInfo) => {
    await page.setViewportSize(viewport);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(
      "/demo/runtime/app/?mock=checkout-addons&theme_preview=dark&merge_demo=provider-only&external_auth=yandex:account_merge_required"
    );
    const dialog = page.locator(".account-merge-dialog");
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText("Подтверждённый профиль Yandex");
    await expect(dialog.locator(".account-merge-form")).toHaveCount(0);
    await expect(
      dialog.getByRole("button", { name: "Подтвердить через Discord", exact: true })
    ).toBeVisible();
    await noOverflow(dialog);
    await dialog.screenshot({ path: testInfo.outputPath(`account-merge-providers-${device}.png`) });
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    expect(errors).toEqual([]);

    await page.goto(
      "/demo/runtime/app/?mock=checkout-addons&theme_preview=dark&merge_demo=provider-only&external_auth=google:account_merge_ready"
    );
    await expect(dialog).toContainText("Вход в текущий аккаунт подтверждён");
    await expect(dialog.locator("input")).toHaveCount(0);
    await dialog.getByRole("button", { name: "Объединить аккаунты", exact: true }).click();
    await expect(dialog).toContainText("Аккаунты объединены");
    expect(errors).toEqual([]);
  });

  test(`future provider can reconfirm account ownership on ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto(
      "/demo/runtime/app/?mock=checkout-addons&theme_preview=dark&merge_demo=future&external_auth=discord:account_merge_required"
    );
    const dialog = page.locator(".account-merge-dialog");
    const button = dialog.getByRole("button", {
      name: "Подтвердить через future-provider",
      exact: true,
    });
    await expect(button).toBeVisible();
    await noOverflow(dialog);
    await page.route("**/auth/future-provider/start?*", (route) => route.fulfill({ body: "" }));
    const request = page.waitForRequest("**/auth/future-provider/start?*");
    await button.click();
    const url = new URL((await request).url());
    expect(url.searchParams.get("purpose")).toBe("merge");
    expect(url.searchParams.get("return_to")).toBe("/settings/security");
  });

  test(`registered future providers can create and link accounts on ${device}`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize(viewport);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto("/demo/runtime/login?mock=auth&provider_demo=future&theme_preview=dark");
    const login = page.getByRole("button", { name: "Войти через future-provider", exact: true });
    await expect(login).toBeVisible();
    await expect(login.locator('[data-provider-logo="future-provider"]')).toBeVisible();
    await expect(page.locator('[data-provider-logo="google"]')).toBeVisible();
    await expect(page.locator('[data-provider-logo="yandex"]')).toBeVisible();
    await expect(page.locator('[data-provider-logo="discord"]')).toBeVisible();
    await noOverflow(page.locator(".auth-provider-stack"));
    await page
      .locator(".auth-provider-stack")
      .screenshot({ path: testInfo.outputPath(`future-provider-login-${device}.png`) });
    await page.route("**/auth/future-provider/start?*", (route) => route.fulfill({ body: "" }));
    const loginRequest = page.waitForRequest("**/auth/future-provider/start?*");
    await login.click();
    expect(new URL((await loginRequest).url()).searchParams.get("purpose")).toBe("login");

    await page.goto(
      "/demo/runtime/settings/security?mock=future-providers&provider_demo=future&theme_preview=dark"
    );
    const methods = page.locator(".security-methods");
    const row = methods
      .locator(".settings-row")
      .filter({ has: page.locator('[data-provider-logo="future-provider"]') });
    await expect(row).toContainText("future-provider");
    await expect(row).toContainText("Привязать аккаунт");
    await expect(methods).toContainText("Discord user");
    await noOverflow(methods);
    await methods.screenshot({
      path: testInfo.outputPath(`future-provider-security-${device}.png`),
    });
    const linkRequest = page.waitForRequest("**/auth/future-provider/start?*");
    await row.click();
    expect(new URL((await linkRequest).url()).searchParams.get("purpose")).toBe("link");

    await page.goto(
      "/demo/runtime/settings/security?mock=future-providers&provider_demo=future&future_linked=1&theme_preview=dark"
    );
    await expect(methods).toContainText("Future user");
    await expect(
      methods.getByRole("button", { name: "Отвязать future-provider", exact: true })
    ).toBeVisible();
    expect(errors).toEqual([]);
  });

  test(`gift navigation initializes from the profile on ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const url = (scenario: string) =>
      `/demo/runtime/app/?mock=partner-referral-disabled&theme_preview=dark&gift_demo=${scenario}`;
    const navigation = page.locator(".bottom-nav");
    const bonuses = navigation.getByRole("button", { name: "Бонусы", exact: true });

    // The demo /me response deliberately exposes id, never the admin-only user_id.
    await page.goto(url("empty"));
    await expect(bonuses).toBeVisible();
    await bonuses.click();
    await expect(page.locator(".gift-list")).toContainText("Здесь появятся");
    await expect(
      page.locator(".gift-entry").getByRole("button", { name: "Подарить" })
    ).toBeVisible();

    for (const scenario of ["loading", "error"]) {
      await page.goto(url(scenario));
      await expect(bonuses).toBeVisible();
      await bonuses.click();
      const entry = page.locator(".gift-entry");
      await expect(entry).toBeVisible();
      await expect(entry.getByRole("button", { name: "Подарить" })).toBeVisible();
      if (scenario === "loading")
        await expect(entry.locator(".gift-list")).toContainText("Загрузка");
      else await expect(entry.getByRole("alert")).toBeVisible();
    }

    await page.goto(url("disabled"));
    await expect(bonuses).toBeVisible();
    await bonuses.click();
    await expect(page.locator(".gift-entry .copy-link-field").first()).toBeVisible();
    await expect(page.locator(".gift-entry").getByRole("button", { name: "Подарить" })).toHaveCount(
      0
    );
    await page.goto(url("disabled-empty"));
    await expect(navigation).toBeVisible();
    await expect(navigation.getByRole("button", { name: "Партнёрка", exact: true })).toBeVisible();
    await expect(bonuses).toHaveCount(0);

    await page.goto(`${url("received")}&gift=${"R".repeat(43)}`);
    await expect(
      page.locator(".arrival-screen").getByRole("button", { name: "Активировать подарок" })
    ).toBeVisible();
    expect(errors).toEqual([]);
  });

  test(`bonus cards share corners and spacing on ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto(
      "/demo/runtime/app/?mock=checkout-addons&path=/invite&gift_demo=empty&theme_preview=dark"
    );
    await expect(page.locator(".gift-entry")).toBeVisible();
    await expect(page.locator(".gift-entry")).toHaveCSS("background-image", "none");
    const layout = await page.locator("main.content").evaluate((node) => {
      const gift = node.querySelector<HTMLElement>(".gift-entry")!;
      const promo = node
        .querySelector<HTMLElement>(".promo-heading")!
        .closest<HTMLElement>(".card")!;
      const referral = node.querySelector<HTMLElement>(".bonus-card")!;
      return {
        radii: [gift, promo, referral].map((card) => getComputedStyle(card).borderRadius),
        gaps: [
          promo.getBoundingClientRect().top - gift.getBoundingClientRect().bottom,
          referral.getBoundingClientRect().top - promo.getBoundingClientRect().bottom,
        ],
      };
    });
    expect(new Set(layout.radii).size).toBe(1);
    expect(Math.abs(layout.gaps[0] - layout.gaps[1])).toBeLessThanOrEqual(1);
    await noOverflow(page.locator(".gift-entry"));
  });

  test(`remaining admin lists reuse toolbar controls on ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(adminUrl("partners"));
    for (const tab of [1, 2, 3]) {
      await page.locator('.partners-toolbar [role="tab"]').nth(tab).click();
      const toolbar = page.locator(".partner-list-toolbar");
      await expect(toolbar).toBeVisible();
      await alignedSearch(page);
      await expect(toolbar.locator(".admin-field-label > span")).toHaveCSS("font-size", "11px");
      await expect(toolbar.locator(".admin-field-label > span")).toHaveCSS(
        "text-transform",
        "uppercase"
      );
      await noOverflow(toolbar);
      const input = toolbar.locator('input[type="search"]');
      await input.fill("missing-user-example");
      await input.press("Enter");
      await expect(toolbar.locator(".admin-list-toolbar-summary strong")).toHaveText("0");
      await input.fill("");
      await input.press("Enter");
      await expect(toolbar.locator(".admin-list-toolbar-summary strong")).not.toHaveText("0");
      await toolbar.locator(".admin-select-trigger").click();
      await expect(page.getByRole("option").first()).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(toolbar).toBeVisible();
    }
    for (const route of ["logs", "support", "backups"]) {
      await page.goto(adminUrl(route));
      const toolbar = page.locator(".admin-list-toolbar");
      await expect(toolbar).toBeVisible();
      await noOverflow(toolbar);
      if (route === "backups") {
        await toolbar.getByRole("button", { name: "Обновить", exact: true }).click();
        await expect(page.locator(".backups-restore-card")).toBeVisible();
        const radios = page.getByRole("radio");
        const choices = page.locator(".backups-archive-choice");
        await expect(radios).toHaveCount(2);
        await expect(page.getByRole("checkbox", { name: "БД" })).toHaveCount(0);
        await choices.nth(1).locator("span").last().click();
        await expect(radios.nth(1)).toBeChecked();
        await expect(page.getByRole("checkbox", { name: "БД" })).toBeEnabled();
        await expect(page.locator(".backups-selected-name")).toHaveText(
          await choices.nth(1).innerText()
        );
        const confirmation = page.locator(".backups-confirmation input");
        await confirmation.fill(await choices.nth(1).innerText());
        await radios.nth(1).press("ArrowUp");
        await expect(radios.first()).toBeChecked();
        await expect(confirmation).toHaveValue("");
        await noOverflow(page.locator(".backups-table"));
        if (device === "mobile") {
          await expect(page.locator(".backups-table thead th")).toHaveCount(3);
          const target = await choices.first().boundingBox();
          expect(target?.height).toBeGreaterThanOrEqual(44);
        }
      } else {
        await alignedSearch(page);
        await toolbar.getByRole("button", { name: "Найти", exact: true }).click();
        if (route === "support") {
          await expect(toolbar.locator(".admin-list-toolbar-summary")).toHaveCount(0);
          if (device === "mobile") {
            await expect(toolbar.locator(".admin-list-toolbar-filters")).toBeHidden();
            await toolbar.getByRole("button", { name: "Фильтры" }).click();
          }
          const filters = page.locator(
            device === "mobile"
              ? ".support-filter-dialog .admin-select-trigger"
              : ".support-list-toolbar .admin-select-trigger"
          );
          await expect(filters).toHaveCount(3);
          for (let index = 0; index < 3; index++) {
            await filters.nth(index).click();
            await expect(page.getByRole("option").first()).toBeVisible();
            await page.keyboard.press("Escape");
          }
          if (device === "mobile") {
            await page.locator(".support-filter-dialog .dialog-close-button").click();
            await page.setViewportSize({ width: 390, height: 460 });
            const content = page.locator(".admin-content");
            const heading = page.locator(".admin-header");
            await expect
              .poll(() =>
                content.evaluate((element) => element.scrollHeight - element.clientHeight)
              )
              .toBeGreaterThan(120);
            const headingTop = await heading.evaluate(
              (element) => element.getBoundingClientRect().top
            );
            await content.evaluate((element) => (element.scrollTop = 120));
            await expect
              .poll(() => heading.evaluate((element) => element.getBoundingClientRect().top))
              .toBeLessThan(headingTop - 60);
            await page.setViewportSize(viewport);
          }
        }
      }
    }
    expect(errors).toEqual([]);
  });

  test(`shared list controls and gift creation remain consistent on ${device}`, async ({
    page,
    context,
  }, testInfo) => {
    await page.setViewportSize(viewport);
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(adminUrl("users"));
    await expect(page.locator(".admin-users-search-button")).toBeVisible();
    await alignedSearch(page);
    if (device === "mobile") {
      await expect(page.locator(".admin-list-toolbar-filters")).toBeHidden();
      await page.evaluate(() => {
        document.documentElement.style.setProperty("--telegram-fullscreen-fallback-top", "96px");
        document.documentElement.style.setProperty("--tg-content-safe-area-inset-bottom", "30px");
      });
      await page.locator(".admin-users-filter-toggle").click();
      const dialog = page.locator(".admin-users-filter-dialog");
      await expect(dialog).toBeVisible();
      await expect
        .poll(() => dialog.boundingBox())
        .toEqual({ x: 0, y: 0, width: viewport.width, height: viewport.height });
      const headingBounds = await dialog.locator(".dialog-head").boundingBox();
      expect(headingBounds!.y).toBeGreaterThanOrEqual(96);
      const shortViewport = { width: viewport.width, height: 460 };
      await page.setViewportSize(shortViewport);
      await expect.poll(() => dialog.boundingBox()).toEqual({ x: 0, y: 0, ...shortViewport });
      await dialog.locator('.admin-select-trigger[aria-label="Фильтр"]').click();
      const menu = page.locator(".admin-select-content[data-state='open']");
      const menuViewport = menu.locator(".admin-select-viewport");
      await expect(page.getByRole("option").first()).toBeVisible();
      const menuBounds = await menu.boundingBox();
      expect(menuBounds).not.toBeNull();
      expect(menuBounds!.y).toBeGreaterThanOrEqual(96);
      expect(menuBounds!.y + menuBounds!.height).toBeLessThanOrEqual(shortViewport.height - 12);
      await expect
        .poll(() => menuViewport.evaluate((node) => node.scrollHeight - node.clientHeight))
        .toBeGreaterThan(0);
      await menuViewport.evaluate((node) => {
        node.scrollTop = node.scrollHeight;
      });
      await expect(menu.getByRole("option").last()).toBeInViewport();
      await page.keyboard.press("Escape");
      await expect(dialog).toBeVisible();
      const done = dialog.getByRole("button", { name: "Готово", exact: true });
      await done.scrollIntoViewIfNeeded();
      await expect(done).toBeInViewport();
      const doneBounds = await done.boundingBox();
      expect(Math.round(doneBounds!.y + doneBounds!.height)).toBeLessThanOrEqual(
        shortViewport.height - 30
      );
      await dialog.locator(".dialog-head button").click();
      await page.setViewportSize(viewport);
    }

    // Users have enough pages for the jump field; short lists show page buttons only.
    await page.goto(adminUrl("users"));
    await expect(page.locator(".admin-pagination-jump-input")).toBeVisible();
    const currentPage = page.locator(".admin-pagination-page[aria-current='page']");
    await expect(currentPage).toHaveCount(1);
    const selectedColor = await currentPage.evaluate(
      (button) => getComputedStyle(button).backgroundColor
    );
    for (const button of await page
      .locator(".admin-pagination-page:not([aria-current='page'])")
      .all()) {
      expect(await button.evaluate((node) => getComputedStyle(node).backgroundColor)).not.toBe(
        selectedColor
      );
    }
    const paginationHeights = await page
      .locator(".admin-pagination input, .admin-pagination button")
      .evaluateAll((nodes) =>
        nodes
          .filter((node) => node.getClientRects().length)
          .map((node) => node.getBoundingClientRect().height)
      );
    expect(paginationHeights.length).toBeGreaterThan(2);
    expect(Math.max(...paginationHeights) - Math.min(...paginationHeights)).toBeLessThanOrEqual(1);
    await page.goto(adminUrl("gifts"));
    const rows = page.locator(
      device === "desktop" ? ".gift-desktop tbody tr" : ".gift-mobile-card"
    );
    await expect(rows.first()).toBeVisible();
    await alignedSearch(page);
    await rows.first().locator(".details-toggle").click();
    const details = page.locator(".admin-gift-dialog");
    await expect(details.locator(".copy-link-field")).toHaveCount(0);
    await details.locator(".dialog-head button").click();
    await expect(page.locator(".admin-list-toolbar-filters")).toBeVisible();
    await page.locator('.gifts-toolbar .admin-select-trigger[aria-label="Источник"]').click();
    await page.getByRole("option", { name: "От администратора", exact: true }).click();
    await expect(rows).toHaveCount(1);
    const provider = rows.first().locator(".admin-payment-provider");
    await expect(provider).toContainText("От администратора");
    await expect(provider.locator(".admin-payment-provider-logo")).toHaveText("🎁");
    await rows.first().locator(".details-toggle").click();
    await expect(details.locator(".admin-payment-provider-logo")).toHaveText("🎁");
    const webLink = details.locator(".copy-link-field").filter({
      has: page.getByRole("textbox", { name: "Ссылка для Web App", exact: true }),
    });
    const telegramLink = details.locator(".copy-link-field").filter({
      has: page.getByRole("textbox", { name: "Ссылка для Telegram", exact: true }),
    });
    await expect(details.getByText("Ссылка для Web App", { exact: true })).toBeVisible();
    await expect(details.getByText("Ссылка для Telegram", { exact: true })).toBeVisible();
    await expect(telegramLink.locator("input")).toHaveValue(
      `https://t.me/minishop_demo_bot?start=gift_${"R".repeat(43)}`
    );
    await copyFullLink(page, webLink);
    await expect(telegramLink.getByRole("button")).toHaveText("Копировать");
    await copyFullLink(page, telegramLink);
    await expect(webLink.getByRole("button")).toHaveText("Копировать");
    await noOverflow(details.locator(".dialog-body-scroll > .scroll-area__viewport"), true);
    await details.screenshot({ path: testInfo.outputPath(`gift-links-admin-${device}.png`) });
    await details.locator(".dialog-head button").click();

    await page.getByRole("button", { name: "Создать подарок", exact: true }).click();
    const creation = page.locator(".admin-gift-create-dialog");
    const tariff = creation.locator(".gift-create-plan .admin-select-trigger").first();
    await expect(tariff).toBeVisible();
    const initial = await tariff.innerText();
    await tariff.click();
    await expect(page.getByRole("option").first()).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(creation).toBeVisible();
    await expect(tariff).toHaveText(initial);
    await expect(creation.locator("select")).toHaveCount(0);
    const limits = creation.locator(".gift-create-limits .admin-select-trigger");
    await expect(limits).toHaveCount(3);
    await limits.first().click();
    await page.keyboard.press("End");
    await page.keyboard.press("Enter");
    await creation.locator('input[type="email"]').fill("friend@example.com");
    await noOverflow(creation.locator(".dialog-body-scroll > .scroll-area__viewport"), true);
    await creation.locator('button[type="submit"]').click();
    await expect(details.locator(".copy-link-field")).toHaveCount(2);
    await copyFullLink(page, webLink);
    await copyFullLink(page, telegramLink);
    await expect(details).toContainText("0.00");
    await expect(details).toContainText("friend@example.com");
    await noOverflow(details.locator(".dialog-body-scroll > .scroll-area__viewport"), true);
    await details.locator(".dialog-head button").click();
    await expect(rows).toHaveCount(25);
    const firstRow = await rows.first().innerText();
    await page.getByRole("button", { name: "Далее", exact: true }).click();
    await expect.poll(() => rows.first().innerText()).not.toBe(firstRow);
    await page.locator('.gifts-toolbar input[type="search"]').fill("missing-gift-ui-regression");
    await page.getByRole("button", { name: "Найти", exact: true }).click();
    await expect(page.getByText("Подарки не найдены", { exact: true })).toBeVisible();
    expect(errors).toEqual([]);
  });

  test(`shared copy field, payment provider and manual controls render on ${device}`, async ({
    page,
    context,
  }, testInfo) => {
    await page.setViewportSize(viewport);
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    // Keep the actual UI; seed the operation and both confirmation variants.
    await page.addInitScript(() => {
      type Props = {
        api: (path: string, options?: RequestInit) => Promise<Record<string, unknown>>;
      };
      type Bundle = { mount: (target: HTMLElement, props: Props) => unknown };
      let bundle: Bundle | undefined;
      Object.defineProperty(window, "SubscriptionWebAppAdmin", {
        configurable: true,
        get: () => bundle,
        set(value: Bundle) {
          const mount = value.mount;
          value.mount = (target, props) =>
            mount(target, {
              ...props,
              api: async (path, options) => {
                const result = await props.api(path, options);
                if (path.split("?")[0] === "/admin/payments" && Array.isArray(result.payments)) {
                  return {
                    ...result,
                    payments: result.payments.map((payment, index) =>
                      index ? payment : { ...payment, provider: "admin_gift", amount: 0 }
                    ),
                  };
                }
                if (/^\/admin\/payments\/\d+$/.test(path) && result.payment) {
                  return {
                    ...result,
                    payment: {
                      ...result.payment,
                      can_manual_finalize: true,
                      can_reverse: true,
                      manual_finalize_requires_promo_confirmation: true,
                      manual_finalize_requires_context_confirmation: true,
                      manual_finalize_warnings: ["active_subscription_end_changed"],
                      promo_code_id: 14,
                    },
                  };
                }
                return result;
              },
            });
          bundle = value;
        },
      });
    });
    await page.goto(adminUrl("payments"));
    await expect(page.locator(".admin-list-toolbar")).toBeVisible();
    const rows = page.locator(
      device === "desktop" ? ".admin-payments-table tbody tr" : ".admin-payment-mobile-card"
    );
    await expect(rows.first().locator(".admin-payment-provider-name")).toHaveText(
      "От администратора"
    );
    await expect(rows.first().locator(".admin-payment-provider-logo")).toHaveText("🎁");
    await alignedSearch(page);
    const summary = page.locator(".admin-list-toolbar-summary");
    const gap = await summary.evaluate((node) => {
      const label = node.querySelector("span")!.getBoundingClientRect();
      const count = node.querySelector("strong")!.getBoundingClientRect();
      return count.left - label.right;
    });
    expect(gap).toBeLessThanOrEqual(8);
    const search = page.locator('.admin-list-toolbar input[type="search"]');
    const paidSum = summary.locator(".payments-sum strong");
    await expect(paidSum).toContainText("₽");
    await search.fill("not-a-real-user@example.invalid");
    await search.press("Enter");
    await expect(summary.locator("strong").first()).toHaveText("0");
    await expect(paidSum).toHaveCount(0);
    await expect(rows).toHaveCount(0);
    await search.fill("");
    await search.press("Enter");
    await expect(rows.first()).toBeVisible();
    await expect(paidSum).toContainText("₽");
    await noOverflow(page.locator(".admin-list-toolbar"));
    await rows
      .first()
      .getByRole("button", { name: /Открыть.*плат/ })
      .click();
    const paymentDialog = page.locator(".admin-payment-dialog");
    await paymentDialog.getByRole("button", { name: "Провести платёж", exact: true }).click();
    const reason = paymentDialog.getByRole("textbox", { name: "Причина", exact: true });
    await expect(reason).toHaveClass(/textarea/);
    await expect(reason).toHaveAttribute("maxlength", "500");
    const confirm = paymentDialog.getByRole("button", { name: "Подтвердить", exact: true });
    const conflict = paymentDialog.getByRole("checkbox", { name: /Применить сохранённые условия/ });
    await expect(conflict).toHaveClass(/ui-checkbox/);
    await expect(confirm).toBeDisabled();
    await reason.fill("UI regression reason");
    await expect(confirm).toBeDisabled();
    await conflict.press("Space");
    await expect(conflict).toBeChecked();
    await expect(confirm).toBeDisabled();
    const contextConfirmation = paymentDialog.getByRole("checkbox", {
      name: /История проверена: эта покупка ещё не начислена/,
    });
    await expect(contextConfirmation).toHaveClass(/ui-checkbox/);
    await contextConfirmation.press("Space");
    await expect(contextConfirmation).toBeChecked();
    await expect(confirm).toBeEnabled();
    await noOverflow(paymentDialog);
    await paymentDialog.screenshot({
      path: testInfo.outputPath(`payment-confirmation-${device}.png`),
    });
    await paymentDialog.getByRole("button", { name: "Отмена", exact: true }).click();
    await paymentDialog.getByRole("button", { name: "Отменить платёж", exact: true }).click();
    const restore = paymentDialog.getByRole("checkbox", {
      name: "Вернуть это использование промокоду",
      exact: true,
    });
    await expect(restore).toHaveClass(/ui-checkbox/);
    await expect(restore).toBeChecked();
    await restore.press("Space");
    await expect(restore).not.toBeChecked();
    await reason.fill("UI regression reason");
    await expect(confirm).toBeEnabled();
    await noOverflow(paymentDialog);
    await paymentDialog.getByRole("button", { name: "Закрыть", exact: true }).last().click();
    await page.goto("/demo/runtime/app/?mock=checkout-addons&path=/invite&theme_preview=dark");
    const giftCard = page.locator(".gift-entry .gift-card").first();
    const giftWebLink = giftCard.locator(".copy-link-field").filter({
      has: page.getByRole("textbox", { name: "Ссылка для Web App", exact: true }),
    });
    const giftTelegramLink = giftCard.locator(".copy-link-field").filter({
      has: page.getByRole("textbox", { name: "Ссылка для Telegram", exact: true }),
    });
    await expect(giftCard.getByText("Ссылка для Web App", { exact: true })).toBeVisible();
    await expect(giftCard.getByText("Ссылка для Telegram", { exact: true })).toBeVisible();
    await expect(giftTelegramLink.locator("input")).toHaveValue(
      `https://t.me/minishop_demo_bot?start=gift_${"R".repeat(43)}`
    );
    await copyFullLink(page, giftWebLink);
    await copyFullLink(page, giftTelegramLink);
    await noOverflow(giftCard);
    await expect(
      page.locator(".gift-entry .gift-card").nth(1).locator(".copy-link-field")
    ).toHaveCount(0);
    await giftCard.screenshot({ path: testInfo.outputPath(`gift-links-webapp-${device}.png`) });
    const referralField = page.locator(".bonus-card .copy-link-field").first();
    await copyFullLink(page, referralField);
    await referralField.getByRole("button", { name: /QR/ }).click();
    await expect(page.locator(".link-qr-tile img")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator(".link-qr-tile")).toHaveCount(0);
  });
}
