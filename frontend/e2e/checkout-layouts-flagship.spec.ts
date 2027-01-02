import { expect, test, type Locator, type Page } from "@playwright/test";
import { copyTemplate, sampleCalendar } from "./checkoutEditor";

// The mechanics the flagship showcase is made of. None of them belongs to it
// alone: the same options are checked in other templates and windows too.
// Special customers come from `?checkout_case=` (previewMock/checkoutCases.ts).

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 832 };

const patch = (layout: Record<string, unknown>) => encodeURIComponent(JSON.stringify(layout));

type Options = { mock?: string; cases?: string; query?: string; action?: string };

async function openCheckout(page: Page, layout: string, options: Options = {}): Promise<Locator> {
  const { mock = "checkout-tariffs", cases = "", query = "", action = "open-payment" } = options;
  const extra = `${cases ? `&checkout_case=${cases}` : ""}${query ? `&${query}` : ""}`;
  await page.goto(`/demo/runtime/home?mock=${mock}&checkout_layout=${layout}${extra}`);
  await page.locator(`[data-webapp-action="${action}"]:visible`).first().click();
  const window = page.locator(".checkout");
  await expect(window).toBeVisible();
  return window;
}

async function openGift(page: Page, layout: string, query = ""): Promise<Locator> {
  await page.goto(
    `/demo/runtime/invite?mock=checkout-tariffs-renewal&checkout_layout=${layout}${query}`
  );
  await page.getByRole("button", { name: "Подарить" }).first().click();
  const window = page.locator('.checkout[data-scenario="gift"]');
  await expect(window).toBeVisible();
  return window;
}

const block = (window: Locator, type: string) =>
  window.locator(`.checkout-block[data-block="${type}"]`);
const pay = (window: Locator) => window.locator(".payment-submit-button");
const bar = (window: Locator) => window.locator(".dialog-footer .co-bar-copy");

/** Nothing sticks out sideways and nothing covers the pay button. */
async function expectTidy(page: Page, window: Locator): Promise<void> {
  const report = await window.evaluate((card) => {
    const frame = card.getBoundingClientRect();
    const viewport = card.querySelector(".scroll-area__viewport")!;
    const button = card.querySelector(".payment-submit-button")!;
    const box = button.getBoundingClientRect();
    const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
    return {
      sideways: viewport.scrollWidth - viewport.clientWidth,
      inside: box.left >= frame.left && box.right <= frame.right + 0.5,
      onScreen: box.top >= 0 && box.bottom <= innerHeight,
      reachable: Boolean(hit && button.contains(hit)),
    };
  });
  expect(report).toEqual({ sideways: 0, inside: true, onScreen: true, reachable: true });
}

test.describe("window", () => {
  test("the light takes the tariff's colour in every window and nowhere unasked", async ({
    page,
  }) => {
    await page.setViewportSize(PHONE);
    for (const phone of ["page", "sheet", "center"]) {
      const layout = patch({ based_on: "compact", backdrop: "tariff", window: { phone } });
      const window = await openCheckout(page, layout);
      const light = window.locator(".co-backdrop");
      await expect(light).toHaveCount(1);
      const before = await light.evaluate((node) => getComputedStyle(node).backgroundImage);
      await window.getByRole("radio", { name: "Премиум" }).click();
      // The old colour fades out under the new one.
      await expect(light).toHaveCount(1);
      await expect
        .poll(() => light.evaluate((node) => getComputedStyle(node).backgroundImage))
        .not.toBe(before);
      expect(await light.evaluate((node) => getComputedStyle(node).pointerEvents)).toBe("none");
      await expectTidy(page, window);
    }
    const plain = await openCheckout(page, "compact");
    await expect(plain.locator(".co-backdrop")).toHaveCount(0);
  });

  test("a centred title is in the middle with a way back, a cross, or both", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const header = [{ type: "header", view: "center" }];
    const rest = ["tariffs", "periods", "methods"].map((type) => ({ type }));
    const blocks = [...header, ...rest, { type: "summary", view: "bar" }];
    for (const [phone, flow] of [
      ["page", "single"],
      ["sheet", "single"],
      ["sheet", "steps"],
      ["page", "steps"],
    ]) {
      const window = await openCheckout(
        page,
        patch({ based_on: "compact", window: { phone }, flow, blocks })
      );
      if (flow === "steps") {
        await pay(window).click();
        await expect(window.locator(".co-subtitle")).toContainText("Шаг 2 из 3");
      }
      const off = await window.evaluate((card) => {
        const title = card.querySelector(".co-title")!.getBoundingClientRect();
        const frame = card.getBoundingClientRect();
        return Math.abs(title.x + title.width / 2 - (frame.x + frame.width / 2));
      });
      expect(off, `${phone} ${flow}`).toBeLessThanOrEqual(1);
    }
  });

  test("the title follows its size in every header view", async ({ page }) => {
    await page.setViewportSize(PHONE);
    for (const [view, sizes] of [
      ["bar", ["17px", "19px", "22px"]],
      ["hero", ["24px", "28px", "34px"]],
      ["center", ["15px", "16px", "17px"]],
    ] as const) {
      const measured = [];
      for (const title of ["s", "m", "l"]) {
        const blocks = [
          { type: "header", view },
          { type: "tariffs", view: "tabs" },
          { type: "periods", view: "list" },
          { type: "methods", view: "row" },
          { type: "summary", view: "sticky" },
        ];
        const typography = { title, price: "m", card_align: "start" };
        const window = await openCheckout(page, patch({ based_on: "compact", blocks, typography }));
        measured.push(
          await window.locator(".co-title").evaluate((node) => getComputedStyle(node).fontSize)
        );
      }
      expect(measured, view).toEqual(sizes);
    }
  });

  test("steps: the bar says what is chosen so far, then what is paid", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openCheckout(page, "steps");
    await expect(bar(window)).toHaveText(/^Стандарт\s*от 147 ₽ за месяц$/);
    await window.locator(".co-tariff-row", { hasText: "Премиум" }).click();
    await expect(bar(window)).toContainText("Премиум");
    await pay(window).click();
    await window.locator(".co-period-row", { hasText: "3 месяца" }).click();
    await expect(bar(window)).toHaveText(/^Премиум · 3.месяца\s*1\s090\s₽ · до \d\d\.\d\d\.\d{4}$/);
    await pay(window).click();
    await expect(window.locator(".co-recap")).toHaveCount(0);
    await expect(bar(window)).toHaveText(/^Премиум · 3.месяца\s*до \d\d\.\d\d\.\d{4}$/);
    await expect(pay(window)).toContainText("Оплатить");
    await expect(pay(window).locator("number-flow-svelte")).toHaveAttribute(
      "aria-label",
      /1\D?090/
    );
  });

  test("two columns: everything at once, the order and its total on the right", async ({
    page,
  }) => {
    await page.setViewportSize(DESKTOP);
    // Steps have no meaning where everything fits.
    const layout = patch({ based_on: "showcase", flow: "steps" });
    const window = await openCheckout(page, layout);
    await expect(window).toHaveAttribute("data-window", "wide");
    await expect(window.locator(".co-progress")).toHaveCount(0);
    const order = window.locator(".co-order");
    await expect(order.locator(".co-order-head")).toContainText("Стандарт · 1 месяц");
    await expect(order.locator(".co-order-head")).toContainText("3 устройства · 150 ГБ в месяц");
    await expect(order.locator(".co-total number-flow-svelte")).toHaveAttribute(
      "aria-label",
      /^190/
    );
    await window.locator(".co-period-tile.is-featured").click();
    await expect(order.locator(".co-total number-flow-svelte")).toHaveAttribute(
      "aria-label",
      /1\D?790/
    );
    await expect(pay(window)).toHaveText("Оплатить");
    await expect(pay(window)).toBeEnabled();

    // Between the columns and back while the browser is resized, with nothing lost.
    await page.setViewportSize({ width: 1000, height: 832 });
    await expect(window).toHaveAttribute("data-window", "center");
    await expect(window).toHaveAttribute("data-flow", "steps");
    await page.setViewportSize(DESKTOP);
    await expect(window).toHaveAttribute("data-window", "wide");
    await expect(window.locator(".co-period-tile.is-featured")).toHaveAttribute(
      "aria-checked",
      "true"
    );
  });

  test("two columns: the pay button stays in sight however long a column is", async ({ page }) => {
    await page.setViewportSize({ width: 1100, height: 620 });
    const text = { ru: "Условия магазина. ".repeat(25) };
    const blocks = [
      { type: "header", view: "center" },
      { type: "tariffs", view: "list", show: ["image", "description", "traffic", "devices"] },
      { type: "periods", view: "list" },
      { type: "addons", view: "stepper" },
      { type: "methods", view: "list" },
      { type: "text", text },
      { type: "promo", view: "field" },
      { type: "summary", view: "bar" },
    ];
    const layout = patch({ based_on: "showcase", blocks });
    const window = await openCheckout(page, layout);
    await expectTidy(page, window);
    const scroll = (top: number) =>
      window
        .locator(".dialog-body-scroll > .scroll-area__viewport")
        .evaluate((node, value) => node.scrollTo(0, value), top);
    await scroll(250);
    await expectTidy(page, window);
    await scroll(9999);
    await expectTidy(page, window);
    // The order scrolls by itself up to its last line.
    const order = window.locator(".co-order");
    await order.evaluate((node) => node.scrollTo(0, node.scrollHeight));
    await expect(order.getByRole("textbox")).toBeInViewport();
    await expectTidy(page, window);
  });
});

test.describe("tariff cards", () => {
  test("limits are big numbers and grow with the chosen add-ons", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const layout = patch({
      based_on: "showcase",
      blocks: [
        { type: "header", view: "center" },
        {
          type: "tariffs",
          view: "carousel",
          show: ["image", "devices", "traffic"],
          figures: true,
          current: "card",
        },
        { type: "periods", view: "featured", badge: "auto" },
        { type: "addons", view: "stepper" },
        { type: "methods", view: "tiles" },
        { type: "summary", view: "bar" },
      ],
    });
    const window = await openCheckout(page, layout, { mock: "checkout-addons" });
    const figures = window.locator(".co-figure");
    await expect(figures).toHaveCount(2);
    await expect(figures.first()).toContainText("устройств");
    await expect(figures.last()).toContainText("ГБ в месяц");
    await expect(window.locator(".co-figure.is-grown")).toHaveCount(0);
    const addons = block(window, "addons");
    await addons.getByRole("group", { name: "Ещё устройства" }).getByLabel("Больше").click();
    await expect(figures.first().locator("number-flow-svelte")).toHaveAttribute("aria-label", "6");
    await expect(figures.first()).toHaveClass(/is-grown/);
    await expect(figures.last()).not.toHaveClass(/is-grown/);
    const colours = await figures
      .locator("b")
      .evaluateAll((items) => items.map((item) => getComputedStyle(item).color));
    expect(colours[0]).not.toBe(colours[1]);
    await addons.getByRole("group", { name: "Ещё устройства" }).getByLabel("Меньше").click();
    await expect(window.locator(".co-figure.is-grown")).toHaveCount(0);
  });

  test("premium traffic is named next to the big numbers and in the rows", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const shown = ["image", "devices", "traffic", "premium"];
    for (const [view, figures] of [
      ["carousel", true],
      ["carousel", false],
      ["grid", true],
      ["list", false],
    ] as const) {
      const blocks = [
        { type: "header", view: "center" },
        { type: "tariffs", view, figures, show: shown },
        { type: "periods", view: "featured", badge: "auto" },
        { type: "methods", view: "tiles" },
        { type: "summary", view: "bar" },
      ];
      const window = await openCheckout(page, patch({ based_on: "showcase", blocks }));
      await expect(window.getByRole("radio", { name: "Премиум" })).toContainText(
        /Премиум-трафик.*: 50\sГБ/
      );
      await expectTidy(page, window);
    }
  });

  test("cards stand in their places from the first frame and slide only to a new one", async ({
    page,
  }) => {
    for (const viewport of [DESKTOP, PHONE]) {
      await page.setViewportSize(viewport);
      await page.goto("/demo/runtime/home?mock=checkout-tariffs&checkout_layout=showcase");
      // Every slide of a card starts with this event, however few frames are drawn.
      await page.evaluate(() => {
        const slides: string[] = [];
        (window as unknown as { __slides: string[] }).__slides = slides;
        document.addEventListener("transitionrun", (event) => {
          const card = (event.target as Element).closest(".co-carousel-card");
          if (card === event.target && event.propertyName === "transform") {
            slides.push(String(card?.getAttribute("aria-label")));
          }
        });
      });
      const slides = () =>
        page.evaluate(() => (window as unknown as { __slides: string[] }).__slides.length);
      await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
      const card = page.getByRole("radio", { name: "Базовый" });
      await expect(card).toBeVisible();
      await page.waitForTimeout(600);
      expect(await slides()).toBe(0);
      await card.focus();
      await page.keyboard.press("ArrowRight");
      await expect.poll(slides).toBeGreaterThan(0);
    }
  });

  test("no limits is an infinity sign with words", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openCheckout(page, "showcase", { cases: "unlimited" });
    const card = window.getByRole("radio", { name: "Премиум" });
    await expect(card.locator(".co-figure b")).toHaveText(["∞", "∞"]);
    await expect(card).toContainText("Без лимита устройств");
    await expect(card).toContainText("Безлимитный трафик");
  });

  test("a tariff without a picture, or with a broken one, gets its emblem", async ({ page }) => {
    await page.setViewportSize(PHONE);
    for (const view of ["carousel", "grid", "list"]) {
      const layout = patch({
        based_on: "showcase",
        tariffs: {
          standard: { accent: "#19e68c", image: "" },
          premium: { accent: "#b18cff", image: "/missing.png" },
        },
        blocks: [
          { type: "header", view: "center" },
          { type: "tariffs", view, show: ["image", "devices"], image_overflow: true },
          { type: "periods", view: "featured", badge: "auto" },
          { type: "methods", view: "tiles" },
          { type: "summary", view: "bar" },
        ],
      });
      await page.route("**/missing.png", (route) => route.fulfill({ status: 404, body: "" }));
      const window = await openCheckout(page, layout);
      for (const [name, letter] of [
        ["Стандарт", "С"],
        ["Премиум", "П"],
      ]) {
        const card = window.getByRole("radio", { name });
        await expect(card.locator(".co-emblem text")).toHaveText(letter);
        await expect(card.locator("img")).toHaveCount(0);
        const size = await card.locator(".co-emblem").boundingBox();
        expect(size!.height).toBeGreaterThan(30);
      }
    }
  });

  test("cards stand side by side where they fit and slide where they do not", async ({ page }) => {
    const visible = (window: Locator) =>
      window
        .locator(".co-carousel-card")
        .evaluateAll(
          (cards) => cards.filter((card) => +getComputedStyle(card).opacity > 0.7).length
        );
    await page.setViewportSize(DESKTOP);
    const wide = await openCheckout(page, "showcase");
    await expect(wide.locator(".co-carousel.is-flat")).toHaveCount(1);
    await expect.poll(() => visible(wide)).toBe(4);
    await expect(wide.locator(".co-carousel-dots")).toHaveCount(0);
    const boxes = await wide.locator(".co-carousel-card").evaluateAll((cards) =>
      cards.map((card) => {
        const { left, right } = card.getBoundingClientRect();
        return { left, right };
      })
    );
    for (let index = 1; index < boxes.length; index += 1) {
      expect(boxes[index].left).toBeGreaterThanOrEqual(boxes[index - 1].right - 0.5);
    }
    await wide.getByRole("radio", { name: "Базовый" }).focus();
    await page.keyboard.press("ArrowRight");
    await expect(wide.locator('.co-carousel-card[aria-checked="true"]')).toBeFocused();

    await page.setViewportSize(PHONE);
    const phone = await openCheckout(page, "showcase");
    await expect(phone.locator(".co-carousel.is-flat")).toHaveCount(0);
    await expect.poll(() => visible(phone)).toBe(1);
    await expectTidy(page, phone);
  });

  test("long names and descriptions make a card taller, never cut it", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    const window = await openCheckout(page, "showcase");
    const name = window.locator(".co-carousel-card.is-active .co-tariff-name");
    await name.evaluate((node) => {
      node.textContent = "Максимальный семейный безлимитный";
    });
    const fits = await window
      .locator(".co-carousel-card.is-active .co-tariff-card")
      .evaluate(
        (card) =>
          card.scrollHeight <= card.clientHeight + 1 && card.scrollWidth <= card.clientWidth + 1
      );
    expect(fits).toBe(true);
    await expectTidy(page, window);
  });
});

test.describe("featured period", () => {
  const layout = (badge: string | number) =>
    patch({
      based_on: "compact",
      blocks: [
        { type: "header" },
        { type: "tariffs", view: "tabs" },
        { type: "periods", view: "featured", badge, per_month: true },
        { type: "methods", view: "tiles" },
        { type: "summary", view: "bar" },
      ],
    });

  test("the best one is wide, says what it saves and comes last", async ({ page }) => {
    await page.setViewportSize(PHONE);
    for (const [cases, count] of [
      ["two-periods", 2],
      ["", 4],
      ["seven-periods", 7],
    ] as const) {
      const window = await openCheckout(page, layout("auto"), { cases });
      const periods = block(window, "periods").getByRole("radio");
      await expect(periods).toHaveCount(count);
      const best = periods.last();
      await expect(best).toHaveClass(/is-featured/);
      await expect(best).toContainText(/−\d+%/);
      await expect(best).toContainText(/в месяц вместо 190 ₽/);
      const widths = await periods.evaluateAll((items) =>
        items.map((item) => item.getBoundingClientRect().width)
      );
      expect(Math.max(...widths)).toBe(widths.at(-1));
      // Arrow keys follow the order on the screen.
      await periods.first().focus();
      await page.keyboard.press("End");
      await expect(best).toBeFocused();
      await expect(best).toHaveAttribute("aria-checked", "true");
      await expectTidy(page, window);
    }
  });

  test("a store without tariffs names the plan it sells", async ({ page }) => {
    for (const viewport of [PHONE, DESKTOP]) {
      await page.setViewportSize(viewport);
      const bought = (window: Locator) =>
        viewport === PHONE ? bar(window) : window.locator(".co-order-head");
      const term = await openCheckout(page, "showcase", { cases: "no-tariffs" });
      await expect(bought(term)).toHaveText(/^1.месяц\s*(Подписка )?до \d\d\.\d\d\.\d{4}$/);
      await block(term, "periods").getByRole("radio").last().click();
      await expect(bought(term)).toContainText(/1.год/);
      const packages = await openCheckout(page, "showcase", { cases: "no-tariff-packages" });
      await expect(bought(packages)).toHaveText(/^50.ГБ\s*$/);
    }
    await page.setViewportSize(PHONE);
    const steps = await openCheckout(page, "steps", { cases: "no-tariff-packages" });
    await expect(bar(steps)).toHaveText(/^50.ГБ\s*250 ₽$/);
  });

  test("without a badge all cards are alike; a fixed badge picks its period", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const plain = await openCheckout(page, layout("none"));
    await expect(plain.locator(".co-period-card")).toHaveCount(4);
    await expect(plain.locator(".co-period-tile")).toHaveCount(0);
    const fixed = await openCheckout(page, layout(6));
    await expect(fixed.locator(".co-period-tile.is-featured")).toContainText("6 месяцев");
    const single = await openCheckout(page, layout("auto"), { mock: "checkout-tariffs-one" });
    await expect(single.locator(".co-period-single")).toContainText("1 месяц");
  });

  test("gigabyte packages and prices in Stars are featured too", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openCheckout(page, layout("auto"), { cases: "traffic" });
    await window.getByRole("radio", { name: "Пакеты" }).click();
    const best = window.locator(".co-period-tile.is-featured");
    await expect(best).toContainText("500 ГБ");
    await expect(best).toContainText(/за ГБ вместо 5 ₽/);
    await expect(block(window, "periods")).not.toContainText(/мес\.|месяц/);

    const stars = await openCheckout(page, layout("auto"), { cases: "stars-only" });
    await stars.getByRole("radio", { name: "Базовый" }).click();
    await expect(stars.locator(".co-period-tile.is-featured")).toContainText("⭐");
    await expect(block(stars, "periods")).not.toContainText("0 ₽");
  });
});

test.describe("renewal", () => {
  test("the customer's tariff shows its term now and after paying", async ({ page }) => {
    const sampleDay = await sampleCalendar(page);
    await page.setViewportSize(PHONE);
    for (const layout of ["showcase", "compact", "steps"]) {
      const window = await openCheckout(page, layout, { mock: "checkout-tariffs-renewal" });
      const own = window.locator(".co-current");
      await expect(own).toHaveClass(layout === "showcase" ? /is-card/ : /is-row/);
      await expect(own.locator(".co-current-name")).toHaveText("Стандарт");
      const dates = own.locator(".co-current-date b");
      await expect(dates.first()).toContainText(sampleDay());
      await expect(dates.last()).toContainText(sampleDay(30));
      await expect(block(window, "limits")).toHaveCount(0);
      await expect(block(window, "tariffs").getByRole("radio")).toHaveCount(0);
      const share = () =>
        own
          .locator(".co-term-bar")
          .evaluate((node) => Number(getComputedStyle(node).getPropertyValue("--co-term-now")));
      // The paid term occupies a smaller share after adding a year instead of a month.
      const before = await share();
      expect(before).toBeGreaterThan(0.1);
      expect(before).toBeLessThanOrEqual(0.9);
      await block(window, "periods").getByRole("radio").last().click();
      await expect(dates.last()).toContainText(sampleDay(365));
      expect(await share()).toBeLessThan(before);
    }
  });

  test("an add-on the tariff does not include is named where it is charged", async ({ page }) => {
    const options = { mock: "checkout-tariffs-renewal", cases: "premium-addon" };
    await page.setViewportSize({ width: 360, height: 800 });
    for (const layout of ["steps", "compact", "showcase"]) {
      const window = await openCheckout(page, layout, options);
      await expect(window.locator(".co-current-facts .is-grown")).toHaveText(/^LTE.*50.ГБ$/);
      await expectTidy(page, window);
    }
    await page.setViewportSize(DESKTOP);
    const wide = await openCheckout(page, "showcase", options);
    await expect(wide.locator(".co-order-head")).toContainText(/150 ГБ в месяц · LTE.*50\sГБ/);
  });

  test("the renewed tariff names every limit, whatever its card is told to show", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    for (const current of ["row", "card"]) {
      const layout = patch({
        based_on: "compact",
        blocks: [
          { type: "header" },
          { type: "tariffs", current, show: ["image"] },
          { type: "periods", view: "list" },
          { type: "methods" },
          { type: "summary", view: "bar" },
        ],
      });
      const window = await openCheckout(page, layout, { mock: "checkout-addons" });
      const own = window.locator(".co-current");
      await expect(own).toContainText("устройств");
      await expect(own).toContainText("ГБ в месяц");
      await expect(own).toContainText(/Премиум-трафик.*: 50\sГБ/);
      const inside = await own.evaluate((card) =>
        [...card.querySelectorAll("b, small, .co-figure > span, .co-current-facts > span")].every(
          (node) => node.getBoundingClientRect().right <= card.getBoundingClientRect().right
        )
      );
      expect(inside).toBe(true);
      await expectTidy(page, window);
    }
  });

  test("a tariff that is no longer sold is replaced by a choice", async ({ page }) => {
    await page.setViewportSize(PHONE);
    for (const layout of ["showcase", "compact"]) {
      const window = await openCheckout(page, layout, {
        mock: "checkout-tariffs-renewal",
        cases: "retired-tariff",
      });
      await expect(window).toHaveAttribute("data-scenario", "renewal");
      await expect(window.locator(".co-current")).toHaveCount(0);
      await expect(block(window, "tariffs").getByRole("radio")).toHaveCount(4);
    }
  });

  test("a subscription without an end promises no new one", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openCheckout(page, "showcase", {
      mock: "checkout-tariffs-renewal",
      cases: "endless",
    });
    await expect(window.locator(".co-current-date")).toHaveCount(1);
    await expect(window.locator(".co-current-date")).toContainText("Навсегда");
    await expect(window.locator(".co-term-bar")).toHaveCount(0);
  });

  test("extra devices can still be left out next to the card", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openCheckout(page, "showcase", {
      mock: "checkout-tariffs-renewal",
      cases: "hwid-renewal",
    });
    const price = pay(window).locator("number-flow-svelte");
    await expect(price).toHaveAttribute("aria-label", /^310/);
    await window.locator(".hwid-renewal-option").getByRole("checkbox").click();
    await expect(price).toHaveAttribute("aria-label", /^190/);
  });
});

test.describe("gift", () => {
  test("by a link or by e-mail, and the address survives a change of mind", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openGift(page, "showcase");
    await expect(window.locator(".co-ribbon").first()).toBeVisible();
    await expect(window.locator(".co-tariff-label")).toHaveCount(0);
    await expect(bar(window)).toContainText("с момента активации");
    const delivery = block(window, "delivery");
    const [link, mail] = [delivery.getByRole("radio").first(), delivery.getByRole("radio").last()];
    await expect(link).toHaveAttribute("aria-checked", "true");
    await expect(delivery.getByRole("textbox")).toHaveCount(0);
    await mail.click();
    const address = delivery.getByRole("textbox", { name: "Email получателя" });
    // An empty address stops the payment, as it always did.
    await pay(window).click();
    await expect(window).toBeVisible();
    expect(await address.evaluate((node: HTMLInputElement) => node.validity.valid)).toBe(false);
    await address.fill("friend@example.test");
    await link.click();
    await expect(address).toHaveCount(0);
    await mail.click();
    await expect(address).toHaveValue("friend@example.test");
    await expectTidy(page, window);
  });

  test("the row keeps the checkbox and the note", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openGift(page, "compact");
    const delivery = block(window, "delivery");
    await expect(delivery).toContainText("ссылку на подарок");
    const byEmail = delivery.getByRole("checkbox", { name: "Отправить подарок по email" });
    await byEmail.click();
    await delivery.getByRole("textbox").fill("friend@example.test");
    await byEmail.click();
    await byEmail.click();
    await expect(delivery.getByRole("textbox")).toHaveValue("friend@example.test");
    // A gift is anonymous until the buyer says otherwise.
    const sender = delivery.getByRole("checkbox", { name: /Показать получателю моё имя/ });
    await expect(sender).not.toBeChecked();
    await sender.click();
    await expect(sender).toBeChecked();
    await expect(window.locator(".co-ribbon")).toHaveCount(0);
  });

  test("a store that sends no letters only explains the link", async ({ page }) => {
    await page.setViewportSize(PHONE);
    for (const layout of ["showcase", "compact"]) {
      const window = await openGift(page, layout, "&gift_demo=no-email");
      const delivery = block(window, "delivery");
      await expect(delivery).toContainText("ссылку на подарок");
      await expect(delivery.getByRole("radio")).toHaveCount(0);
      // Only the name is left to choose, and it does not need a letter.
      await expect(delivery.getByRole("checkbox")).toHaveCount(1);
      await expect(
        delivery.getByRole("checkbox", { name: /Показать получателю моё имя/ })
      ).not.toBeChecked();
    }
  });
});

test.describe("money in the bar and the tiles", () => {
  const renewal = { mock: "checkout-tariffs-renewal" };

  test("a promo code shows the old and the new price everywhere", async ({ page }) => {
    for (const viewport of [PHONE, DESKTOP]) {
      await page.setViewportSize(viewport);
      const window = await openCheckout(page, "showcase", { ...renewal, cases: "suggested-promo" });
      const price = viewport === PHONE ? pay(window) : window.locator(".co-total");
      await expect(price.locator("s number-flow-svelte")).toHaveAttribute("aria-label", /^190/);
      await expect(price.locator("b number-flow-svelte")).toHaveAttribute("aria-label", /^152/);
      await expectTidy(page, window);
    }
  });

  test("a promo code for the whole price leaves zero money, not one Star", async ({ page }) => {
    const labels = (digits: Locator) =>
      digits.evaluateAll((items) => items.map((item) => item.getAttribute("aria-label")));
    for (const [layout, viewport] of [
      ["showcase", PHONE],
      ["showcase", DESKTOP],
      ["compact", PHONE],
      ["steps", PHONE],
    ] as const) {
      await page.setViewportSize(viewport);
      const window = await openCheckout(page, layout, { ...renewal, cases: "free-promo" });
      await expect(block(window, "periods")).not.toContainText("⭐");
      if (layout === "steps") await pay(window).click();
      const price = viewport === PHONE ? pay(window) : window.locator(".co-total");
      // Only with the server's quote in: the window's own estimate was right before, too.
      await page.waitForTimeout(400);
      await expect(pay(window)).toBeEnabled();
      expect(await labels(price.locator("number-flow-svelte"))).toEqual(["190 ₽", "0 ₽"]);
    }
  });

  test("a catalog that repeats a method or a plan still opens and sells", async ({ page }) => {
    await page.setViewportSize(PHONE);
    for (const methods of ["tiles", "list", "row", "grid", "select"]) {
      const blocks = [
        { type: "header" },
        { type: "tariffs", view: "tabs" },
        { type: "periods", view: methods === "select" ? "tiles" : "featured", badge: "auto" },
        { type: "methods", view: methods },
        { type: "summary", view: "bar" },
      ];
      const layout = patch({ based_on: "compact", blocks });
      const window = await openCheckout(page, layout, { cases: "repeats" });
      await expect(pay(window)).toBeEnabled();
      await expect(block(window, "periods").locator("button")).toHaveCount(4);
      if (methods === "tiles" || methods === "list") {
        await expect(block(window, "methods").getByRole("radio")).toHaveCount(3);
      }
    }
  });

  test("a balance that covers everything leaves nothing to choose or pay", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openCheckout(page, "showcase", renewal);
    const balance = block(window, "balance").getByRole("switch").first();
    await balance.click();
    await expect(pay(window)).toHaveText(/Продлить за\s*190 ₽\s*0 ₽/);
    await expect(pay(window)).toBeEnabled();
    // No method is charged: none looks chosen, and none looks like it can be.
    const methods = block(window, "methods").getByRole("radio");
    const look = () =>
      methods.evaluateAll((items) =>
        items.map((item) => [item.getAttribute("aria-checked"), getComputedStyle(item).opacity])
      );
    await expect(methods.first()).toBeDisabled();
    expect(new Set((await look()).map(String))).toEqual(new Set(["false,0.55"]));
    // A year costs more than the balance holds: the rest is still to be paid.
    await window.locator(".co-period-tile.is-featured").click();
    await expect(methods.first()).toHaveAttribute("aria-checked", "true");
    expect((await look())[0]).toEqual(["true", "1"]);
    await expect(pay(window)).toHaveText(/1\s790\s₽\s*1\s428\s₽/);
    await expectTidy(page, window);
  });

  test("a renewal paid from the balance later keeps its own button", async ({ page }) => {
    for (const viewport of [PHONE, DESKTOP]) {
      await page.setViewportSize(viewport);
      const window = await openCheckout(page, "showcase", { mock: "balance-recurring-admin" });
      const later = block(window, "summary").getByRole("button", { name: /^Запланировать/ });
      await expect(later).toHaveCount(0);
      await block(window, "balance").getByRole("switch").first().click();
      await expect(later).toBeVisible();
      await expect(later).toBeInViewport({ ratio: 1 });
      await expectTidy(page, window);
    }
  });

  test("a price the provider sets is named, and missing contacts lock the button", async ({
    page,
  }) => {
    for (const viewport of [PHONE, DESKTOP]) {
      await page.setViewportSize(viewport);
      const window = await openCheckout(page, "showcase", { mock: "balance-recurring-methods" });
      const methods = block(window, "methods");
      const price = viewport === PHONE ? pay(window) : window.locator(".co-total");
      await methods.getByRole("radio", { name: "OxaPay" }).click();
      await expect(price).toContainText("цена задаётся в Tribute");
      await expectTidy(page, window);
      await methods.getByRole("radio", { name: "WATA" }).click();
      await expect(pay(window)).toBeDisabled();
      await methods.locator('input[type="email"]').fill("customer@example.test");
      await methods.locator('input[type="tel"]').fill("+79991234567");
      await expect(pay(window)).toBeEnabled();
    }
  });

  test("before the e-mail is confirmed the price is still named", async ({ page }) => {
    await page.setViewportSize(PHONE);
    const window = await openCheckout(page, "showcase", { mock: "checkout-email" });
    await expect(pay(window)).toHaveText("Продлить");
    await expect(bar(window)).toContainText("190 ₽");
    await pay(window).click();
    await expect(page.locator(".webapp-link-email-dialog")).toBeVisible();

    // Once on every step, not twice.
    const steps = await openCheckout(page, "steps", { mock: "checkout-email" });
    const named = /^Стандарт · 1.мес\.\s*190 ₽ · до \d\d\.\d\d\.\d{4}$/;
    await expect(bar(steps)).toHaveText(named);
    await pay(steps).click();
    await expect(steps.locator(".co-subtitle")).toContainText("Оплата");
    await expect(bar(steps)).toHaveText(named);

    await page.setViewportSize(DESKTOP);
    const wide = await openCheckout(page, "showcase", { mock: "checkout-email" });
    await expect(wide.locator(".co-total")).toContainText("Итого");
    await expect(wide.locator(".co-total number-flow-svelte")).toHaveAttribute(
      "aria-label",
      /^190/
    );
  });

  test("tiles: a locked method stays readable, says why and cannot be picked", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    const window = await openCheckout(page, "showcase", { cases: "locked-method" });
    const methods = block(window, "methods");
    const locked = methods.locator(".co-method-tile", { hasText: "CloudPayments" });
    await expect(locked).toBeDisabled();
    await expect(locked).toContainText(/Минимальная сумма.*5\D?000/);
    await expect(locked.locator("svg.co-tile-lock")).toBeVisible();
    expect(await locked.evaluate((node) => getComputedStyle(node).opacity)).toBe("1");
    const picked = methods.locator('.co-method-tile[aria-checked="true"]');
    await expect(picked).toHaveText("СБП");
    const clipped = await methods
      .locator(".co-tile-title")
      .evaluateAll((titles) =>
        titles
          .filter((title) => title.scrollWidth > title.clientWidth + 1)
          .map((t) => t.textContent)
      );
    expect(clipped).toEqual([]);
  });

  test("many methods are small tiles that keep their look and their places", async ({ page }) => {
    for (const viewport of [{ width: 360, height: 800 }, DESKTOP]) {
      await page.setViewportSize(viewport);
      const window = await openCheckout(page, "showcase", { ...renewal, cases: "many-methods" });
      const tiles = block(window, "methods").locator(".co-method-tiles");
      const places = () =>
        tiles.evaluate((group) => {
          const left = group.getBoundingClientRect().left;
          return [...group.querySelectorAll(".co-method-tile")].map((tile) => {
            const box = tile.getBoundingClientRect();
            const name = tile.querySelector(".co-tile-title")!.textContent;
            return `${name} ${Math.round(box.left - left)} ${Math.round(box.width)}`;
          });
        });
      await expect(tiles).toHaveClass(/is-compact/);
      const card = tiles.getByRole("radio", { name: "CloudPayments" });
      const height = (await card.boundingBox())!.height;
      expect(height).toBeGreaterThanOrEqual(52);
      expect(height).toBeLessThanOrEqual(64);
      const bank = tiles.getByRole("radio", { name: /Банковский перевод/ });
      await expect(bank).toBeDisabled();
      await expect(bank).toContainText(/Минимальная сумма.*500/);
      const before = await places();
      // Two in a row; only what cannot be unlocked here stands apart, at the end.
      expect(before.at(-1)).toMatch(/^Telegram Stars 0 /);

      await window.locator(".co-period-tile.is-featured").click();
      await expect(bank).toBeEnabled();
      expect(await places()).toEqual(before);
      // The balance takes one method away: still the same small tiles.
      await block(window, "balance").getByRole("switch").first().click();
      await expect(tiles.getByRole("radio", { name: "Криптовалюта" })).toHaveCount(0);
      await expect(tiles).toHaveClass(/is-compact/);
      const clipped = await tiles
        .locator(".co-tile-title")
        .evaluateAll((titles) =>
          titles
            .filter((title) => title.scrollWidth > title.clientWidth + 1)
            .map((t) => t.textContent)
        );
      expect(clipped).toEqual([]);
      await expectTidy(page, window);
    }
    const few = await openCheckout(page, "showcase", renewal);
    await expect(few.locator(".co-method-tiles")).not.toHaveClass(/is-compact/);
  });

  test("the editor's preview starts a tariff change from the shop's first target", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1340, height: 900 });
    await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
    const editor = await copyTemplate(page, "Компактный");
    await editor.locator('.cb-rail-item[data-step="tariff_change"]').click();
    // The demo's own first target has the key of a tariff of the shop: nobody chose that one.
    const targets = editor
      .locator(".cb-preview-phone .checkout-block[data-block='tariffs']")
      .getByRole("radio");
    await expect(targets.first()).toBeVisible();
    await expect(targets.first()).toHaveAttribute("aria-checked", "true");
    await targets.last().click();
    await expect(targets.last()).toHaveAttribute("aria-checked", "true");
  });

  test("in the editor's preview every new piece is drawn and alive", async ({ page }) => {
    const sampleDay = await sampleCalendar(page);
    await page.setViewportSize({ width: 1340, height: 900 });
    const preview = page.locator(".checkout-layout-preview");
    const open = (scenario: string, device: string) =>
      page.goto(
        `/demo/runtime/app/?checkout_preview=showcase&scenario=${scenario}&device=${device}`
      );
    await open("renewal", "phone");
    await expect(preview.locator(".co-current.is-card .co-current-date b")).toHaveText([
      sampleDay(),
      sampleDay(30),
    ]);
    await expect(preview.locator(".co-backdrop")).toHaveCount(1);
    await open("gift", "phone");
    await preview.getByRole("radio", { name: /На почту/ }).click();
    await expect(preview.getByRole("textbox", { name: "Email получателя" })).toBeVisible();
    await open("first_purchase", "desktop");
    await expect(
      preview.locator('.checkout[data-window="wide"] .co-order .co-total')
    ).toBeVisible();
    await expect(preview.locator(".co-carousel.is-flat")).toHaveCount(1);
  });
});
