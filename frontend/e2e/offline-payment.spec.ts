import { expect, test, type Page } from "@playwright/test";

/** Show the opened user's subscription as granted by an administrator until a payment is recorded. */
async function grantWithoutPayment(page: Page) {
  await page.addInitScript(() => {
    type Row = Record<string, unknown>;
    type Props = { api: (path: string, options?: RequestInit) => Promise<Row> };
    type Bundle = { mount: (target: HTMLElement, props: Props) => unknown };
    const state = window as unknown as { __offlinePaid?: boolean };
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
              if (path.includes("/offline-payment")) {
                state.__offlinePaid = true;
                // The demo user really paid through a provider; the grant exists only here.
                const body = JSON.parse(String(options?.body || "{}")) as Row;
                if (!body.period_days) {
                  return {
                    ok: true,
                    offline_payment: { payment_id: 1, amount: body.amount, days: 365 },
                  };
                }
              }
              const response = await props.api(path, options);
              const subscription = response.active_subscription as Row | undefined;
              if (/^\/admin\/users\/\d+$/.test(path.split("?")[0]) && subscription)
                subscription.provider = state.__offlinePaid ? "offline" : "admin";
              return response;
            },
          });
        bundle = value;
      },
    });
  });
}

for (const width of [1440, 390]) {
  test(`a payment made outside the shop pays for a granted subscription at ${width}px`, async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await grantWithoutPayment(page);
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/users?users_filter=paid&theme_preview=dark");
    await page
      .locator(width < 720 ? ".admin-user-mobile-plan" : "tr[data-user-id]")
      .first()
      .click();
    const provider = page.locator(".admin-user-subscription-provider");
    await expect(provider).toContainText("Администратор");
    await expect(provider).toContainText("Без оплаты");

    await page.getByRole("button", { name: "Отметить как оплаченную" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Срок подписки не изменится");
    const submit = dialog.getByRole("button", { name: "Отметить как оплаченную" });
    await expect(submit).toBeDisabled();
    const amount = dialog.getByRole("spinbutton", { name: "Сумма, RUB" });
    await amount.fill("0.001");
    await expect(submit).toBeDisabled();
    await amount.fill("1500");
    await dialog.getByRole("button", { name: "Наличные", exact: true }).click();
    await expect(dialog.getByRole("button", { name: "Наличные", exact: true })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    await submit.click();
    await expect(dialog).toHaveCount(0);
    await expect(page.getByText("Подписка отмечена как оплаченная")).toBeVisible();
    await expect(provider).toContainText("Вне магазина");
    await expect(provider).not.toContainText("Без оплаты");

    await page.getByRole("button", { name: "Принять оплату" }).click();
    await expect(dialog).toContainText("Подписка продлится до");
    await expect(dialog).toContainText("Бонусы реферальной программы");
    await dialog.getByRole("button", { name: "Принять оплату" }).click();
    await expect(page.getByText("Оплата записана, подписка продлена")).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth
    );
    expect(overflow).toBeLessThanOrEqual(2);
    expect(errors).toEqual([]);
  });
}
