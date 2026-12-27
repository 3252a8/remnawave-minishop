import { expect, test, type Page } from "@playwright/test";

/** Show the opened user's subscription as activated by a promo code. */
async function grantWithActivationCode(page: Page, code: string) {
  await page.addInitScript((activationCode: string) => {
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
                const body = JSON.parse(String(options?.body || "{}")) as Row;
                if (!body.period_days) {
                  return {
                    ok: true,
                    offline_payment: { payment_id: 1, amount: body.amount, days: 30 },
                  };
                }
              }
              const response = await props.api(path, options);
              const subscription = response.active_subscription as Row | undefined;
              if (/^\/admin\/users\/\d+$/.test(path.split("?")[0]) && subscription) {
                subscription.provider = state.__offlinePaid ? "offline" : "promo";
                subscription.promo_code = state.__offlinePaid ? null : activationCode;
                subscription.promo_code_id = state.__offlinePaid ? null : 17;
              }
              return response;
            },
          });
        bundle = value;
      },
    });
  }, code);
}

for (const width of [1440, 390]) {
  test(`subscription tab shows copyable activation code next to source at ${width}px`, async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await grantWithActivationCode(page, "WELCOME14");
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/users?users_filter=paid&theme_preview=dark");
    await page
      .locator(width < 720 ? ".admin-user-mobile-plan" : "tr[data-user-id]")
      .first()
      .click();

    const provider = page.locator(".admin-user-subscription-provider");
    await expect(provider).toContainText("Промокод");
    await expect(provider).toContainText("WELCOME14");
    await expect(provider).toContainText("Без оплаты");

    const codeButton = provider.locator('[data-copy-kind="promo-code"]');
    await expect(codeButton).toBeVisible();
    await expect(codeButton).toHaveAttribute("aria-label", "Скопировать WELCOME14");

    await page.getByRole("button", { name: "Отметить как оплаченную" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Промокод · WELCOME14");
    await dialog.getByRole("button", { name: "Отмена" }).click();
    await expect(dialog).toHaveCount(0);

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth
    );
    expect(overflow).toBeLessThanOrEqual(2);
    expect(errors).toEqual([]);
  });
}
