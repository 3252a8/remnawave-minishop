import { expect, test, type Locator, type Page } from "@playwright/test";

// What a checkout template must never hide or change: what is being paid for,
// why something is locked, and the store's own settings. Special customers and
// tariffs come from `?checkout_case=` (src/lib/webapp/previewMock/checkoutCases.ts).

const PHONE = { width: 390, height: 844 };
const TEMPLATES = ["steps", "compact", "showcase"] as const;
const BARE = ["header", "tariffs", "periods", "methods", "summary"].map((type) => ({ type }));

test.beforeEach(async ({ page }) => {
  await page.setViewportSize(PHONE);
});

const patch = (layout: Record<string, unknown>) => encodeURIComponent(JSON.stringify(layout));

async function openCheckout(
  page: Page,
  mock: string,
  layout: string,
  cases = "",
  action = "open-payment"
): Promise<Locator> {
  const query = `mock=${mock}&checkout_layout=${layout}${cases ? `&checkout_case=${cases}` : ""}`;
  await page.goto(`/demo/runtime/home?${query}`);
  await page.locator(`[data-webapp-action="${action}"]:visible`).first().click();
  const window = page.getByRole("dialog");
  await expect(window).toBeVisible();
  return window;
}

const block = (window: Locator, type: string) =>
  window.locator(`.checkout-block[data-block="${type}"]`);
const payAmount = (window: Locator) =>
  window.locator(".payment-submit-button number-flow-svelte").first();
async function toPayment(window: Locator) {
  const next = window.getByRole("button", { name: "Далее" });
  while (await next.isVisible()) {
    await next.click();
    await expect(window.locator(".co-progress")).toBeVisible();
  }
}

test.describe("money", () => {
  for (const layout of ["classic", ...TEMPLATES]) {
    test(`${layout}: renewing extra devices can be declined with a single period`, async ({
      page,
    }) => {
      const window = await openCheckout(
        page,
        "checkout-tariffs-one",
        layout,
        "hwid-renewal,renewing"
      );
      const option = window.locator(".hwid-renewal-option");
      await expect(option).toHaveCount(1);
      await expect(payAmount(window)).toHaveAttribute("aria-label", /^240/);
      await option.getByRole("checkbox").click();
      await expect(payAmount(window)).toHaveAttribute("aria-label", /^120/);
    });
  }

  for (const layout of TEMPLATES) {
    test(`${layout}: a paid premium limit is shown and can be lowered`, async ({ page }) => {
      const window = await openCheckout(page, "checkout-tariffs-renewal", layout, "paid-limit");
      const addons = block(window, "addons");
      // The store's own name of premium traffic, not the built-in one.
      await expect(addons).toContainText("LTE");
      await expect(addons).toContainText("90 ₽");
      if (layout === "steps") return;
      const before = await payPrice(window);
      await addons.getByRole("button", { name: "Меньше" }).click();
      await expect.poll(() => payPrice(window)).toBe(before - 90);
    });
  }

  test("a charged limit shows although the template has no add-on block", async ({ page }) => {
    for (const based_on of TEMPLATES) {
      const layout = patch({ based_on, blocks: BARE });
      const window = await openCheckout(page, "checkout-tariffs-renewal", layout, "paid-limit");
      await expect(block(window, "addons")).toContainText("90 ₽");
      const free = await openCheckout(page, "checkout-tariffs-renewal", layout);
      await expect(block(free, "addons")).toHaveCount(0);
    }
  });

  test("an applied promo code shows whatever the template says", async ({ page }) => {
    const hidden = [...BARE.slice(0, 3), { type: "promo", view: "hidden" }, ...BARE.slice(3)];
    for (const blocks of [BARE, hidden]) {
      const layout = patch({ based_on: "compact", blocks });
      const window = await openCheckout(page, "checkout-tariffs", layout, "suggested-promo");
      const promo = block(window, "promo");
      await expect(promo.getByRole("textbox")).toHaveValue("DEMO20");
      // Clearing the code keeps the field: the customer may have another one.
      await promo.getByRole("button").first().click();
      await expect(promo.getByRole("textbox")).toHaveValue("");
      const without = await openCheckout(page, "checkout-tariffs", layout);
      await expect(block(without, "methods")).toBeVisible();
      await expect(without.getByRole("textbox")).toHaveCount(0);
    }
  });

  test("traffic packages are gigabytes, not months", async ({ page }) => {
    for (const layout of TEMPLATES) {
      const window = await openCheckout(page, "checkout-tariffs", layout, "traffic");
      const tariff = window.getByRole("radio", { name: /Пакеты/ });
      if (layout === "showcase") {
        // The first card of the carousel stands behind the chosen one.
        await window.locator('.co-carousel-card[aria-checked="true"]').focus();
        await page.keyboard.press("Home");
      } else {
        await tariff.click();
      }
      await expect(tariff).toHaveAttribute("aria-checked", "true");
      if (layout !== "compact") {
        await expect(block(window, "tariffs")).toContainText(/от 3 ₽ за ГБ/);
      }
      if (layout === "steps") {
        await window.getByRole("button", { name: "Далее" }).click();
        await expect(window.locator(".co-subtitle")).toContainText("Пакет");
      }
      const periods = block(window, "periods");
      await expect(periods.getByRole("radio").first()).toContainText(/50\s*ГБ/);
      await expect(periods).not.toContainText(/мес\.|месяц|\d\s*(год|лет)/);
      // Gigabytes have no end date.
      await expect(window).not.toContainText(/действ/i);
    }
  });

  test("a tariff sold only for Stars is never free", async ({ page }) => {
    const window = await openCheckout(page, "checkout-tariffs", "steps", "stars-only");
    const base = window.locator(".co-tariff-row", { hasText: "Базовый" });
    await expect(base).toContainText("⭐");
    await expect(base).not.toContainText("0 ₽");
    await base.click();
    await expect(window).not.toContainText(/бесплатн/i);
  });
});

test.describe("settings", () => {
  const storeSettings = (page: Page, values: Record<string, unknown>) =>
    page.addInitScript(
      (entries) =>
        sessionStorage.setItem("minishop-demo-settings-changes", JSON.stringify(entries)),
      Object.entries(values).map(([key, value]) => [key, { value, deleted: false }])
    );
  const animated = (window: Locator) =>
    payAmount(window).evaluate((node) => (node as unknown as { animated: boolean }).animated);

  test("digits roll by the template's own choice, the store setting is classic's", async ({
    page,
  }) => {
    await storeSettings(page, { WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED: false });
    expect(await animated(await openCheckout(page, "checkout-tariffs-renewal", "classic"))).toBe(
      false
    );
    expect(await animated(await openCheckout(page, "checkout-tariffs", "compact"))).toBe(true);
    for (const still of [
      patch({ based_on: "compact", motion: "none" }),
      patch({ based_on: "compact", animate_values: false }),
    ]) {
      expect(await animated(await openCheckout(page, "checkout-tariffs", still))).toBe(false);
      expect(
        await animated(await openCheckout(page, "user-balance", still, "", "open-balance-topup"))
      ).toBe(false);
    }
  });

  test("the add-on sliders open by the template's own option", async ({ page }) => {
    await storeSettings(page, { WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT: true });
    const card = (window: Locator) => window.locator(".checkout-tariff-card");
    const blocks = (expanded: boolean) => [
      ...BARE.slice(0, 3),
      { type: "addons", view: "sliders", expanded },
      ...BARE.slice(3),
    ];
    for (const expanded of [false, true]) {
      const layout = patch({ based_on: "compact", blocks: blocks(expanded) });
      const window = await openCheckout(page, "checkout-tariffs-renewal", layout, "paid-limit");
      await expect(card(window)).toHaveClass(expanded ? /is-editing/ : /^(?!.*is-editing)/);
    }
  });

  test("the last paid tariff and period are selected, a new customer gets the first", async ({
    page,
  }) => {
    const window = await openCheckout(page, "checkout-tariffs", "steps", "last-paid");
    await expect(window.locator('.co-tariff-row[aria-checked="true"]')).toContainText("Премиум");
    await window.getByRole("button", { name: "Далее" }).click();
    await expect(window.locator('.co-period-row[aria-checked="true"]')).toContainText("6 месяцев");

    await openCheckout(page, "checkout-tariffs", "steps");
    await window.getByRole("button", { name: "Далее" }).click();
    await expect(window.locator(".co-period-row").first()).toHaveAttribute("aria-checked", "true");
  });

  for (const layout of TEMPLATES.filter((key) => key !== "steps")) {
    test(`${layout}: a tariff without add-ons leaves no empty block behind`, async ({ page }) => {
      // "Standard" sells more premium traffic, "Premium" has nothing to add.
      const window = await openCheckout(page, "checkout-tariffs", layout, "paid-limit");
      await window.getByRole("radio", { name: /Стандарт/ }).click();
      await expect(block(window, "addons")).toHaveCount(1);
      await window.getByRole("radio", { name: /Премиум/ }).click();
      await expect(block(window, "addons")).toHaveCount(0);
      await expect(block(window, "periods")).toHaveCount(1);
      await expect(window.getByText("Добавить к тарифу")).toHaveCount(0);
    });
  }

  test("a trial customer gets the purchase screen and an honest end date", async ({ page }) => {
    const window = await openCheckout(page, "checkout-tariffs", "showcase", "trial");
    await expect(page.locator('.checkout[data-scenario="first_purchase"]')).toBeVisible();
    await expect(window.locator(".co-carousel-card")).toHaveCount(4);
    await block(window, "periods").getByRole("radio").first().click();
    // The store drops the trial's five days: 30 days from today, not 35.
    const end = new Date(Date.now() + 30 * 86_400_000);
    const pad = (value: number) => String(value).padStart(2, "0");
    const text = `${pad(end.getUTCDate())}.${pad(end.getUTCMonth() + 1)}.${end.getUTCFullYear()}`;
    await expect(window.locator(".co-bar-copy")).toContainText(text);
  });

  test("an add-on purchase does not inherit purchase's longest period", async ({ page }) => {
    const layout = patch({ based_on: "compact", preselect: "longest" });
    await page.goto(`/demo/runtime/devices?mock=devices&checkout_layout=${layout}`);
    await page.locator('[data-webapp-action="open-device-topup"]:visible').first().click();
    await expect(page.locator(".co-addon-packages .co-stepper-value")).toHaveText("+1");
  });
});

test.describe("information", () => {
  test("a locked payment method says why", async ({ page }) => {
    const reason = /Минимальная сумма.*5\D?000/;
    const window = await openCheckout(page, "checkout-tariffs", "compact", "locked-method");
    await block(window, "methods").locator(".co-row-button").click();
    await expect(
      block(window, "methods").locator(".co-method-row", { hasText: "CloudPayments" })
    ).toContainText(reason);
  });

  test("tariffs are described in lists, cards and under the tabs", async ({ page }) => {
    for (const layout of TEMPLATES) {
      const window = await openCheckout(page, "checkout-tariffs", layout);
      await expect(block(window, "tariffs")).toContainText("Все обычные локации");
    }
  });

  test("a single period is named in every template", async ({ page }) => {
    for (const layout of TEMPLATES) {
      const window = await openCheckout(page, "checkout-tariffs-one", layout);
      await expect(window.locator(".co-body")).toContainText("1 месяц");
      await expect(block(window, "periods").getByRole("radio")).toHaveCount(0);
    }
  });

  test("limits follow the sliders and are not repeated by them", async ({ page }) => {
    const window = await openCheckout(page, "checkout-tariffs-renewal", "steps", "paid-limit");
    await expect(window.locator(".checkout-tariff-summary-static")).toHaveCount(0);
    // The renewed tariff names them, the paid one too, although its card shows no premium traffic.
    await expect(block(window, "limits")).toHaveCount(0);
    await expect(window.locator(".co-current-facts .is-grown")).toHaveText(/^LTE.*100\sГБ$/);

    const own = patch({
      based_on: "steps",
      blocks: [
        { type: "header" },
        { type: "tariffs", current: "none" },
        { type: "limits", view: "list" },
        { type: "periods" },
        { type: "addons", view: "sliders" },
        { type: "methods" },
        { type: "summary", view: "bar" },
      ],
    });
    const plain = await openCheckout(page, "checkout-tariffs-renewal", own, "paid-limit");
    await expect(plain.locator(".checkout-tariff-summary-static")).toHaveCount(0);
    await expect(block(plain, "limits")).toContainText("LTE");
    await expect(
      block(plain, "limits").locator("number-flow-svelte[aria-label^='100']")
    ).toHaveCount(1);
  });

  test("a method that sells no add-ons says so next to the stepper", async ({ page }) => {
    const window = await openCheckout(page, "checkout-tariffs-renewal", "compact", "paid-limit");
    const addons = block(window, "addons");
    await block(window, "methods").locator(".co-row-button").click();
    await block(window, "methods").locator(".co-method-row", { hasText: "СБП" }).click();
    await expect(addons.locator(".checkout-addon-unavailable")).toBeVisible();
  });

  test("with Stars chosen the add-ons are priced in Stars", async ({ page }) => {
    // The editor preview offers Stars; a browser outside Telegram locks them.
    await page.goto("/demo/runtime/app/?checkout_preview=compact&scenario=first_purchase");
    const preview = page.locator(".checkout-layout-preview");
    await expect(block(preview, "addons")).toContainText("60 ₽");
    await block(preview, "methods").locator(".co-row-button").click();
    await block(preview, "methods").locator(".co-method-row", { hasText: "Stars" }).click();
    await expect(block(preview, "addons")).toContainText("38 ⭐");
    await expect(block(preview, "addons")).not.toContainText("₽");
  });

  test("a tariff without a way to change to it says so", async ({ page }) => {
    for (const layout of TEMPLATES) {
      const window = await openCheckout(
        page,
        "checkout-tariffs-renewal",
        layout,
        "no-change-actions",
        "open-tariff-change"
      );
      await window.getByRole("radio", { name: /Базовый/ }).click();
      if (layout === "steps") await window.getByRole("button", { name: "Далее" }).click();
      await expect(window.locator(".empty-card, .empty")).toHaveCount(1);
    }
  });

  test("a block caption replaces the built-in one", async ({ page }) => {
    const layout = patch({
      based_on: "compact",
      blocks: [
        ...BARE.slice(0, 3),
        { type: "methods", view: "list", label: { ru: "Чем платить" } },
        { type: "summary" },
      ],
    });
    const window = await openCheckout(page, "checkout-tariffs", layout);
    await expect(block(window, "methods").locator(".checkout-block-caption")).toHaveText([
      "Чем платить",
    ]);
  });

  test("the confirmation of a tariff change keeps its screen's look", async ({ page }) => {
    const window = await openCheckout(
      page,
      "checkout-tariffs-renewal",
      "compact",
      "",
      "open-tariff-change"
    );
    await window.locator(".payment-submit-button").click();
    const confirm = page.locator(".webapp-tariff-change-confirm-dialog");
    await expect(confirm).toHaveAttribute("data-density", "regular");
    await expect(confirm).toHaveAttribute("data-haptics", "light");
  });
});

async function payPrice(window: Locator): Promise<number> {
  const label = (await payAmount(window).getAttribute("aria-label")) || "";
  return Number(label.replace(/[^\d,.]/g, "").replace(",", "."));
}
