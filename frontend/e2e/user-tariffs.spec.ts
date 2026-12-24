import { expect, test, type Page } from "@playwright/test";
import type { ActiveTariff } from "../src/lib/admin/subscriptionPlans";

async function useTariffStats(page: Page, rows: ActiveTariff[]) {
  await page.addInitScript((rows) => {
    type Row = Record<string, unknown>;
    type Props = { api: (path: string, options?: RequestInit) => Promise<Row> };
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
              const response = await props.api(path, options);
              return path.split("?")[0] === "/admin/stats"
                ? { ...response, active_tariffs: rows }
                : response;
            },
          });
        bundle = value;
      },
    });
  }, rows);
}

const smallDistribution: ActiveTariff[] = [
  {
    kind: "tariff",
    tariff_key: "tnnl",
    tariff_names: { ru: "TNNL", en: "TNNL" },
    is_configured: true,
    is_enabled: true,
    active_users: 223,
  },
  ...(["trial", "unassigned"] as const).map((kind) => ({
    kind,
    tariff_key: null,
    tariff_names: {},
    is_configured: false,
    is_enabled: null,
    active_users: 0,
  })),
];

for (const width of [1440, 768, 390, 320]) {
  test(`small tariff distribution stays compact without disclosure at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    await useTariffStats(page, smallDistribution);
    await page.goto("/demo/runtime/admin/stats?theme_preview=dark");
    const card = page.locator(".admin-stats-tariffs");
    const rows = card
      .locator(".admin-tariff-distribution-row")
      .filter({ hasNot: page.locator('[data-stats-audience-segment="all"]') });
    await expect(rows).toHaveCount(3);
    await expect(card.locator(".admin-tariff-distribution-toggle")).toHaveCount(0);
    await expect(rows.first()).toContainText("223");
    await expect(rows.first()).toContainText("100");
    const boxes = await rows.evaluateAll((rows) =>
      rows.map((row) => {
        const { top, width, height } = row.getBoundingClientRect();
        return { top, width, height };
      })
    );
    expect(boxes.every((box) => box.height >= 44)).toBe(true);
    if (width >= 768) {
      expect(new Set(boxes.map((box) => box.top)).size).toBe(width === 768 ? 2 : 1);
      expect(boxes.every((box) => box.width < 400)).toBe(true);
    } else {
      // Two columns while a name and its count still fit beside the arrow.
      expect(new Set(boxes.map((box) => box.top)).size).toBe(width === 390 ? 2 : 3);
    }
    await card.screenshot({ path: testInfo.outputPath(`tariffs-${width}.png`) });
    await page.locator('[data-admin-tariff-filter="trial"]').click();
    await expect(page).toHaveURL(/users_tariff=trial/);
  });
}

for (const width of [1440, 390]) {
  test(`large tariff distribution wraps names and expands at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    const longName = "PlanWithAVeryLongUnbrokenName".repeat(3);
    await useTariffStats(
      page,
      Array.from({ length: 9 }, (_, index) => ({
        ...smallDistribution[0],
        tariff_key: `plan-${index}-${"long-key".repeat(8)}`,
        tariff_names: { en: index < 2 ? longName : `Plan ${index}` },
        active_users: 9 - index,
        is_enabled: index !== 0,
        is_configured: index !== 1,
      }))
    );
    await page.goto("/demo/runtime/admin/stats?theme_preview=light");
    const card = page.locator(".admin-stats-tariffs");
    const rows = card
      .locator(".admin-tariff-distribution-row")
      .filter({ hasNot: page.locator('[data-stats-audience-segment="all"]') });
    const toggle = card.locator(".admin-tariff-distribution-toggle");
    await expect(rows).toHaveCount(6);
    await expect(rows.first()).toContainText(longName);
    await expect(toggle).toContainText("+3");
    await toggle.click();
    await expect(rows).toHaveCount(9);
    await expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(await card.evaluate((card) => card.scrollWidth - card.clientWidth)).toBeLessThanOrEqual(
      2
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
    ).toBeLessThanOrEqual(2);
    await card.screenshot({ path: testInfo.outputPath(`tariffs-expanded-${width}.png`) });
    await toggle.click();
    await expect(rows).toHaveCount(6);
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
  });
}

for (const width of [1440, 390]) {
  test(`audience and banned counters open separate user lists at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    for (const filter of ["active", "banned"]) {
      await page.goto("/demo/runtime/admin/stats");
      const counter = page.locator(`[data-admin-user-filter="${filter}"]`);
      const card = page.locator(".admin-stats-audience-card").filter({ has: counter });
      await expect(card).toBeVisible();
      await expect(card).toContainText(
        filter === "active" ? "Пользователи без блокировки" : "Заблокированные"
      );
      if (filter === "banned") {
        const audienceGrid = card.locator("..");
        const bounds = await audienceGrid.boundingBox();
        expect(bounds).not.toBeNull();
        expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width + 1);
        await audienceGrid.screenshot({ path: testInfo.outputPath(`audience-${width}.png`) });
      }
      const count = await counter.innerText();
      await counter.click();
      await expect(page).toHaveURL(new RegExp(`users_filter=${filter}`));
      await expect(page.locator(".admin-list-toolbar-summary strong")).toHaveText(count);
    }
  });

  test(`tariff dashboard drilldown and trial filter persist at ${width}px`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/stats?theme_preview=dark");
    const row = page.locator('[data-admin-tariff-filter="tariff:standard"]');
    await expect(row).toBeVisible();
    const warning = page.locator(".admin-config-alerts");
    await expect(warning).toBeVisible();
    await expect
      .poll(() =>
        warning.evaluate((alert) => {
          const card = alert.parentElement?.querySelector(".admin-stats-audience-card");
          if (!alert.getClientRects().length || !card?.getClientRects().length) return -1;
          const alertBox = alert.getBoundingClientRect();
          return card.getBoundingClientRect().top - alertBox.bottom;
        })
      )
      .toBeGreaterThanOrEqual(15);
    const count = Number(
      await page
        .locator('[data-stats-audience-segment="tariff:standard"]')
        .locator(".admin-tariff-distribution-number strong")
        .textContent()
    );
    await row.click();
    await expect(page).toHaveURL(/users_filter=active_subscription/);
    await expect(page).toHaveURL(/users_tariff=tariff%3Astandard/);
    await expect(page.locator(".admin-list-toolbar-summary strong")).toHaveText(String(count));
    await page.reload();
    await expect(page.locator(".admin-list-toolbar-summary strong")).toHaveText(String(count));
    const tariffSelect = page.locator('.admin-select-trigger[aria-label="Тариф / триал"]');
    if (width < 720) await page.locator(".admin-users-filter-toggle").click();
    await tariffSelect.filter({ visible: true }).click();
    await page.getByRole("option", { name: "Триал", exact: true }).click();
    await expect(page).toHaveURL(/users_tariff=trial/);
    if (width < 720) {
      const dialog = page.locator(".admin-users-filter-dialog");
      await expect(dialog).toBeVisible();
      await dialog.getByRole("button", { name: "Готово", exact: true }).click();
    }
    const plans = page.locator(
      width < 720
        ? ".admin-users-mobile-list .admin-subscription-plan"
        : ".admin-users-cell-tariff .admin-subscription-plan"
    );
    await expect(plans.first()).toHaveText("Триал");
    await expect(page.locator(".admin-users-filter-chips")).toContainText("Триал");
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth
    );
    expect(overflow).toBeLessThanOrEqual(2);
    expect(errors).toEqual([]);
  });
}

for (const width of [1440, 390]) {
  test(`audience cards narrow the chart and keep the page still at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 1200 });
    await page.goto("/demo/runtime/admin/stats?theme_preview=dark");
    const chart = page.locator('[data-stats-chart="audience"]');
    const readout = chart.locator(".admin-chart-tooltip");
    const cards = page.locator(".admin-stats-tariffs");
    const card = (segment: string) => cards.locator(`[data-stats-audience-segment="${segment}"]`);
    const count = (segment: string) =>
      card(segment).locator(".admin-tariff-distribution-number strong").innerText();
    const reset = chart.locator("[data-stats-audience-reset]");

    await expect(readout).toContainText("Активные пользователи");
    await expect(reset).toHaveCount(0);
    const chartHeight = (await chart.boundingBox())!.height;

    await card("tariff:standard").click();
    await expect(card("tariff:standard")).toHaveAttribute("aria-pressed", "true");
    await expect(reset).toContainText("Стандарт");
    await expect(readout.locator("strong")).toHaveText(await count("tariff:standard"));
    await expect(readout).toContainText("Доля активных");
    await expect(cards).toContainText("восстановлена по платежам");
    expect((await chart.boundingBox())!.height).toBeCloseTo(chartHeight, 0);
    await expect(chart.locator("[data-chart-motion]")).toHaveAttribute("data-chart-motion", "idle");
    if (width === 390) {
      const gutter = await chart.evaluate(
        (el) => el.querySelector<HTMLElement>(".u-over")?.offsetLeft
      );
      expect(gutter).toBeLessThanOrEqual(44);
    }
    await page.locator(".admin-audience-overview").screenshot({
      path: testInfo.outputPath(`audience-tariff-${width}.png`),
    });

    // The last 7 days were recorded, not estimated.
    await chart.getByRole("tab", { name: "7 дн.", exact: true }).click();
    await expect(cards).not.toContainText("восстановлена по платежам");

    // An empty tariff still gets a chart.
    await card("no_tariff").click();
    await expect(readout.locator("strong")).toHaveText("0");

    // Trials stay chosen in the other view, tariffs do not.
    await card("trial").click();
    await cards.getByRole("tab", { name: "По типу", exact: true }).click();
    await expect(card("trial")).toHaveAttribute("aria-pressed", "true");
    await expect(reset).toContainText("Пробные");
    await card("paid").click();
    await expect(readout.locator("strong")).toHaveText(await count("paid"));
    await cards.getByRole("tab", { name: "По тарифам", exact: true }).click();
    await expect(reset).toHaveCount(0);
    await expect(readout).toContainText("Активные пользователи");

    await card("tariff:standard").click();
    await reset.click();
    await expect(card("tariff:standard")).toHaveAttribute("aria-pressed", "false");

    // "All" is chosen until a part is, and brings everyone back.
    await expect(card("all")).toHaveAttribute("aria-pressed", "true");
    await card("tariff:standard").click();
    await expect(card("all")).toHaveAttribute("aria-pressed", "false");
    await card("all").click();
    await expect(reset).toHaveCount(0);
    await expect(readout.locator("strong")).toHaveText(await count("all"));
    await card("all").click();
    await expect(card("all")).toHaveAttribute("aria-pressed", "true");

    // Every arrow opens the matching list.
    await cards.getByRole("tab", { name: "По типу", exact: true }).click();
    const paid = await count("paid");
    await cards.locator('[data-admin-tariff-filter="paid"]').click();
    await expect(page).toHaveURL(/users_filter=paid/);
    await expect(page.locator(".admin-list-toolbar-summary strong")).toHaveText(paid);
  });
}

for (const width of [1440, 390]) {
  test(`source cards narrow the chart and open users of that source at ${width}px`, async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.setViewportSize({ width, height: 1200 });
    await page.goto("/demo/runtime/admin/stats?theme_preview=dark");
    const chart = page.locator('[data-stats-chart="audience"]');
    const readout = chart.locator(".admin-chart-tooltip");
    const cards = page.locator(".admin-stats-tariffs");
    const card = (segment: string) => cards.locator(`[data-stats-audience-segment="${segment}"]`);
    const count = async (segment: string) =>
      Number(await card(segment).locator(".admin-tariff-distribution-number strong").innerText());
    const reset = chart.locator("[data-stats-audience-reset]");

    await card("trial").click();
    await cards.getByRole("tab", { name: "По источнику", exact: true }).click();
    // Trials are not a source: the chart goes back to everyone.
    await expect(reset).toHaveCount(0);
    const sources = ["self", "invited", "ad", "partner"];
    let attributed = 0;
    for (const source of sources) attributed += await count(`source:${source}`);
    expect(attributed).toBe(await count("all"));

    await card("source:invited").click();
    await expect(reset).toContainText("По приглашению");
    await expect(readout.locator("strong")).toHaveText(String(await count("source:invited")));
    await expect(readout).toContainText("Доля активных");
    await expect(cards).toContainText("восстановлены по нынешним приглашениям");

    const invited = await count("source:invited");
    await cards.locator('[data-admin-tariff-filter="source:invited"]').click();
    await expect(page).toHaveURL(/users_filter=active_subscription/);
    await expect(page).toHaveURL(/users_source=invited/);
    await expect(page.locator(".admin-list-toolbar-summary strong")).toHaveText(String(invited));
    await expect(page.locator(".admin-users-filter-chips")).toContainText("По приглашению");
    expect(errors).toEqual([]);
  });
}
