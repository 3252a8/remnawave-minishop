import { expect, test, type Locator, type Page } from "@playwright/test";
import { sampleCalendar } from "./checkoutEditor";

// The tariff change, the add-on purchase and the balance top-up of checkout
// templates. First what is charged, then how each view behaves, in built-in
// templates and in a mix of one's own. Special customers come from
// `?checkout_case=` (src/lib/webapp/previewMock/checkoutScreenCases.ts).

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 900 };

const patch = (layout: Record<string, unknown>) => encodeURIComponent(JSON.stringify(layout));
const ownScreen = (scenario: string, blocks: Record<string, unknown>[]) =>
  patch({ based_on: "compact", scenarios: { [scenario]: { blocks } } });

/** Every new view in an order and company no built-in template has. */
const MIX = {
  change: ownScreen("tariff_change", [
    { type: "header", view: "hero" },
    { type: "strategy", view: "tiles" },
    { type: "tariffs", view: "pair", show: ["description", "devices", "traffic"] },
    { type: "compare", view: "changes" },
    { type: "methods", view: "grid" },
    { type: "summary", view: "inline" },
  ]),
  addon: ownScreen("addon", [
    { type: "header", view: "bar" },
    { type: "methods", view: "list" },
    { type: "addons", view: "cards", result: true },
    { type: "promo", view: "field" },
    { type: "summary", view: "inline" },
  ]),
  topup: ownScreen("balance_topup", [
    { type: "header", view: "bar" },
    { type: "methods", view: "row" },
    { type: "amount", view: "hero" },
    { type: "summary", view: "sticky" },
  ]),
};

test.use({ actionTimeout: 15_000 });

const errors: string[] = [];

test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && !/favicon|telegram\.org/i.test(message.text())) {
      errors.push(message.text());
    }
  });
  await page.setViewportSize(PHONE);
  // The demo answers inside the page: the bodies of its requests are read where they are written.
  await page.addInitScript(() => {
    const sent: unknown[] = [];
    const opened: string[] = [];
    Object.assign(window, { checkoutSent: sent, checkoutOpened: opened });
    const stringify = JSON.stringify;
    JSON.stringify = ((value: unknown, ...rest: unknown[]) => {
      if (value && typeof value === "object" && ("method" in value || "mode" in value)) {
        sent.push({ ...value });
      }
      return (stringify as (...args: unknown[]) => string)(value, ...rest);
    }) as typeof JSON.stringify;
    window.open = ((url: string) => {
      opened.push(String(url));
      return null;
    }) as typeof window.open;
    // Outside Telegram the page itself goes to the payment (externalLinkRuntime.ts), a moment
    // after the request, and would cut off the page the test opens next.
    const { navigation } = window as unknown as { navigation: EventTarget };
    navigation.addEventListener("navigate", (event) => {
      const { url } = (event as Event & { destination: { url: string } }).destination;
      if (new URL(url).origin === location.origin) return;
      opened.push(url);
      event.preventDefault();
    });
  });
});

test.afterEach(() => {
  expect(errors).toEqual([]);
});

type Sent = Record<string, unknown>;
/** Presses a pay button and returns the request it sent, not an earlier quote. */
async function sentBy(page: Page, button: Locator): Promise<Sent> {
  await page.evaluate(() => {
    (window as unknown as { checkoutSent: Sent[] }).checkoutSent.length = 0;
  });
  await button.click();
  const read = () =>
    page.evaluate(() => (window as unknown as { checkoutSent: Sent[] }).checkoutSent[0] || null);
  await expect.poll(read).not.toBeNull();
  return (await read())!;
}

async function open(
  page: Page,
  address: string,
  action: string,
  layout: string,
  cases = "",
  rest = "",
  ready = true
): Promise<Locator> {
  const extra = `${cases ? `&checkout_case=${cases}` : ""}${rest}`;
  await page.goto(`/demo/runtime/${address}&checkout_layout=${layout}${extra}`);
  await page.locator(`[data-webapp-action="${action}"]:visible`).first().click();
  const window = page.locator(".checkout").first();
  // The window opens at once, its options arrive a moment later.
  if (ready) await expect(window.locator(".checkout-block:visible").first()).toBeVisible();
  return window;
}
const openChange = (page: Page, layout: string, cases = "", rest = "", ready = true) =>
  open(
    page,
    "home?mock=checkout-tariffs-renewal",
    "open-tariff-change",
    layout,
    cases,
    rest,
    ready
  );
const openDevices = (page: Page, layout: string, cases = "three-devices", rest = "") =>
  open(page, "devices?mock=devices", "open-device-topup", layout, cases, rest);
const openTraffic = (page: Page, layout: string, cases = "", rest = "") =>
  open(page, "home?mock=depleted", "open-regular-topup", layout, cases, rest);
const openTopup = (page: Page, layout: string, cases = "") =>
  open(page, "home?mock=user-balance", "open-balance-topup", layout, cases);

const block = (window: Locator, type: string) =>
  window.locator(`.checkout-block[data-block="${type}"]`);
const payButton = (window: Locator) =>
  window.locator('.checkout-block[data-block="summary"] .payment-submit-button');
const radio = (scope: Locator, name: string | RegExp) => scope.getByRole("radio", { name });

async function applyCode(window: Locator, code: string) {
  const promo = block(window, "promo");
  const toggle = promo.locator(".co-row-button");
  if (await toggle.count()) await toggle.click();
  await promo.getByRole("textbox").fill(code);
  await promo.getByRole("button", { name: "Применить" }).click();
}

async function toPayment(window: Locator) {
  const next = window.getByRole("button", { name: "Далее" });
  while (await next.isVisible()) await next.click();
}

/** "114 ₽" of a text with any kind of space inside. */
function money(text: string): string {
  return (/[\d\s .,]+[₽⭐]/.exec(text)?.[0] || "").replace(/[\s ]/g, "");
}
const moneyOf = async (target: Locator) => money(await target.innerText());
const payAmount = async (window: Locator) =>
  money(
    (await payButton(window).locator("number-flow-svelte").first().getAttribute("aria-label")) || ""
  );

test.describe("what is charged", () => {
  for (const [name, layout] of [
    ["showcase", "showcase"],
    ["steps", "steps"],
    ["compact", "compact"],
    ["a mix", MIX.change],
  ]) {
    test(`tariff change, ${name}: the option, the button, the confirmation and the request agree`, async ({
      page,
    }) => {
      const window = await openChange(page, layout);
      await toPayment(window);
      const strategy = block(window, "strategy");
      await radio(strategy, /Доплатить/).click();
      expect(await moneyOf(radio(strategy, /Доплатить/))).toBe("114₽");
      expect(await moneyOf(payButton(window))).toBe("114₽");
      await payButton(window).click();
      const confirm = page.locator(".webapp-tariff-change-confirm-dialog");
      await expect(confirm).toContainText("Будет создана оплата на 114 ₽");
      expect(await sentBy(page, confirm.locator(".payment-submit-button"))).toMatchObject({
        tariff_key: "premium",
        method: "cloudpayments",
      });
    });

    test(`tariff change, ${name}: going without payment sends the recalculation`, async ({
      page,
    }) => {
      const window = await openChange(page, layout);
      await toPayment(window);
      await radio(block(window, "strategy"), /Без доплаты/).click();
      await expect(block(window, "methods")).toHaveCount(0);
      expect(await moneyOf(payButton(window))).toBe("");
      await expect(payButton(window)).toContainText("Перейти");
      await payButton(window).click();
      const confirm = page.locator(".webapp-tariff-change-confirm-dialog");
      await expect(confirm).toContainText("9 дн.");
      expect(await sentBy(page, confirm.locator(".payment-submit-button"))).toEqual({
        tariff_key: "premium",
        mode: "recalc_days",
      });
    });
  }

  test("every way to change has its own price: packages, periods, Stars", async ({ page }) => {
    for (const [label, price, gb] of [
      ["+50 ГБ", "250₽", 50],
      ["+200 ГБ", "700₽", 200],
      ["+500 ГБ", "1500₽", 500],
    ] as const) {
      const window = await openChange(page, "showcase", "change-kinds");
      await radio(block(window, "tariffs"), "Пакеты").click();
      const strategy = block(window, "strategy");
      const tile = radio(strategy, new RegExp(`^\\${label}`));
      await tile.click();
      expect(await moneyOf(tile.locator(".co-tile-value"))).toBe(price);
      expect(await moneyOf(payButton(window))).toBe(price);
      // A package has a price of its own, nothing is paid on top of it.
      await expect(payButton(window)).not.toContainText("Доплатить");
      await payButton(window).click();
      const confirm = page.locator(".webapp-tariff-change-confirm-dialog");
      expect(await sentBy(page, confirm.locator(".payment-submit-button"))).toMatchObject({
        tariff_key: "packages",
        traffic_gb: gb,
      });
    }

    const periods = await openChange(page, "compact", "change-periods");
    const year = radio(block(periods, "strategy"), /1 год/);
    await year.click();
    expect(await moneyOf(year.locator(".co-tile-value"))).toBe("3590₽");
    expect(await moneyOf(payButton(periods))).toBe("3590₽");
    await expect(payButton(periods)).toContainText("Оплатить");
  });

  test("with Stars chosen the option and the button are priced in Stars", async ({ page }) => {
    await page.addInitScript(() => {
      Object.assign(window, { Telegram: { WebApp: { initData: "demo", platform: "ios" } } });
    });
    const window = await openChange(page, "showcase", "change-stars");
    const stars = radio(block(window, "methods"), /Stars/);
    test.skip(await stars.isDisabled(), "Stars need the Mini App inside Telegram");
    await stars.click();
    expect(await moneyOf(radio(block(window, "strategy"), /Доплатить/))).toBe("71⭐");
    expect(await moneyOf(payButton(window))).toBe("71⭐");
  });

  for (const [name, layout] of [
    ["showcase", "showcase"],
    ["steps", "steps"],
    ["compact", "compact"],
    ["a mix", MIX.addon],
  ]) {
    test(`devices, ${name}: the package, the button and the request agree`, async ({ page }) => {
      const window = await openDevices(page, layout);
      const addons = block(window, "addons");
      if (name === "compact") await addons.getByRole("button", { name: "Больше" }).click();
      else await radio(addons, /\+3 устройства/).click();
      await expect(addons).toContainText("290 ₽");
      await toPayment(window);
      expect(await moneyOf(payButton(window))).toBe("290₽");
      expect(await sentBy(page, payButton(window))).toMatchObject({
        device_count: 3,
        sale_mode: "hwid_devices",
      });
    });
  }

  for (const [name, layout] of [
    ["showcase", "showcase"],
    ["a mix", MIX.addon],
  ]) {
    test(`${name}: a promo code shows both prices on the card and the button`, async ({ page }) => {
      const window = await openDevices(page, layout);
      await applyCode(window, "DEMO20");
      const card = radio(block(window, "addons"), /\+3 устройства/);
      await expect(card.locator("s")).toHaveText(/290\s₽/);
      await expect(card.locator("b b")).toHaveText(/232\s₽/);
      await card.click();
      await expect(payButton(window)).toContainText(/232\s₽/);
      expect(await sentBy(page, payButton(window))).toMatchObject({
        device_count: 3,
        promo_code: "DEMO20",
      });
    });
  }

  test("a balance discount shows on the bar's button", async ({ page }) => {
    const window = await openDevices(page, "showcase");
    await block(window, "balance").getByRole("switch").click();
    // The partner balance (362 ₽) pays what the provider's minimum allows.
    await expect(payButton(window).locator("s")).toHaveText(/120\s₽/);
    await expect(payButton(window).locator("b")).toHaveText(/\d+(\.\d+)?\s₽/);
  });

  test("paying with subscription days names the days, not a price", async ({ page }) => {
    const window = await openDevices(page, "showcase", "", "&subscription_days=eligible");
    await radio(block(window, "methods"), "Оплатить днями подписки").click();
    await expect(payButton(window)).toHaveText(/Списать 4 дн\./);
    await expect(window.locator(".co-bar-copy")).toContainText("До новой даты окончания подписки");
    expect(await sentBy(page, payButton(window))).toMatchObject({
      device_count: 1,
      method: "subscription_days",
    });
  });

  for (const [name, layout] of [
    ["showcase", "showcase"],
    ["compact", "compact"],
    ["a mix", MIX.topup],
  ]) {
    test(`balance, ${name}: the typed sum is the paid one`, async ({ page }) => {
      const window = await openTopup(page, layout);
      const input = block(window, "amount").getByRole("textbox");
      await expect(input).toHaveValue("300");
      expect(await payAmount(window)).toBe("300₽");
      await input.fill("1234.5");
      await expect.poll(() => payAmount(window)).toBe("1234.50₽");
      expect(await sentBy(page, payButton(window))).toMatchObject({
        amount: 1234.5,
        method: "cloudpayments",
      });

      const again = await openTopup(page, layout);
      await again.getByRole("button", { name: /^\+500\s₽$/ }).click();
      await expect.poll(() => payAmount(again)).toBe("500₽");
      expect(await sentBy(page, payButton(again))).toMatchObject({ amount: 500 });
    });
  }

  test("a sum outside the limits or not a number cannot be paid", async ({ page }) => {
    for (const layout of ["showcase", "compact", MIX.topup]) {
      const window = await openTopup(page, layout);
      const input = block(window, "amount").getByRole("textbox");
      for (const wrong of ["99", "50001", "12a", ""]) {
        await input.fill(wrong);
        await expect(payButton(window)).toBeDisabled();
      }
      await input.fill("12a");
      await expect(window.locator(".co-topup-error")).toBeVisible();
      await input.fill("50000");
      await expect(window.locator(".co-topup-error")).toHaveCount(0);
      await expect(payButton(window)).toBeEnabled();
    }
  });
});

test.describe("tariff change", () => {
  test("two cards: the current tariff, the new one and the choice of it", async ({ page }) => {
    const window = await openChange(page, "showcase");
    const tariffs = block(window, "tariffs");
    await expect(tariffs).toHaveAttribute("data-view", "pair");
    const current = tariffs.locator(".co-pair-card.is-current");
    const target = tariffs.locator(
      ".co-pair-card.is-target .co-pair-content:not(.is-ghost, [inert])"
    );
    await expect(current).toContainText("Стандарт");
    await expect(current).toContainText("3 устройства");
    await expect(target.locator(".co-pair-name")).toHaveText("Премиум");
    await expect(target.locator("img")).toHaveClass(/is-loaded/);
    const choice = tariffs.getByRole("radiogroup", { name: "Новый тариф" });
    await expect(choice.getByRole("radio")).toHaveCount(2);

    // Arrow keys move the choice; the card keeps its size and the choice its place.
    const before = await choice.boundingBox();
    await radio(choice, "Премиум").focus();
    await page.keyboard.press("ArrowRight");
    await expect(radio(choice, "Базовый")).toHaveAttribute("aria-checked", "true");
    await expect(target.locator(".co-pair-name")).toHaveText("Базовый");
    await expect(window.locator(".co-bar-copy")).toContainText("Базовый");
    expect(await choice.boundingBox()).toEqual(before);
  });

  test("a single target needs no choice and stays on the cards, also in steps", async ({
    page,
  }) => {
    const steps = patch({
      based_on: "showcase",
      flow: "steps",
      window: { phone: "page", desktop: "center" },
    });
    for (const layout of ["showcase", MIX.change, steps]) {
      const window = await openChange(page, layout, "change-one");
      const tariffs = block(window, "tariffs");
      await expect(tariffs.locator(".co-pair-card")).toHaveCount(2);
      await expect(tariffs.getByRole("radio")).toHaveCount(0);
    }
    // Views that only choose have nothing to draw: the header names both tariffs.
    const compact = await openChange(page, "compact", "change-one");
    await expect(block(compact, "tariffs").getByRole("radio")).toHaveCount(0);
    await expect(compact.locator(".co-subtitle")).toHaveText("«Стандарт» → «Премиум»");
  });

  test("a tariff without a picture gets the emblem, a long name breaks between words", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    const window = await openChange(page, "showcase", "change-kinds");
    const tariffs = block(window, "tariffs");
    await expect(tariffs.locator(".co-pair-choice [role=radio]")).toHaveCount(4);
    await radio(tariffs, "Безлимитный семейный").click();
    const card = tariffs.locator(".is-target .co-pair-content:not(.is-ghost, [inert])");
    await expect(card.locator(".co-emblem text")).toHaveText("Б");
    // Two words, two lines: no word is cut in the middle.
    const name = card.locator(".co-pair-name");
    const lines = await name.evaluate((node) => {
      const range = document.createRange();
      range.selectNodeContents(node);
      return new Set(Array.from(range.getClientRects(), (box) => Math.round(box.top))).size;
    });
    expect(lines).toBe(2);
    expect(await name.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
  });

  test("a target that cannot be switched to says why and has no button", async ({ page }) => {
    for (const layout of ["showcase", "compact", MIX.change]) {
      const window = await openChange(page, layout, "no-change-actions");
      await radio(block(window, "tariffs"), "Базовый").click();
      await expect(block(window, "strategy")).toContainText("Нет доступных вариантов");
      await expect(window.locator(".payment-submit-button")).toHaveCount(0);
      await radio(block(window, "tariffs"), "Премиум").click();
      await expect(payButton(window)).toBeVisible();
    }
  });

  test("what changes reads without colour: from, arrow, to", async ({ page }) => {
    for (const layout of ["showcase", "steps", "compact", MIX.change]) {
      const window = await openChange(page, layout);
      const rows = block(window, "compare").locator(".co-change");
      await expect(rows).toHaveCount(3);
      await expect(rows.locator("svg")).toHaveCount(3);
      const spoken = async (index: number) =>
        (await rows.nth(index).locator("dd").innerText()).replace(/\s+/g, " ").trim();
      await expect(rows.nth(0)).toHaveAttribute("data-tone", "more");
      expect(await spoken(0)).toContain("было 3");
      await expect(rows.nth(0).locator("number-flow-svelte")).toHaveAttribute("aria-label", "5");
      await expect(rows.nth(1).locator("number-flow-svelte")).toHaveAttribute(
        "aria-label",
        "500 ГБ"
      );
      expect(await spoken(2)).toContain("было нет");
      await radio(block(window, "tariffs"), /Базовый/).click();
      for (const index of [0, 1])
        await expect(rows.nth(index)).toHaveAttribute("data-tone", "less");
      await expect(rows.nth(2)).toHaveAttribute("data-tone", "same");
      expect(await spoken(2)).toBe("было нет станет нет");
    }
  });

  test("no limit is a sign with words, a package is not called a gain or a loss", async ({
    page,
  }) => {
    const window = await openChange(page, "showcase", "change-kinds");
    const row = (kind: string) => block(window, "compare").locator(`[data-limit="${kind}"]`);
    await radio(block(window, "tariffs"), "Безлимитный семейный").click();
    for (const kind of ["devices", "traffic", "premium_traffic"]) {
      await expect(row(kind)).toHaveAttribute("data-tone", "more");
      await expect(row(kind).locator(".co-change-to")).toContainText("∞");
      await expect(row(kind).locator(".co-change-to")).toContainText("без лимита");
    }
    // The store's own name of premium traffic.
    await expect(row("premium_traffic").locator("dt")).toHaveText("LTE");
    await radio(block(window, "tariffs"), "Пакеты").click();
    await expect(row("traffic")).toHaveAttribute("data-tone", "unclear");
    await expect(row("traffic").locator("dt")).toHaveText("Трафик");
    await expect(row("devices")).toHaveAttribute("data-tone", "same");
  });

  test("one, two, three and four ways fill the width, long prices keep one line", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    const window = await openChange(page, "showcase", "change-kinds");
    const tiles = block(window, "strategy").getByRole("radio");
    for (const [tariff, count] of [
      ["Базовый", 1],
      ["Безлимитный семейный", 2],
      ["Пакеты", 4],
    ] as const) {
      await radio(block(window, "tariffs"), tariff).click();
      await expect(tiles).toHaveCount(count);
      const group = (await block(window, "strategy").getByRole("radiogroup").boundingBox())!;
      const last = (await tiles.last().boundingBox())!;
      expect(Math.abs(group.x + group.width - last.x - last.width)).toBeLessThan(1);
      for (const value of await tiles.locator(".co-tile-value").all()) {
        expect((await value.boundingBox())!.height).toBeLessThan(40);
        expect(await value.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
      }
    }
  });

  test("the options say what happens to the term", async ({ page }) => {
    const sampleDay = await sampleCalendar(page);
    const window = await openChange(page, "showcase", "change-kinds");
    const strategy = block(window, "strategy");
    await expect(radio(strategy, /Доплатить/)).toContainText(`Срок прежний, до ${sampleDay()}`);
    await expect(radio(strategy, /Без доплаты/)).toContainText(/9\sдней/);
    await expect(radio(strategy, /Без доплаты/)).toContainText(/короче, сейчас 18\sдней/);
    await radio(block(window, "tariffs"), "Базовый").click();
    await expect(radio(strategy, /Без доплаты/)).toContainText(/длиннее, сейчас 18\sдней/);
    await radio(block(window, "tariffs"), "Безлимитный семейный").click();
    await expect(radio(strategy, /Без доплаты/)).toContainText("Срок не изменится");
    await radio(block(window, "tariffs"), "Пакеты").click();
    await expect(radio(strategy, /Без доплаты/)).toContainText(/40\sГБ/);
    await expect(radio(strategy, /Без доплаты/)).toContainText(/Вместо оставшихся 18\sдн\./);
  });

  test("the confirmation is a small question on a desktop", async ({ page }) => {
    await page.setViewportSize(DESKTOP);
    const window = await openChange(page, "showcase");
    await payButton(window).click();
    const confirm = page.locator(".webapp-tariff-change-confirm-dialog");
    await expect(confirm).toHaveAttribute("data-window", "center");
    await expect(confirm).toHaveAttribute("data-backdrop", "none");
    await expect(confirm).toHaveAttribute("data-density", /.+/);
    expect((await confirm.boundingBox())!.width).toBeLessThan(720);
  });
});

test.describe("add-on purchase", () => {
  test("places fill up to six devices and follow the chosen package", async ({ page }) => {
    for (const layout of ["showcase", "steps", "compact", MIX.addon]) {
      const window = await openDevices(page, layout);
      const result = window.locator(".co-result");
      const sum = result.locator("number-flow-svelte");
      await expect(result.locator(".co-place")).toHaveCount(6);
      await expect(result.locator(".co-place.is-owned")).toHaveCount(3);
      await expect(result.locator(".co-place.is-added")).toHaveCount(1);
      await expect(sum).toHaveAttribute("aria-label", "4");
      await expect(result).toContainText("устройства в тарифе «Стандарт»");
      const packages = block(window, "addons").locator(".co-addon-packages");
      // Read in one frame: the window itself may still be sliding in.
      const place = () =>
        window.evaluate(
          (node) =>
            node.querySelector(".co-addon-packages")!.getBoundingClientRect().top -
            node.querySelector(".co-result")!.getBoundingClientRect().top
        );
      const before = await place();
      if (layout === "compact") await packages.getByRole("button", { name: "Больше" }).click();
      else await radio(packages, /\+3/).click();
      await expect(result.locator(".co-place.is-added")).toHaveCount(3);
      await expect(sum).toHaveAttribute("aria-label", "6");
      await expect(result).toContainText("устройств в тарифе «Стандарт»");
      // Another package never moves the ones under the finger.
      expect(Math.abs((await place()) - before)).toBeLessThan(1);
    }
  });

  test("more than six devices are told by numbers alone", async ({ page }) => {
    const window = await openDevices(page, "showcase", "");
    const result = window.locator(".co-result");
    await expect(result.locator(".co-place")).toHaveCount(0);
    await expect(result).toContainText("было 6");
    await expect(result.locator("number-flow-svelte")).toHaveAttribute("aria-label", "7");
  });

  test("an unknown limit shows no sum, the packages stay", async ({ page }) => {
    const window = await openDevices(page, "showcase", "unknown-devices");
    await expect(block(window, "addons").getByRole("radio")).toHaveCount(2);
    await expect(window.locator(".co-result")).toHaveCount(0);
    await expect(window.locator(".co-subtitle")).toHaveText("Пакеты устройств для тарифа Стандарт");
  });

  test("traffic and premium traffic count in gigabytes", async ({ page }) => {
    const window = await openTraffic(page, "showcase");
    const result = window.locator(".co-result");
    await expect(result).toHaveAttribute("data-kind", "traffic");
    await expect(result).toContainText("было 150");
    await expect(result.locator("number-flow-svelte")).toHaveAttribute("aria-label", "175 ГБ");
    await expect(result.locator(".co-place")).toHaveCount(0);
    await radio(block(window, "addons"), /^50 GB/).click();
    await expect(result.locator("number-flow-svelte")).toHaveAttribute("aria-label", "200 ГБ");
    // The price of a gigabyte and the note about what happens to the purchase.
    await expect(radio(block(window, "addons"), /^50 GB/)).toContainText("6.80 ₽/ГБ");
    await expect(block(window, "addons")).toContainText("Докупленный трафик не сгорает");
    expect(await moneyOf(payButton(window))).toBe("340₽");
  });

  test("a code that multiplies traffic is counted in the sum, the price stays", async ({
    page,
  }) => {
    const window = await openTraffic(page, "showcase");
    await radio(block(window, "addons"), /^50 GB/).click();
    const sum = window.locator(".co-result number-flow-svelte");
    await expect(sum).toHaveAttribute("aria-label", "200 ГБ");
    const promo = block(window, "promo");
    await applyCode(window, "DEMOX2");
    await expect(promo).toContainText("×2");
    await expect(sum).toHaveAttribute("aria-label", "250 ГБ");
    expect(await moneyOf(payButton(window))).toBe("340₽");
    await promo.getByRole("button", { name: "Убрать" }).first().click();
    await expect(sum).toHaveAttribute("aria-label", "200 ГБ");

    // The classic dialog has no such sum and shows nothing new with the code.
    await page.goto("/demo/runtime/home?mock=depleted&checkout_layout=classic");
    await page.locator('[data-webapp-action="open-regular-topup"]:visible').first().click();
    const classic = page.locator(".webapp-topup-dialog");
    await expect(classic.locator(".option-row")).toHaveCount(2);
    const packages = await classic.locator(".option-list").innerText();
    const button = await classic.locator(".payment-submit-button").innerText();
    await classic.locator('input[name="webapp-topup-checkout-code"]').fill("DEMOX2");
    await classic.getByRole("button", { name: "Применить" }).click();
    await expect(classic).toContainText("×2");
    await expect(classic.locator(".co-result")).toHaveCount(0);
    expect(await classic.locator(".option-list").innerText()).toBe(packages);
    expect(await classic.locator(".payment-submit-button").innerText()).toBe(button);
  });

  test("the bar names the package and its last day, cards do without the bar", async ({ page }) => {
    const sampleDay = await sampleCalendar(page);
    const window = await openDevices(page, "showcase");
    await expect(window.locator(".co-bar-copy")).toContainText("+1 устройство");
    await expect(window.locator(".co-bar-copy")).toContainText(`до ${sampleDay()}`);
    await expect(block(window, "addons")).not.toContainText("Действует до");
    const mix = await openDevices(page, MIX.addon);
    await expect(radio(block(mix, "addons"), /\+1 устройство/)).toContainText(
      `Действует до ${sampleDay()}`
    );
  });

  test("the sum appears only where the template asks for it", async ({ page }) => {
    const layout = ownScreen("addon", [
      { type: "header" },
      { type: "addons", view: "cards" },
      { type: "methods", view: "row" },
      { type: "summary", view: "sticky" },
    ]);
    const window = await openDevices(page, layout);
    await expect(block(window, "addons").getByRole("radio")).toHaveCount(2);
    await expect(window.locator(".co-result")).toHaveCount(0);
  });
});

test.describe("balance top-up", () => {
  test("the template places the amount", async ({ page }) => {
    const order = (window: Locator) =>
      window
        .locator(".checkout-block")
        .evaluateAll((items) => items.map((item) => item.getAttribute("data-block")));
    expect(await order(await openTopup(page, "showcase"))).toEqual([
      "amount",
      "methods",
      "summary",
    ]);
    expect(await order(await openTopup(page, MIX.topup))).toEqual(["methods", "amount", "summary"]);
    // A template saved before the block existed keeps the amount on top.
    const older = ownScreen("balance_topup", [
      { type: "header" },
      { type: "methods", view: "list" },
      { type: "summary", view: "inline" },
    ]);
    const window = await openTopup(page, older);
    expect(await order(window)).toEqual(["amount", "methods", "summary"]);
    await expect(block(window, "amount")).toHaveAttribute("data-view", "field");
    await expect(block(window, "amount").locator(".co-topup-input input")).toHaveValue("300");
  });

  test("the big sum fits from one digit to seven with kopecks and moves nothing", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    const window = await openTopup(page, "showcase");
    const amount = block(window, "amount");
    const input = amount.getByRole("textbox", { name: "Сумма пополнения" });
    const below = amount.locator(".co-sum-presets");
    const y = (await below.boundingBox())!.y;
    for (const value of ["5", "50", "500", "5000", "50000", "500000", "1234567", "1234567.50"]) {
      await input.fill(value);
      const line = (await amount.locator(".co-sum-line").boundingBox())!;
      const figures = (await amount.locator(".co-sum-field").boundingBox())!;
      const sign = (await amount.locator(".co-sum-currency").boundingBox())!;
      expect(figures.x).toBeGreaterThanOrEqual(line.x - 1);
      expect(sign.x + sign.width).toBeLessThanOrEqual(line.x + line.width + 1);
      expect(sign.x).toBeGreaterThan(figures.x + figures.width - 1);
      // The whole number is visible, the print stays large.
      expect(await input.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
      expect((await below.boundingBox())!.y).toBe(y);
    }
  });

  const sumIn = (based_on: string, view: string, tiles: string) =>
    encodeURIComponent(
      JSON.stringify({
        based_on,
        scenarios: {
          balance_topup: {
            surface: { tiles },
            blocks: [
              { type: "header" },
              { type: "amount", view },
              { type: "methods" },
              { type: "summary" },
            ],
          },
        },
      })
    );

  test("a field for the sum is dressed by the template", async ({ page }) => {
    const card = await openTopup(page, "compact");
    const field = block(card, "amount");
    // Four sums take one line, and the limits are written as money.
    const tops = await field
      .locator(".co-sum-presets button")
      .evaluateAll((nodes) => nodes.map((node) => Math.round(node.getBoundingClientRect().top)));
    expect(tops).toHaveLength(4);
    expect(new Set(tops).size).toBe(1);
    await expect(field).toContainText(/От 100 до 50\s000\s₽/);
    await expect(field.locator(".co-topup-icon")).toBeVisible();

    // Among thin lines the balance is a row: a name on the left, a sum on the right.
    const lines = await openTopup(page, sumIn("prism", "field", "glass"));
    const row = block(lines, "amount").locator(".co-topup-current");
    await expect(row.locator(".co-topup-icon")).toBeHidden();
    expect((await row.boundingBox())!.height).toBeLessThan(44);
  });

  test("glass tiles dress the sums, and a sum of one's own lights the field", async ({ page }) => {
    for (const view of ["hero", "field"]) {
      const looks: string[][] = [];
      for (const tiles of ["plain", "glass"]) {
        const window = await openTopup(page, sumIn("compact", view, tiles));
        const sums = block(window, "amount").locator(".co-sum-presets button");
        looks.push(
          await sums.evaluateAll((nodes) =>
            nodes.slice(0, 2).map((node) => getComputedStyle(node).backgroundImage)
          )
        );
      }
      // Both the chosen sum and the others are of glass, not only the rim of one.
      expect(looks[0], view).toEqual(["none", "none"]);
      expect(looks[1][0], view).toContain("conic-gradient");
      expect(looks[1][1], view).toContain("linear-gradient");
    }
    const field = page.locator(".co-topup-amount");
    await expect(field).not.toHaveCSS("background-image", /conic/);
    await field.fill("450");
    await field.blur();
    await expect(field).toHaveCSS("background-image", /conic/);
  });

  test("the line under the sum says what the balance becomes", async ({ page }) => {
    const window = await openTopup(page, "showcase");
    const amount = block(window, "amount");
    const after = amount.locator(".co-sum-after");
    const label = after.locator("number-flow-svelte");
    await expect(after).toContainText("На балансе станет:");
    await expect(label).toHaveAttribute("aria-label", /^1\s584\.50\s₽$/);
    await amount.getByRole("button", { name: /^\+1\s000\s₽$/ }).click();
    await expect(label).toHaveAttribute("aria-label", /^2\s284\.50\s₽$/);
    await expect(amount.getByRole("button", { name: /^\+1\s000\s₽$/ })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    // A sum that cannot be paid promises nothing.
    await amount.getByRole("textbox").fill("99");
    await expect(after).toContainText("Сейчас на балансе:");
    await expect(label).toHaveAttribute("aria-label", /^1\s284\.50\s₽$/);
    await expect(amount.locator(".is-crossed")).toContainText("От 100 до 50 000 ₽");
  });

  test("the figures stand grouped at rest and as typed under the keyboard", async ({ page }) => {
    const window = await openTopup(page, "showcase");
    const amount = block(window, "amount");
    const input = amount.getByRole("textbox");
    const field = amount.locator(".co-sum-field");
    await expect(field).toHaveClass(/is-covered/);
    await input.focus();
    await expect(field).not.toHaveClass(/is-covered/);
    await input.fill("2000");
    await input.blur();
    await expect(field).toHaveClass(/is-covered/);
    await expect(input).toHaveValue("2000");
    const typed = (await input.boundingBox())!;
    const rolled = (await amount.locator(".co-sum-roll").boundingBox())!;
    const middle = (box: { y: number; height: number }) => box.y + box.height / 2;
    expect(Math.abs(middle(typed) - middle(rolled))).toBeLessThan(1);
  });
});

test.describe("one wording and one way to write money", () => {
  const summary = (scenario: string, base: string, view: string) => {
    const own: Record<string, Record<string, unknown>[]> = {
      tariff_change: [
        { type: "tariffs", view: "tabs" },
        { type: "strategy", view: "cards" },
      ],
      addon: [{ type: "addons", view: "cards" }],
      balance_topup: [{ type: "amount", view: "field" }],
    };
    const blocks = [
      { type: "header" },
      ...own[scenario],
      { type: "methods", view: "row" },
      { type: "summary", view },
    ];
    return patch({ based_on: base, scenarios: { [scenario]: { blocks } } });
  };

  for (const view of ["bar", "sticky", "inline"]) {
    test(`the button says the same with the ${view} summary`, async ({ page }) => {
      const change = await openChange(page, summary("tariff_change", "compact", view));
      await expect(payButton(change)).toHaveText(/^\s*Доплатить 114\s₽\s*$/);
      await radio(block(change, "strategy"), /Без доплаты/).click();
      await expect(payButton(change)).toHaveText(/^\s*Перейти\s*$/);
      const traffic = await openTraffic(page, summary("addon", "compact", view));
      await expect(payButton(traffic)).toHaveText(/^\s*Оплатить\s+190\s₽\s*$/);
      const topup = await openTopup(page, summary("balance_topup", "compact", view));
      await expect(payButton(topup)).toContainText("Пополнить на");
      expect(await payAmount(topup)).toBe("300₽");
    });
  }

  test("the chosen tariff stands next to the button and in its name", async ({ page }) => {
    const steps = (view: string) =>
      patch({
        based_on: "steps",
        scenarios: {
          tariff_change: {
            blocks: [
              { type: "header" },
              { type: "tariffs", view: "list" },
              { type: "strategy", view: "tiles" },
              { type: "methods", view: "row" },
              { type: "summary", view },
            ],
          },
        },
      });
    for (const view of ["bar", "sticky", "inline"]) {
      const window = await openChange(page, steps(view));
      await toPayment(window);
      // The tariffs stayed on the first step: the bar or the line above says which one it is.
      await expect(block(window, "tariffs")).toHaveCount(0);
      await expect(window.locator(view === "bar" ? ".co-bar-copy" : ".co-recap")).toContainText(
        "Премиум"
      );
      await expect(payButton(window)).toHaveAccessibleName(
        /^Доплатить 114\s₽ и перейти на «Премиум»$/
      );
      await radio(block(window, "strategy"), /Без доплаты/).click();
      await expect(payButton(window)).toHaveAccessibleName("Перейти на «Премиум»");
    }
    const periods = await openChange(page, "compact", "change-periods");
    await expect(payButton(periods)).toHaveAccessibleName(
      /^Оплатить 380\s₽ и перейти на «Премиум»$/
    );
    await expect(periods.locator(".co-subtitle")).toContainText("«Премиум»");
  });

  test("every sum of a top-up is written like the rest of the cabinet", async ({ page }) => {
    /** What a rolling number draws, read from its digits: wheels show the current one. */
    const drawn = (target: Locator) =>
      target.evaluate((node) => {
        const flow = node as unknown as {
          _data?: { valueAsString?: string };
          data?: { valueAsString?: string };
        };
        return (flow._data || flow.data)?.valueAsString || "";
      });
    const window = await openTopup(page, "showcase");
    const amount = block(window, "amount");
    await amount.getByRole("textbox").fill("2000.5");
    await amount.getByRole("textbox").blur();
    await expect
      .poll(() => drawn(amount.locator(".co-sum-after number-flow-svelte")))
      .toMatch(/^3\s285 ₽$/);
    await amount.getByRole("textbox").fill("1000");
    await expect
      .poll(() => drawn(amount.locator(".co-sum-after number-flow-svelte")))
      .toMatch(/^2\s284\.50 ₽$/);
    await expect(window.locator(".co-bar-copy")).toContainText(/сейчас 1\s284\.50 ₽/);
    await amount.getByRole("textbox").fill("1234.5");
    await expect
      .poll(() => drawn(payButton(window).locator("number-flow-svelte")))
      .toMatch(/^1\s234\.50 ₽$/);
    await amount.getByRole("textbox").blur();
    await expect(amount.locator(".co-sum-size")).toHaveText(/^1\s234\.50$/);
  });
});

test.describe("whatever the store's catalog holds", () => {
  const pairWithPremium = patch({
    based_on: "showcase",
    scenarios: {
      tariff_change: {
        blocks: [
          { type: "header", view: "center" },
          { type: "tariffs", view: "pair", show: ["traffic", "devices", "premium"] },
          { type: "strategy", view: "tiles" },
          { type: "methods", view: "tiles" },
          { type: "summary", view: "bar" },
        ],
      },
    },
  });

  test("equal limits of two kinds stand on one card, premium traffic has its name", async ({
    page,
  }) => {
    const window = await openChange(page, pairWithPremium, "same-limits");
    const current = window.locator(".co-pair-card.is-current .co-pair-fact");
    const target = window.locator(
      ".co-pair-card.is-target .co-pair-content:not(.is-ghost, [inert]) .co-pair-fact"
    );
    await expect(current).toHaveText(["3 устройства", "150 ГБ", /^LTE.*: 150\sГБ$/]);
    await expect(target).toHaveText([
      "5 устройств",
      "Безлимитный трафик",
      /^LTE.*: Безлимитный\sтрафик$/,
    ]);
    await expect(payButton(window)).toBeVisible();
    await radio(block(window, "tariffs"), "Базовый").click();
    await expect(target).toHaveText(["1 устройство", "50 ГБ", /^LTE.*: 10\sГБ$/]);
  });

  test("copies in the server's lists never empty a window", async ({ page }) => {
    for (const layout of ["showcase", "steps", "compact", pairWithPremium, MIX.change]) {
      const window = await openChange(page, layout, "twins");
      await expect(block(window, "tariffs").getByRole("radio")).toHaveCount(2);
      await toPayment(window);
      await expect(payButton(window)).toBeVisible();
      await expect(block(window, "strategy").getByRole("radio")).toHaveCount(3);
    }
    for (const layout of ["showcase", "compact", MIX.topup]) {
      const window = await openTopup(page, layout, "twins");
      const sums = block(window, "amount").getByRole("button", { name: /^\+\d/ });
      await expect(sums).toHaveCount(2);
      await expect(payButton(window)).toBeEnabled();
    }
    // The classic dialogs draw the same lists.
    await page.goto(
      "/demo/runtime/home?mock=checkout-tariffs-renewal&checkout_layout=classic&checkout_case=unknown,twins,toString"
    );
    await page.locator('[data-webapp-action="open-tariff-change"]:visible').first().click();
    const classic = page.locator(".webapp-tariff-change-dialog");
    await expect(classic.locator(".tariff-action-card")).toHaveCount(3);
    await expect(classic.locator(".change-action-row")).toHaveCount(3);
  });

  test("a payment method sent twice is offered once in every view", async ({ page }) => {
    const layout = (scenario: string, own: Record<string, unknown>[], view: string) =>
      ownScreen(scenario, [
        { type: "header" },
        ...own,
        { type: "methods", view },
        { type: "summary", view: "inline" },
      ]);
    for (const view of ["tiles", "list", "grid", "select", "row"]) {
      const windows = [
        () =>
          openChange(
            page,
            layout("tariff_change", [{ type: "tariffs" }, { type: "strategy" }], view),
            "twin-methods"
          ),
        () => openDevices(page, layout("addon", [{ type: "addons" }], view), "twin-methods"),
        () => openTopup(page, layout("balance_topup", [{ type: "amount" }], view), "twin-methods"),
      ];
      for (const openWindow of windows) {
        const window = await openWindow();
        await expect(payButton(window)).toBeVisible();
        const methods = block(window, "methods");
        if (view === "select") await methods.locator(".payment-method-select-trigger").click();
        if (view === "row") await methods.locator(".co-row-button").click();
        const name = "CloudPayments";
        const offered = {
          select: page.getByRole("option", { name }),
          row: methods.locator(".co-method-row", { hasText: name }),
        }[view];
        await expect(offered || methods.getByText(name, { exact: true })).toHaveCount(1);
      }
    }
  });

  test("of two packages under one id the pressed one is bought", async ({ page }) => {
    for (const layout of ["showcase", "steps", MIX.addon]) {
      const window = await openDevices(page, layout, "twins");
      const packages = block(window, "addons").getByRole("radio");
      await expect(packages).toHaveCount(2);
      await packages.nth(1).click();
      await expect(packages.nth(1)).toHaveAttribute("aria-checked", "true");
      await expect(packages.nth(0)).toHaveAttribute("aria-checked", "false");
      await toPayment(window);
      expect(await moneyOf(payButton(window))).toBe("290₽");
      expect(await sentBy(page, payButton(window))).toMatchObject({ device_count: 3 });
    }
    const compact = await openDevices(page, "compact", "twins");
    const addons = block(compact, "addons");
    await addons.getByRole("button", { name: "Больше" }).click();
    await expect(addons.getByRole("button", { name: "Больше" })).toBeDisabled();
    expect(await moneyOf(payButton(compact))).toBe("290₽");
  });

  test("a package sold only for Stars is never written as free", async ({ page }) => {
    for (const width of [PHONE, DESKTOP]) {
      await page.setViewportSize(width);
      for (const layout of ["showcase", "steps", "compact"]) {
        const window = await openTraffic(page, layout, "stars-package");
        await expect(block(window, "addons")).toContainText("99 ⭐");
        await expect(window).not.toContainText(/(^|\D)0 ₽/);
        await toPayment(window);
        const wide = width === DESKTOP && layout === "showcase";
        const price = wide ? window.locator(".co-total") : payButton(window);
        await expect
          .poll(async () =>
            (
              (await price
                .locator("number-flow-svelte")
                .first()
                .getAttribute("aria-label", { timeout: 300 })
                .catch(() => null)) || (await price.innerText())
            ).replace(/\s+/g, " ")
          )
          .toContain("99 ⭐");
      }
    }
    // Classic keeps the text it had.
    await page.goto(
      "/demo/runtime/home?mock=depleted&checkout_layout=classic&checkout_case=stars-package"
    );
    await page.locator('[data-webapp-action="open-regular-topup"]:visible').first().click();
    await expect(page.locator(".webapp-topup-dialog .option-row").first()).toContainText("0 ₽");
  });
});

test.describe("two columns", () => {
  const total = (window: Locator) => window.locator(".co-order .co-total");

  test.beforeEach(async ({ page }) => {
    await page.setViewportSize(DESKTOP);
  });

  test("a paid tariff change ends with the total, a free one with the button", async ({ page }) => {
    const sticky = patch({
      based_on: "showcase",
      scenarios: {
        tariff_change: {
          blocks: [
            { type: "header", view: "center" },
            { type: "tariffs", view: "pair", show: ["image", "description"] },
            { type: "strategy", view: "tiles" },
            { type: "methods", view: "tiles" },
            { type: "summary", view: "sticky" },
          ],
        },
      },
    });
    for (const layout of ["showcase", sticky]) {
      const window = await openChange(page, layout);
      await expect(window).toHaveAttribute("data-window", "wide");
      await expect(window.locator(".co-order-head")).toContainText("Премиум");
      await expect(total(window)).toContainText("Итого");
      await expect(total(window).locator("number-flow-svelte")).toHaveAttribute(
        "aria-label",
        /^114\s₽$/
      );
      await expect(payButton(window)).toHaveText(/^\s*Доплатить\s*$/);
      await expect(payButton(window).locator("svg")).toHaveCount(0);
      await payButton(window).click();
      const confirm = page.locator(".webapp-tariff-change-confirm-dialog");
      await expect(confirm).toContainText("Будет создана оплата на 114 ₽");
      await confirm.getByRole("button", { name: "Отмена" }).click();
      await radio(block(window, "strategy"), /Без доплаты/).click();
      await expect(total(window)).toHaveCount(0);
      await expect(payButton(window)).toHaveText(/^\s*Перейти\s*$/);
    }
  });

  test("with nothing chosen the order says nothing about time or price", async ({ page }) => {
    const empty = await openChange(page, "showcase", "no-targets", "", false);
    await expect(empty).toContainText("Нет доступных вариантов смены тарифа");
    await expect(empty.locator(".co-order-head")).toHaveText("Сменить тариф");
    await expect(total(empty)).toHaveCount(0);
    await expect(empty.locator(".payment-submit-button")).toHaveCount(0);

    const window = await openChange(page, "showcase", "no-change-actions");
    await radio(block(window, "tariffs"), "Базовый").click();
    await expect(window.locator(".co-order-head")).toHaveText("Базовый");
    await expect(total(window)).toHaveCount(0);
  });

  test("an add-on purchase ends with the total, also with a code and from the balance", async ({
    page,
  }) => {
    const window = await openDevices(page, "showcase");
    await radio(block(window, "addons"), /\+3 устройства/).click();
    const sum = total(window);
    await expect(sum.locator("b number-flow-svelte")).toHaveAttribute("aria-label", /^290\s₽$/);
    await expect(payButton(window)).toHaveText(/^\s*Оплатить\s*$/);
    await applyCode(window, "DEMO20");
    await expect(sum.locator("s number-flow-svelte")).toHaveAttribute("aria-label", /^290\s₽$/);
    await expect(sum.locator("b number-flow-svelte")).toHaveAttribute("aria-label", /^232\s₽$/);
    await expect(payButton(window)).toHaveText(/^\s*Оплатить\s*$/);
    await block(window, "balance").getByRole("switch").click();
    await expect(sum.locator("s")).toHaveText(/232\s₽/);
    await expect(sum.locator("b")).toHaveText(/^\d+(\.\d+)?\s₽$/);
    expect(await sentBy(page, payButton(window))).toMatchObject({
      device_count: 3,
      promo_code: "DEMO20",
    });
  });

  test("paying with days has no sum, the button keeps the days", async ({ page }) => {
    const window = await openDevices(page, "showcase", "", "&subscription_days=eligible");
    await radio(block(window, "methods"), "Оплатить днями подписки").click();
    await expect(total(window)).toHaveCount(0);
    await expect(payButton(window)).toHaveText(/^\s*Списать 4 дн\.\s*$/);
  });
});

test("the result of an add-on purchase stands above the card that rows share", async ({ page }) => {
  const window = await openDevices(page, "compact");
  await expect(window.locator(".co-row-group .co-addon-stepper")).toBeVisible();
  await expect(window.locator(".co-row-group .co-result")).toHaveCount(0);
  // Read in one frame: the window itself may still be sliding in.
  const [gap, shift] = await window.evaluate((node) => {
    const result = node.querySelector(".co-result")!.getBoundingClientRect();
    const card = node.querySelector(".co-row-group")!.getBoundingClientRect();
    return [card.top - result.bottom, result.left + result.right - card.left - card.right];
  });
  expect(gap).toBeGreaterThanOrEqual(0);
  expect(Math.abs(shift)).toBeLessThan(2);
});

test.describe("template settings", () => {
  const rolls = (target: Locator) =>
    target.evaluate((node) => (node as unknown as { animated: boolean }).animated);

  test("new numbers roll only where the template lets them", async ({ page }) => {
    const still = [{ animate_values: false }, { motion: "none" }];
    for (const [settings, expected] of [
      [{}, true],
      ...still.map((item) => [item, false] as const),
    ] as const) {
      const layout = patch({ based_on: "showcase", ...settings });
      const change = await openChange(page, layout);
      const becomes = block(change, "compare").locator(".co-change-to number-flow-svelte").first();
      expect(await rolls(becomes)).toBe(expected);
      const devices = await openDevices(page, layout);
      expect(await rolls(devices.locator(".co-result number-flow-svelte"))).toBe(expected);
      const topup = await openTopup(page, layout);
      expect(await rolls(topup.locator(".co-sum-roll number-flow-svelte"))).toBe(expected);
      expect(await rolls(topup.locator(".co-sum-after number-flow-svelte"))).toBe(expected);
    }
  });

  test("choices tick once, a press on pay taps", async ({ page }) => {
    await page.addInitScript(() => {
      const ticks: string[] = [];
      const haptic = {
        selectionChanged: () => ticks.push("tick"),
        impactOccurred: () => ticks.push("tap"),
      };
      Object.assign(window, {
        checkoutTicks: ticks,
        Telegram: {
          WebApp: {
            initData: "demo",
            platform: "ios",
            isVersionAtLeast: () => true,
            HapticFeedback: haptic,
          },
        },
      });
    });
    const ticks = () =>
      page.evaluate(() =>
        (window as unknown as { checkoutTicks: string[] }).checkoutTicks.splice(0)
      );
    const layout = patch({ based_on: "showcase", haptics: "light" });
    const change = await openChange(page, layout);
    await ticks();
    for (const target of [
      radio(block(change, "tariffs"), "Базовый"),
      radio(block(change, "tariffs"), "Премиум"),
      radio(block(change, "strategy"), /Без доплаты/),
    ]) {
      await target.click();
      expect((await ticks()).length).toBe(1);
      // The same choice again says nothing.
      await target.click();
      expect(await ticks()).toEqual([]);
    }
    const devices = await openDevices(page, layout);
    await ticks();
    await radio(block(devices, "addons"), /\+3/).click();
    expect((await ticks()).length).toBe(1);
    const topup = await openTopup(page, layout);
    await ticks();
    await topup.getByRole("button", { name: /^\+500\s₽$/ }).click();
    expect((await ticks()).length).toBe(1);
  });

  test("the editor preview draws the same screens without paying", async ({ page }) => {
    const sampleDay = await sampleCalendar(page);
    const preview = page.locator(".checkout-layout-preview");
    const openPreview = (layout: string, scenario: string) =>
      page.goto(`/demo/runtime/app/?checkout_preview=${layout}&scenario=${scenario}`);
    await openPreview("showcase", "tariff_change");
    await expect(preview.locator(".co-pair-card")).toHaveCount(2);
    await expect(preview.locator(".co-change")).toHaveCount(3);
    await openPreview("showcase", "addon");
    await expect(preview.locator(".co-place.is-owned")).toHaveCount(3);
    await radio(preview, /\+3 устройства/).click();
    await expect(preview.locator(".co-place.is-added")).toHaveCount(3);
    await expect(preview.locator(".co-bar-copy")).toContainText(`до ${sampleDay()}`);
    await openPreview("compact", "addon");
    await expect(preview.locator(".co-result")).toBeVisible();
    await openPreview("showcase", "balance_topup");
    await preview.getByRole("textbox", { name: "Сумма пополнения" }).fill("700");
    await expect(preview.locator(".co-sum-after number-flow-svelte")).toHaveAttribute(
      "aria-label",
      /^1\s950\s₽$/
    );
    await payButton(preview).click();
    expect(
      await page.evaluate(() => (window as unknown as { checkoutOpened: string[] }).checkoutOpened)
    ).toEqual([]);
  });
});
