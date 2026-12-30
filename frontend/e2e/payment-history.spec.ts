import { expect, test, type Page } from "@playwright/test";
import { demoTransactionId } from "../src/lib/webapp/demoIdentities";

async function expectCurrentPage(page: Page, number: number) {
  const pages = page.locator(".webapp-pagination .admin-pagination-page");
  await expect(page.locator(".webapp-pagination [aria-current='page']")).toHaveText(String(number));
  await expect(page.locator(".webapp-pagination [aria-current='page']")).toHaveCount(1);
  const colors = await pages.evaluateAll((buttons) =>
    buttons.map((button) => ({
      active: button.getAttribute("aria-current") === "page",
      background: getComputedStyle(button).backgroundColor,
    }))
  );
  const selectedColor = colors.find((button) => button.active)?.background;
  expect(selectedColor).toBeDefined();
  expect(colors.filter((button) => !button.active).length).toBeGreaterThan(0);
  for (const button of colors.filter((button) => !button.active)) {
    expect(button.background).not.toBe(selectedColor);
  }
}

for (const width of [1440, 390]) {
  test.describe(`payment history at ${width}px`, () => {
    test.use({ hasTouch: width <= 720 });
    test(`payment history opens from settings and paginates at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto("/demo/runtime/settings?theme_preview=dark");
      await expect(page.locator(".settings-row-payments svg").first()).toHaveClass(
        /lucide-credit-card-check/
      );
      await expect(page.locator(".settings-links-block .settings-divider")).toHaveCount(0);
      await page.locator(".settings-row-payments").click();
      await expect(page).toHaveURL(/\/settings\/payments/);
      await expect(
        page.getByRole("heading", { name: "История платежей", exact: true })
      ).toBeVisible();
      const rows = page.locator("[data-payment-history-id]");
      await expect(rows).toHaveCount(10);
      await expectCurrentPage(page, 1);
      const firstRow = rows.first();
      const transactionId = demoTransactionId(
        Number(await firstRow.getAttribute("data-payment-history-id"))
      );
      const copy = firstRow.locator('[data-copy-kind="payment-id"]');
      await expect(copy).toHaveText(transactionId);
      await expect(copy.locator("svg")).toBeInViewport();
      if (width <= 720) {
        for (const selector of [".webapp-table-wrap", ".ph-row", ".ph-id button span"]) {
          expect(
            await page
              .locator(selector)
              .evaluateAll((nodes) =>
                nodes.every((node) => node.scrollWidth <= node.clientWidth + 1)
              )
          ).toBe(true);
        }
      }
      await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
      await copy.click();
      expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(transactionId);
      const paginationHeights = await page
        .locator(".webapp-pagination input, .webapp-pagination button")
        .evaluateAll((nodes) =>
          nodes
            .filter((node) => node.getClientRects().length)
            .map((node) => node.getBoundingClientRect().height)
        );
      expect(paginationHeights.length).toBeGreaterThan(2);
      expect(Math.max(...paginationHeights) - Math.min(...paginationHeights)).toBeLessThanOrEqual(
        1
      );
      const processingStatus = page.getByRole("button", {
        name: "Обрабатывается провайдером",
        exact: true,
      });
      const processingHint = "Провайдер проверяет платёж. Подтверждение оплаты ещё не получено.";
      await expect(processingStatus).toBeVisible();
      await expect(page.getByRole("tooltip")).toHaveCount(0);
      await expect(page.getByText(processingHint, { exact: true })).toBeHidden();
      if (width > 720) {
        await processingStatus.hover();
        await expect(page.getByRole("tooltip")).toHaveText(processingHint);
        await page.keyboard.press("Escape");
        await expect(page.getByRole("tooltip")).toHaveCount(0);
      }
      if (width > 720) await processingStatus.click();
      else await processingStatus.tap();
      await expect(page.getByRole("tooltip")).toHaveText(processingHint);
      await page.keyboard.press("Escape");
      await expect(page.getByRole("tooltip")).toHaveCount(0);
      const creditingStatus = page.getByRole("button", { name: "Начисляем покупку", exact: true });
      await creditingStatus.focus();
      await expect(page.getByRole("tooltip")).toHaveText(
        "Оплата подтверждена. Покупка ещё начисляется на ваш аккаунт."
      );
      await page.keyboard.press("Escape");
      await expect(page.getByRole("tooltip")).toHaveCount(0);
      await creditingStatus.press("Enter");
      await expect(page.getByRole("tooltip")).toHaveText(
        "Оплата подтверждена. Покупка ещё начисляется на ваш аккаунт."
      );
      await page.keyboard.press("Escape");
      await expect(page.getByRole("tooltip")).toHaveCount(0);
      const awaitingStatus = page.getByRole("link", { name: "Ожидает оплаты", exact: true });
      const checkoutUrl = "https://example.com/checkout/mock-payment-history";
      await expect(awaitingStatus).toHaveAttribute("href", checkoutUrl);
      await expect(awaitingStatus).toHaveAttribute("target", "_blank");
      await expect(awaitingStatus).toHaveAttribute("rel", "noopener noreferrer");
      await expect(
        page.locator("[data-payment-history-id] a.payment-history-status-trigger")
      ).toHaveCount(1);
      await awaitingStatus.focus();
      await expect(page.getByRole("tooltip")).toHaveText(
        "Если вы уже оплатили, ожидаем подтверждения провайдера. После подтверждения покупка будет начислена автоматически."
      );
      await page
        .context()
        .route(checkoutUrl, (route) =>
          route.fulfill({ contentType: "text/plain", body: "Mock checkout" })
        );
      const [checkoutPage] = await Promise.all([
        page.waitForEvent("popup"),
        width > 720 ? awaitingStatus.click() : awaitingStatus.tap(),
      ]);
      await expect(checkoutPage).toHaveURL(checkoutUrl);
      await checkoutPage.close();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("tooltip")).toHaveCount(0);
      const firstId = await rows.first().getAttribute("data-payment-history-id");
      await page.getByRole("button", { name: "Далее", exact: true }).click();
      await expect(rows.first()).not.toHaveAttribute("data-payment-history-id", firstId!);
      await expect(rows).toHaveCount(3);
      await expectCurrentPage(page, 2);
      await expect(rows.first()).toBeInViewport();
      // Desktop marks the section in the sidebar, so the back link only shows on phones.
      if (width >= 1024) {
        await expect(page.locator(".screen-back-link")).toBeHidden();
        await page
          .locator(".bottom-nav")
          .getByRole("button", { name: "Настройки", exact: true })
          .click();
      } else {
        await page.locator(".screen-back-link").click();
      }
      await expect(page.locator(".settings-row-payments")).toBeVisible();
      const sidebar = page.locator(
        ".rail-settings-subnav [data-webapp-action='open-payment-history']"
      );
      if (width > 720) {
        await expect(sidebar).toBeVisible();
        await expect(sidebar.locator("svg")).toHaveClass(/lucide-credit-card-check/);
        await sidebar.click();
        await expect(
          page.getByRole("heading", { name: "История платежей", exact: true })
        ).toBeVisible();
      } else {
        await expect(sidebar).toBeHidden();
      }
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      ).toBeLessThanOrEqual(2);
      expect(errors).toEqual([]);
    });

    test(`payment history empty and failed states at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(
        "/demo/runtime/app/?startapp=payment-history&mock=payment-history-empty&theme_preview=dark"
      );
      await expect(page).toHaveURL(/\/settings\/payments(?:\?|$)/);
      await expect(page.getByRole("heading", { name: "Платежей пока нет" })).toBeVisible();
      await expect(page.locator("[data-payment-history-id]")).toHaveCount(0);
      await page.goto(
        "/demo/runtime/settings/payments?mock=payment-history-error&theme_preview=dark"
      );
      await expect(page.getByRole("alert")).toHaveText(
        "Не удалось загрузить историю платежей. Попробуйте ещё раз."
      );
      await page.getByRole("button", { name: "Повторить", exact: true }).click();
      await expect(page.getByRole("alert")).toBeVisible();
      await expect(page.locator("[data-payment-history-id]")).toHaveCount(0);
    });
  });
}

for (const width of [1440, 390]) {
  for (const language of ["ru", "en"] as const) {
    test(`payment history localizes top-ups and retains failed payments at ${width}px in ${language}`, async ({
      page,
    }, testInfo) => {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((lang) => {
        localStorage.setItem("rw_minishop_demo_language", lang);
      }, language);
      await page.goto("/demo/runtime/settings/payments?theme_preview=dark");
      await expect(
        page.getByText(language === "ru" ? "Пополнение баланса" : "Balance top-up", { exact: true })
      ).toBeVisible();
      const failed = page.locator("[data-payment-history-id]").filter({
        has: page.getByRole("button", {
          name: language === "ru" ? "Платёж не завершён" : "Payment incomplete",
          exact: true,
        }),
      });
      await expect(failed).toHaveCount(1);
      await expectCurrentPage(page, 1);
      await page.screenshot({
        path: testInfo.outputPath(`payment-history-${width}-${language}.png`),
      });
    });
  }
}

for (const width of [1280, 390])
  test(`the add-ons stand under the purchase and the discount under the sum at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(() => {
      const payment = (id: number, more: object) => ({
        payment_id: 430000 + id,
        transaction_id: String(id).padStart(64, "a"),
        amount: 190,
        currency: "RUB",
        provider: "wata",
        history_state: "completed",
        status: "succeeded",
        created_at: "2026-11-08T11:24:00Z",
        ...more,
      });
      const device = { kind: "hwid_devices", amount: 2, unit: "device", mode: "topup" };
      const payments = [
        payment(1, {
          description: "Standard · 1 month",
          purchases: [device],
          checkout_discount_amount: 90,
        }),
        payment(2, { purchases: [device] }),
        payment(3, { traffic_regular_gb: 50 }),
        payment(4, {}),
        payment(5, {
          amount: 1234567.89,
          checkout_discount_amount: 123456.78,
          sale_mode: "hwid_devices@standard",
          description: "Дополнительные HWID устройства +2",
          purchases: [device],
        }),
      ];
      sessionStorage.setItem("minishop-bot-demo-payment-history", JSON.stringify(payments));
    });
    await page.goto(
      "/demo/runtime/settings/payments?mock=payment-history-empty&bot_demo_history=1&theme_preview=dark"
    );
    const rows = page.locator("[data-payment-history-id]");
    await expect(rows).toHaveCount(5);
    const row = (id: number) => page.locator(`[data-payment-history-id="${430000 + id}"]`);
    const purchase = (id: number) => row(id).locator(".ph-description");
    await expect(purchase(1)).toHaveText(/^\s*Standard · 1 month\s*Устройства · \+2\s*$/);
    await expect(row(1).locator(".ph-amount")).toHaveText(/190.₽\s*Скидка: −90.₽/);
    await expect(purchase(2)).toHaveText("Устройства · +2");
    // The package is named once, by its words.
    await expect(purchase(3)).toHaveText("Пакет трафика 50 ГБ (обычный)");
    await expect(purchase(5)).toHaveText("Дополнительные HWID устройства +2");
    await expect(page.locator(".ph-discount")).toHaveCount(2);
    await expect(row(5).locator(".ph-discount")).toHaveText("Скидка: −123 456.78 ₽");
    for (const selector of [".ph-amount", ".ph-discount", ".ph-status"]) {
      expect(
        await row(5)
          .locator(selector)
          .evaluate((cell) => cell.scrollWidth - cell.clientWidth)
      ).toBeLessThanOrEqual(1);
    }
    const top = async (id: number, cell: string) => (await row(id).locator(cell).boundingBox())!.y;
    if (width > 720) {
      await expect(page.locator(".payment-history-result th")).toHaveText([
        "№ платежа",
        "Покупка",
        "Сумма",
        "Провайдер",
        "Статус",
        "Дата",
      ]);
      await expect(purchase(4)).toHaveText("—");
    } else {
      // A card starts with the purchase and ends with the number the support asks for.
      expect(await top(1, ".ph-description")).toBeLessThan(await top(1, ".ph-amount"));
      expect(await top(1, ".ph-id")).toBeGreaterThan(await top(1, ".ph-date"));
      await expect(purchase(4)).toBeHidden();
    }
  });

test("long payment history keeps navigation together with admin styles loaded", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const payments = Array.from({ length: 88 }, (_, i) => ({
      payment_id: 420000 + i,
      transaction_id: String(i).padStart(64, "0"),
      amount: 190,
      currency: "RUB",
      provider: "wata",
      history_state: "failed",
      status: "failed",
      created_at: "2026-11-08T11:24:00Z",
    }));
    sessionStorage.setItem("minishop-bot-demo-payment-history", JSON.stringify(payments));
  });
  await page.goto(
    "/demo/runtime/settings/payments?mock=payment-history-empty&bot_demo_history=1&theme_preview=dark"
  );
  await page.addStyleTag({ url: "/demo/runtime/subscription_webapp_admin.css" });
  const pagination = page.locator(".webapp-pagination");
  await expect(pagination).toContainText("Страница 1 из 9");
  for (const [width, target] of [
    [320, 5],
    [390, 9],
    [780, 1],
    [1440, 5],
  ] as const) {
    await page.setViewportSize({ width, height: 840 });
    await pagination.locator("input").fill(String(target));
    await pagination.locator(".admin-pagination-jump-button").click();
    await expectCurrentPage(page, target);
    await expect(page.locator("[data-payment-history-id]").first()).toBeInViewport();
    const nav = pagination.locator(".admin-pagination-buttons");
    const tops = await nav
      .locator("button:visible")
      .evaluateAll((buttons) => buttons.map((button) => button.getBoundingClientRect().top));
    expect(tops.length).toBeGreaterThanOrEqual(3);
    expect(Math.max(...tops) - Math.min(...tops)).toBeLessThanOrEqual(1);
    for (const element of [pagination, nav, page.locator(".webapp-table-wrap")]) {
      expect(
        await element.evaluate((node) => node.scrollWidth - node.clientWidth)
      ).toBeLessThanOrEqual(1);
    }
  }
});

for (const width of [1440, 780, 390]) {
  test.describe(`payment history geometry at ${width}px`, () => {
    test(`payment history keeps list geometry during updates at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript(() => {
        const browser: Window = window;
        const setTimeout = browser.setTimeout.bind(browser);
        browser.setTimeout = (handler, timeout, ...args) =>
          setTimeout(handler, timeout === 120 ? 800 : timeout, ...args);
      });
      await page.goto("/demo/runtime/settings/payments?theme_preview=dark");
      const list = page.locator(".payment-history-list");
      const rows = page.locator("[data-payment-history-id]");
      await expect(list).toHaveAttribute("aria-busy", "false");
      await expect(rows).toHaveCount(10);
      const geometry = () =>
        list.evaluate((element: HTMLElement) => ({
          top: element.offsetTop,
          height: element.getBoundingClientRect().height,
        }));
      const initial = await geometry();
      const expectStableList = async () => {
        const current = await geometry();
        expect(Math.abs(current.top - initial.top)).toBeLessThanOrEqual(1);
        expect(Math.abs(current.height - initial.height)).toBeLessThanOrEqual(1);
      };
      const expectLoading = async () => {
        await expect(list).toHaveAttribute("aria-busy", "true");
        await expect(list.getByRole("status")).toHaveText("Загрузка...");
        await expect(list.locator(".payment-history-skeleton .ui-skeleton").first()).toBeVisible();
        await expect(rows.first()).toBeHidden();
        await expectStableList();
      };

      await page.getByRole("button", { name: "Далее", exact: true }).click();
      await expectLoading();
      await list.scrollIntoViewIfNeeded();
      const loadingShot = test.info().outputPath(`payment-history-loading-${width}.png`);
      await page.screenshot({ path: loadingShot });
      await test.info().attach(`payment-history-loading-${width}`, {
        path: loadingShot,
        contentType: "image/png",
      });
      await expect(list).toHaveAttribute("aria-busy", "false");
      await expect(rows).toHaveCount(3);
      await expectStableList();

      const refresh = page
        .locator(".payment-history-heading")
        .getByRole("button", { name: "Обновить", exact: true });
      await page.evaluate(() => {
        const url = new URL(location.href);
        url.searchParams.set("mock", "payment-history-empty");
        history.replaceState(history.state, "", url);
      });
      await refresh.click();
      await expectLoading();
      await expect(page.getByRole("heading", { name: "Платежей пока нет" })).toBeVisible();
      await expect(rows).toHaveCount(0);
      await expectStableList();
      const emptyShot = test.info().outputPath(`payment-history-empty-${width}.png`);
      await page.screenshot({ path: emptyShot });
      await test.info().attach(`payment-history-empty-${width}`, {
        path: emptyShot,
        contentType: "image/png",
      });
      await refresh.click();
      await expect(list).toHaveAttribute("aria-busy", "true");
      await expect(page.getByRole("heading", { name: "Платежей пока нет" })).toBeHidden();
      await expectStableList();
      await expect(list).toHaveAttribute("aria-busy", "false");
      await expectStableList();

      await page.evaluate(() => {
        const url = new URL(location.href);
        url.searchParams.set("mock", "payment-history-error");
        history.replaceState(history.state, "", url);
      });
      await refresh.click();
      await expect(list).toHaveAttribute("aria-busy", "false");
      await expect(list.getByRole("alert")).toBeVisible();
      await expectStableList();
      await page.getByRole("button", { name: "Повторить", exact: true }).click();
      await expect(list).toHaveAttribute("aria-busy", "true");
      await expectStableList();
      await expect(list).toHaveAttribute("aria-busy", "false");
      await expect(list.getByRole("alert")).toBeVisible();
      await expectStableList();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      ).toBeLessThanOrEqual(2);
    });
  });
}
