import { test, expect, type FrameLocator, type Locator, type Page } from "@playwright/test";

// The theme editor: a theme made from a built-in base, edited with the
// real Mini App as the preview, saved as revisions, rolled back and shown in the shop.
const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

function preview(page: Page): FrameLocator {
  return page.frameLocator(".theme-preview-frame");
}

async function section(page: Page, step: string) {
  await page.locator(`.cb-rail-item[data-step="${step}"]`).click();
  await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", step);
}

async function choose(page: Page, value: string, scope = ".cb-editor-middle") {
  const option = page.locator(`${scope} .cb-option[data-value="${value}"]`).first();
  await option.click();
  await expect(option).toHaveAttribute("aria-pressed", "true");
}

test.describe("theme editor", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("creates a theme, previews its settings, saves, rolls back and activates it", async ({
    page,
  }) => {
    await page.goto(url);
    const library = page.locator(".appearance-library");
    await library.locator("[data-theme-create]").click();
    const create = page.locator(".theme-create-dialog");
    await create.locator('.cb-option[data-value="dark"]').click();
    await create.locator("[data-theme-name]").fill("Night");
    await create.locator("[data-create]").click();

    const editor = page.locator(".cb-editor");
    await expect(editor).toHaveAttribute("data-theme-editor", "night");
    const shell = preview(page).locator(".app-shell");
    await expect(shell).toBeVisible();

    await section(page, "colors");
    const background = () =>
      shell.evaluate((node) => getComputedStyle(node).getPropertyValue("--bg").trim());
    const before = await background();
    await choose(page, "ocean");
    await expect.poll(background).toBe("#06111f");
    await expect(page.locator('.cb-option[data-value="ocean"] strong')).toHaveText("Океан");
    await choose(page, "own");
    await expect.poll(background).toBe(before);

    await section(page, "surface");
    await choose(page, "glass");
    await expect(shell).toHaveAttribute("data-material", "glass");
    await section(page, "buttons");
    await choose(page, "outline");
    await expect(shell).toHaveAttribute("data-button-fill", "outline");
    await section(page, "progress");
    await choose(page, "segments");
    await expect(shell).toHaveAttribute("data-progress", "segments");

    await section(page, "type");
    await choose(page, "serif", '[data-section="type-display"]');
    await expect(shell).toHaveAttribute("data-font-display", "serif");

    // The step inside the blocks: 3 px is the old «compact» density.
    await section(page, "motion");
    await page
      .locator('[data-section="spacing"] .cb-steps')
      .last()
      .locator(".cb-steps-labels button")
      .filter({ hasText: "3 px" })
      .click();
    await expect(shell).toHaveAttribute("data-density", "compact");

    await section(page, "backdrop");
    await choose(page, "light", '[data-section="background"]');
    await expect(shell).toHaveAttribute("data-look-background", "light");

    await section(page, "nav");
    await choose(page, "bar");
    await expect(shell).toHaveAttribute("data-nav", "bar");
    const nav = preview(page).locator(".bottom-nav");
    await expect(nav).toHaveCSS("border-top-left-radius", "0px");

    // The rows of the devices: a view of the list's block.
    await section(page, "devices");
    await page
      .locator('[data-section="screen-order"] .cb-blocks-row[data-block="list"] [data-expand]')
      .first()
      .click();
    await choose(page, "list");
    await expect(
      page.frameLocator(".theme-preview-frame").locator('.screen-cell[data-block="list"]')
    ).toHaveAttribute("data-variant", "list");
    await expect(page.locator(".theme-preview-frame")).toHaveAttribute("data-screen", "devices");

    await section(page, "home");
    await page
      .locator('[data-section="subscription-parts"] .cb-segmented button')
      .filter({ hasText: "Скрыть" })
      .first()
      .click();

    await section(page, "css");
    await page.locator(".theme-css textarea, textarea.theme-css").fill(".app-shell { --own: 1; }");
    await expect(preview(page).locator("style#builder-preview-css")).toHaveCount(1);

    const save = page.locator("[data-save]");
    await save.click();
    await expect(page.locator(".cb-editor-state")).toContainText("версия");
    await expect(save).toBeDisabled();

    await section(page, "nav");
    await choose(page, "island");
    await expect(shell).not.toHaveAttribute("data-nav", /./);
    await save.click();
    await expect(save).toBeDisabled();

    await page.getByRole("button", { name: "История версий" }).click();
    const history = page.locator("[data-history] li");
    await expect(history).toHaveCount(3);
    await page.locator("[data-rollback]").click();
    await expect(page.locator(".cb-editor-state")).toContainText("предыдущая");
    await expect(page.locator('.cb-option[data-value="bar"]')).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    await expect(shell).toHaveAttribute("data-nav", "bar");

    await page.locator("[data-editor-back]").click();
    const card = library.locator('[data-theme-key="night"]');
    await expect(card).toBeVisible();
    await card.getByRole("button", { name: "Активировать" }).click();
    await expect(card).toHaveClass(/active/);

    // The demo keeps its state in memory: the cabinet is opened without a reload.
    await page.getByRole("button", { name: "Кабинет пользователя" }).click();
    const cabinet = page.locator(".app-shell");
    await expect(cabinet).toHaveAttribute("data-material", "glass");
    await expect(cabinet).toHaveAttribute("data-nav", "bar");
  });

  test("background and effects, and the hero of the home screen", async ({ page }) => {
    await page.goto(url);
    await page.locator(".appearance-library [data-theme-create]").click();
    const create = page.locator(".theme-create-dialog");
    await create.locator('.cb-option[data-value="dark"]').click();
    await create.locator("[data-theme-name]").fill("Winter");
    await create.locator("[data-create]").click();
    const shell = preview(page).locator(".app-shell");
    const html = preview(page).locator("html");
    await expect(shell).toBeVisible();

    // The background: a kind shows its own numbers and places.
    await section(page, "backdrop");
    await choose(page, "dots", '[data-section="background"]');
    await expect(shell).toHaveAttribute("data-look-background", "dots");
    const background = page.locator('[data-section="background"]');
    await expect(background.locator('[role="slider"]')).toHaveCount(3);
    await choose(page, "media", '[data-section="background"]');
    await expect(background.locator("[data-media-picker]")).toHaveCount(3);

    // An effect over it, with its shapes and its time.
    const effects = page.locator('[data-section="effects"]');
    await effects.locator("[data-effect-add]").click();
    await expect(html).toHaveAttribute("data-effect-fall", "snow");
    await effects.locator(".cb-segmented button").filter({ hasText: "Сердца" }).click();
    await expect(html).toHaveAttribute("data-effect-fall", "heart");
    await effects.locator(".cb-segmented button").filter({ hasText: "В эти дни" }).click();
    await expect(effects.locator(".theme-effect-date")).toHaveCount(2);
    await effects.locator(".cb-segmented button").filter({ hasText: "Всегда" }).click();
    await effects.getByRole("button", { name: "Удалить эффект 1" }).click();
    await expect(html).not.toHaveAttribute("data-effect-fall", /./);

    // The hero: a block of the order, shown by its eye, set up under its row; and a state
    // of the customer for the preview.
    await section(page, "home");
    await page.locator('[data-toggle="hero"]').click();
    await expect(preview(page).locator('[data-part="home.hero"]')).toBeVisible();
    await page.locator('[data-expand="hero"]').click();
    const hero = page.locator('[data-section="hero"]');
    await choose(page, "picture", '[data-section="hero"]');
    await expect(preview(page).locator('[data-part="home.hero"]')).toHaveAttribute(
      "data-hero",
      "picture"
    );
    // The state of the customer: the one switch over the preview.
    const state = page.locator("[data-preview-state]").getByRole("combobox");
    await state.click();
    await page.getByRole("option", { name: "Закончилась" }).click();
    await expect(html).toHaveAttribute("data-sub", "inactive");
    const frame = preview(page).locator(".home-hero-frame");
    await expect
      .poll(() => frame.evaluate((node) => getComputedStyle(node).filter))
      .toContain("grayscale");

    // The state holds in another section and through its changes.
    await section(page, "shape");
    // «Tags and bars» (pill), the last slider of the corners: 8 px.
    await page
      .locator('[data-section="radius"] .cb-steps')
      .last()
      .locator(".cb-steps-labels button")
      .filter({ hasText: /^8$/ })
      .click();
    await expect(html).toHaveAttribute("data-sub", "inactive");
    await expect
      .poll(() => frame.evaluate((node) => getComputedStyle(node).filter))
      .toContain("grayscale");
    await section(page, "home");
    await expect(state).toContainText("Закончилась");
    await expect(html).toHaveAttribute("data-sub", "inactive");
    // The switch is in no section of its own: the hero's card has no state, «Bars» none.
    await expect(hero.getByRole("combobox")).toHaveCount(0);
    await section(page, "progress");
    await expect(page.locator('[data-section="progress-preview"]')).toHaveCount(0);
    await state.click();
    await page.getByRole("option", { name: "Трафик исчерпан" }).click();
    await expect(html).toHaveAttribute("data-traffic", "depleted");
    // The bar of the traffic is full, the core's own bar too (no look of the bars).
    const bar = preview(page).locator('[data-part="home.traffic"] [data-part="progress"]').first();
    await expect
      .poll(() =>
        bar.evaluate((node) => {
          const fill = node.querySelector("span");
          return fill ? Math.round(fill.getBoundingClientRect().width - node.clientWidth) : null;
        })
      )
      .toBe(0);
    await state.click();
    await page.getByRole("option", { name: "Как в демо" }).click();
    await expect(html).toHaveAttribute("data-sub", "active");
  });

  test("each state of the customer draws the cabinet as that customer sees it", async ({
    page,
  }) => {
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    const app = preview(page);
    const html = app.locator("html");
    const card = app.locator('[data-part="home.subscription"]').first();
    const main = app.locator('[data-part="home.actions"] button').first();
    const state = page.locator("[data-preview-state]").getByRole("combobox");
    const choose = async (name: string) => {
      await state.click();
      await page.getByRole("option", { name }).click();
    };
    await expect(card).toContainText("до 15.05.2037");

    // Ending soon: within a day, the core's «Ending soon!» counting down.
    await choose("Скоро истекает");
    await expect(html).toHaveAttribute("data-sub", "expiring");
    await expect(card).toContainText("Скоро закончится!");
    await expect(card).toContainText("осталось:");
    await expect(card).toHaveClass(/status-card-warning/);
    await expect(main).toHaveText("Установить и настроить");

    // Over: not active, the main button pays; no traffic, no devices.
    await choose("Закончилась");
    await expect(html).toHaveAttribute("data-sub", "inactive");
    await expect(app.locator('[data-part="home.subscription"]')).toHaveCount(0);
    await expect(app.locator(".app-shell")).toContainText("Подписка не активна");
    await expect(main).toHaveText("Оплатить подписку");
    await expect(app.locator('[data-part="home.traffic"]')).toHaveCount(0);
    // It holds on another screen and through an edit.
    await section(page, "devices");
    await expect(app.locator(".devices-inactive-card")).toBeVisible();
    await section(page, "shape");
    await page
      .locator('[data-section="radius"] .cb-steps')
      .first()
      .locator(".cb-steps-labels button")
      .last()
      .click();
    await section(page, "home");
    await expect(html).toHaveAttribute("data-sub", "inactive");
    await expect(main).toHaveText("Оплатить подписку");

    // A trial: the trial's term and traffic.
    await choose("Пробная");
    await expect(html).toHaveAttribute("data-sub", "trial");
    await expect(card).toContainText("Подписка активна");
    await expect(card).not.toContainText("15.05.2037");
    await expect(app.locator('[data-part="home.traffic"]').first()).toContainText("из 10 ГБ");

    // The traffic spent: the bar full, the main button tops it up.
    await choose("Трафик исчерпан");
    await expect(html).toHaveAttribute("data-sub", "active");
    await expect(html).toHaveAttribute("data-traffic", "depleted");
    await expect(main).toHaveText("Добавить трафик");
    await expect(app.locator('[data-part="home.traffic"]').first()).toContainText(
      "150 ГБ из 150 ГБ"
    );

    // The demo's own data again.
    await choose("Как в демо");
    await expect(html).toHaveAttribute("data-sub", "active");
    await expect(html).toHaveAttribute("data-traffic", "ok");
    await expect(card).toContainText("до 15.05.2037");
    await expect(main).toHaveText("Установить и настроить");
  });

  test("a built-in theme is saved as a theme of the shop's own", async ({ page }) => {
    await page.goto(url);
    await page.getByRole("button", { name: "Настроить «ASCII»" }).click();
    const editor = page.locator(".cb-editor");
    await expect(editor).toHaveAttribute("data-builtin", "true");
    await expect(page.locator("[data-builtin-note]")).toBeVisible();
    await expect(preview(page).locator(".app-shell")).toHaveAttribute("data-look-surface", "ascii");
    // Over the whole look of ASCII no fill of buttons is the base's own: any is drawn.
    await section(page, "buttons");
    await expect(page.locator('.cb-option[aria-pressed="true"]')).toHaveCount(0);
    await section(page, "shape");
    // «Tags and bars» (pill), the last slider of the corners: 8 px.
    await page
      .locator('[data-section="radius"] .cb-steps')
      .last()
      .locator(".cb-steps-labels button")
      .filter({ hasText: /^8$/ })
      .click();
    await page.locator("[data-save]").click();
    await expect(editor).toHaveAttribute("data-builtin", "false");
    await expect(editor).not.toHaveAttribute("data-theme-editor", "ascii");
    await expect(page.locator(".cb-editor-state")).toContainText("версия");

    // Its card gets a picture of the home screen itself, not of a shop that is loading:
    // the content of a loading page weighs a few kilobytes.
    await page.locator("[data-editor-back]").click();
    const picture = page
      .locator("article")
      .filter({ hasText: "Моя версия" })
      .locator('img[src^="data:image/png"]');
    await expect(picture).toBeVisible({ timeout: 15_000 });
    expect((await picture.getAttribute("src"))!.length).toBeGreaterThan(60_000);
  });

  test("the samples of the fonts are asked from Google by the owner alone", async ({ page }) => {
    const asked: string[] = [];
    await page.route("https://fonts.googleapis.com/**", (route) => {
      asked.push(route.request().url());
      return route.fulfill({ contentType: "text/css", body: "" });
    });
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    await section(page, "type");
    await expect(page.locator('[data-section="type-ui"]')).toBeVisible();
    expect(asked).toEqual([]);
    await page.locator("[data-font-samples]").click();
    await expect.poll(() => asked.length).toBe(1);
    expect(asked[0]).toContain("Inter");
    await expect(page.locator('[data-section="type-samples"]')).toHaveCount(0);
  });

  test("back during a save leaves the editor once it is saved", async ({ page }) => {
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    await section(page, "shape");
    const slider = page.locator('[data-section="radius"] .cb-steps [role="slider"]').first();
    await slider.focus();
    await page.keyboard.press("End");
    await expect(page.locator("[data-save]")).toBeEnabled();
    // Both at once: the demo saves too fast for two clicks.
    await page.evaluate(() => {
      document.querySelector<HTMLElement>("[data-save]")!.click();
      document.querySelector<HTMLElement>("[data-editor-back]")!.click();
    });
    await expect(page.locator(".cb-editor")).toHaveCount(0);
    // Nothing asked, nothing lost: the theme is in the library.
    await expect(page.locator(".appearance-library")).toContainText("Моя версия «По умолчанию»");
  });

  test("a font of Google and the transparency of the old gear have their places", async ({
    page,
  }) => {
    await page.goto(url);
    await page.getByRole("button", { name: "Настроить «ASCII»" }).click();
    await section(page, "type");
    const field = page.locator('[data-google-font="font_sans"]');
    await field.fill("Comic 2000!");
    await field.press("Enter");
    await expect(page.locator('[data-section="type-google"] [role="alert"]')).toBeVisible();
    await field.fill("Lobster");
    await field.press("Enter");
    await expect(page.locator('[data-section="type-google"] [role="alert"]')).toHaveCount(0);
    const shell = preview(page).locator(".app-shell");
    await expect
      .poll(() => shell.evaluate((node) => getComputedStyle(node).getPropertyValue("--font-sans")))
      .toContain("Lobster");
    await expect(
      preview(page).locator('link[href*="fonts.googleapis.com"][href*="Lobster"]')
    ).toHaveCount(1);

    // The transparency is a number for the theme's own CSS: offered once that reads it.
    await section(page, "surface");
    await expect(page.locator('[data-section="transparency"]')).toHaveCount(0);
    await section(page, "css");
    await expect(page.locator('[data-section="transparency"]')).toHaveCount(0);
    await page
      .locator('[data-section="css"] textarea')
      .fill('[data-part-base="card"] { opacity: var(--theme-transparency); }');
    const transparency = page.locator('[data-section="transparency"] .cb-steps');
    await transparency.locator(".cb-steps-labels button").last().click();
    await expect
      .poll(() =>
        shell.evaluate((node) => getComputedStyle(node).getPropertyValue("--theme-transparency"))
      )
      .toBe("1");

    // The whole CSS goes with one button: asked first, and «Keep it» keeps it.
    const css = page.locator('[data-section="css"] textarea');
    const question = page.getByRole("dialog").filter({ hasText: "Стереть свой CSS?" });
    await page.locator("[data-restore]").click();
    await question.getByRole("button", { name: "Оставить", exact: true }).click();
    await expect(question).toHaveCount(0);
    await expect(css).toHaveValue(/--theme-transparency/);
    await page.locator("[data-restore]").click();
    await question.getByRole("button", { name: "Стереть", exact: true }).click();
    await expect(css).toHaveValue("");
    await expect(page.locator("[data-restore]")).toHaveCount(0);
  });

  test("the logo's size is the theme's, its picture the shop's", async ({ page }) => {
    await page.goto(url);
    await page.getByRole("button", { name: "Настроить «ASCII»" }).click();
    await section(page, "home");
    await page.locator('[data-expand="logo"]').click();
    const logo = page.locator('[data-section="logo"]');
    await expect(logo.locator("[data-logo-upload]")).toBeVisible();
    await expect(logo).toContainText("общая для магазина");
    // The height on a phone: 150 %.
    const height = logo.locator(".cb-steps").first();
    await height.locator(".cb-steps-labels button").filter({ hasText: "150%" }).click();
    const shell = preview(page).locator(".app-shell");
    await expect
      .poll(() =>
        shell.evaluate((node) =>
          getComputedStyle(node).getPropertyValue("--home-logo-scale-mobile").trim()
        )
      )
      .not.toBe("");
    await page.locator("[data-save]").click();
    await expect(page.locator(".cb-editor")).toHaveAttribute("data-builtin", "false");
    await section(page, "home");
    if (!(await page.locator('[data-section="logo"]').isVisible()))
      await page.locator('[data-expand="logo"]').click();
    await expect(
      page.locator('[data-section="logo"] .cb-steps').first().locator("button.is-on")
    ).toHaveText("150%");
  });

  test("«Bonuses» keeps the list of tariffs folded or open, as the shop chose", async ({
    page,
  }) => {
    await page.goto(url);
    await page.getByRole("button", { name: "Настроить «ASCII»" }).click();
    await section(page, "bonuses");
    const app = preview(page);
    await expect(app.locator(".referral-bonus-disclosure")).toHaveCount(1, { timeout: 15000 });
    await page.locator('[data-expand="referrals"]').click();
    const folded = page.getByRole("switch", { name: "Тарифы под строкой условий" });
    await expect(folded).toBeChecked();
    await folded.click();
    // Open: no row of conditions, every tariff at once.
    await expect(app.locator(".referral-bonus-disclosure")).toHaveCount(0);
    await expect(app.locator(".referral-tariff-dropdown").first()).toBeVisible();
    await folded.click();
    await expect(app.locator(".referral-bonus-disclosure")).toHaveCount(1);
  });

  test("the names of a slider's stops never lie over each other", async ({ page }) => {
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(url);
      await page.getByRole("button", { name: "Настроить «ASCII»" }).click();
      await section(page, "shape");
      const button = page.locator('[data-section="radius"] .cb-steps').nth(2);
      await expect(button.locator(".cb-steps-labels button").last()).toBeVisible();
      for (const value of ["0", "24", "999"]) {
        await button.locator(".cb-steps-labels button").first().click();
        if (value !== "0") {
          // «Round» is the last stop, 24 the one before it.
          await button.locator('[role="slider"]').focus();
          await page.keyboard.press("End");
          if (value === "24") await page.keyboard.press("ArrowLeft");
        }
        const boxes = await page
          .locator('[data-section="radius"] .cb-steps-labels')
          .evaluateAll((rows) =>
            rows.map((row) =>
              [...row.querySelectorAll("button")]
                .filter((label) => getComputedStyle(label).visibility !== "hidden")
                .map((label) => {
                  const box = label.getBoundingClientRect();
                  return [box.left, box.right] as const;
                })
            )
          );
        for (const row of boxes) {
          expect(row.length).toBeGreaterThan(1);
          for (let at = 1; at < row.length; at += 1)
            expect(row[at][0], `${width}px, ${value}`).toBeGreaterThanOrEqual(row[at - 1][1]);
        }
      }
      // The chosen name is always seen.
      await expect(button.locator(".cb-steps-labels button.is-on")).toBeVisible();
    }
  });

  test("the preview shows the scheme being edited through every change of the schemes", async ({
    page,
  }) => {
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    await section(page, "colors");
    const shell = preview(page).locator(".app-shell");
    // The frame's own background: bright in the light scheme, dark in the dark one.
    const light = () =>
      shell.evaluate((node) => {
        const [r, g, b] = (getComputedStyle(document.body).backgroundColor.match(/\d+/g) || [])
          .slice(0, 3)
          .map(Number);
        const bright = r + g + b > 384;
        return `${node.classList.contains("theme-variant-light") ? "light" : "dark"}/${bright ? "light" : "dark"}`;
      });
    const scheme = page.locator('[data-section="scheme"]');
    const edited = (name: string) =>
      scheme.locator(".cb-segmented").last().locator("button").filter({ hasText: name }).click();
    const schemes = (name: string) =>
      scheme.locator(".cb-segmented").first().locator("button").filter({ hasText: name }).click();
    const expectScheme = (value: "light" | "dark") =>
      expect.poll(light, { timeout: 10_000 }).toBe(`${value}/${value}`);

    await expectScheme("dark");
    await edited("Светлая");
    await expectScheme("light");
    await edited("Тёмная");
    await expectScheme("dark");
    await schemes("Только светлая");
    await expectScheme("light");
    await schemes("Обе");
    await expectScheme("light");
    // Back to both: the switch of the scheme being edited shows the one being edited.
    await expect(
      scheme.locator(".cb-segmented").last().locator('button[aria-pressed="true"]')
    ).toHaveText("Светлая");
    await edited("Тёмная");
    await expectScheme("dark");
    await edited("Светлая");
    await expectScheme("light");
    await schemes("Только тёмная");
    await expectScheme("dark");
    await schemes("Обе");
    await expectScheme("dark");
    await edited("Светлая");
    await expectScheme("light");
  });

  for (const width of [1440, 1024, 390])
    test(`no name of a choice is cut or alone on its row in any section at ${width}px`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(url);
      await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
      await expect(page.locator('.cb-rail-item[data-step="motion"]')).toBeVisible();
      const steps = await page
        .locator(".cb-rail-item[data-step]")
        .evaluateAll((items) => items.map((item) => item.getAttribute("data-step") || ""));
      const cut = async (where: string) =>
        (
          await page.locator(".cb-editor-middle .cb-segmented").evaluateAll((rows) =>
            rows.flatMap((row) => [
              ...(row.scrollWidth > row.clientWidth + 1 ? ["row"] : []),
              // Even rows: never one choice alone under a fuller row.
              ...(() => {
                const tops = [...row.querySelectorAll(".cb-segment")].map((item) =>
                  Math.round(item.getBoundingClientRect().top)
                );
                const last = tops.filter((top) => top === Math.max(...tops)).length;
                const first = tops.filter((top) => top === Math.min(...tops)).length;
                return last === 1 && first > 1 ? [`alone: ${row.textContent?.trim()}`] : [];
              })(),
              ...[...row.querySelectorAll(".cb-segment")]
                .filter((item) => item.scrollWidth > item.clientWidth + 1)
                .map((item) => item.textContent || ""),
            ])
          )
        ).map((name) => `${where}: ${name}`);
      const problems: string[] = [];
      for (const step of steps) {
        await section(page, step);
        if (step === "home")
          for (const tab of ["order", "buttons", "screen"]) {
            await page.locator(`[data-home-tab="${tab}"]`).click();
            problems.push(...(await cut(`${step}/${tab}`)));
          }
        else problems.push(...(await cut(step)));
        // The light's «Animation»: five choices, only with this background.
        if (step === "backdrop") {
          await page
            .locator('[data-section="background"] .cb-option[data-value="light"]')
            .first()
            .click();
          await expect(
            page.locator(".cb-editor-middle .cb-segment").filter({ hasText: "Дыхание" })
          ).toBeVisible();
          await expect.poll(() => cut("backdrop/light")).toEqual([]);
        }
      }
      expect(steps.length).toBeGreaterThan(15);
      expect(problems).toEqual([]);
    });

  test("buttons have a shadow of their own only when asked, and keep it inside", async ({
    page,
  }) => {
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    const app = preview(page);
    const button = app.locator('[data-part="home.actions"] [data-part-base="button"]').first();
    const shadow = () => button.evaluate((node) => getComputedStyle(node).boxShadow);
    // The cards' shadow: cards get it, buttons do not.
    await section(page, "shape");
    await page.locator('[data-section="shadow"] [role="switch"]').click();
    const card = page.locator('[data-section="shadow"] .cb-steps');
    await card.nth(1).locator(".cb-steps-labels button").filter({ hasText: /^16$/ }).click();
    await expect(preview(page).locator("html")).toHaveAttribute("data-shadow", "own");
    await expect.poll(shadow).toBe("none");
    // Their own: hard, 8 px aside and 16 px down.
    await section(page, "buttons");
    const kinds = page.locator('[data-section="button-shadow"] .cb-segmented button');
    await kinds.filter({ hasText: "Своя" }).click();
    const own = page.locator('[data-section="button-shadow"] .cb-steps');
    await own.nth(0).locator(".cb-steps-labels button").filter({ hasText: /^8$/ }).click();
    await own.nth(1).locator(".cb-steps-labels button").filter({ hasText: /^16$/ }).click();
    await own.nth(2).locator(".cb-steps-labels button").filter({ hasText: /^0$/ }).click();
    await expect.poll(shadow).toContain("8px 16px 0px");
    // The button and its shadow stay inside the block of buttons.
    const inside = () =>
      button.evaluate((node) => {
        const own = node.getBoundingClientRect();
        const block = node.parentElement!.getBoundingClientRect();
        return own.left >= block.left - 0.5 && own.right + 8 <= block.right + 0.5;
      });
    await expect.poll(inside).toBe(true);
    await kinds.filter({ hasText: "Нет" }).click();
    await expect.poll(shadow).toBe("none");
  });

  test("a button of an icon takes neither the frame nor the shadow; a shadow is dark", async ({
    page,
  }) => {
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    const app = preview(page);
    const close = app.locator(".home-banner-dismissal [data-part-base='button']").first();
    const main = app.locator('[data-part="home.actions"] [data-part-base="button"]').first();
    const style = (node: typeof close) =>
      node.evaluate((element) => {
        const css = getComputedStyle(element);
        return { border: css.borderTopWidth, shadow: css.boxShadow };
      });
    const before = await style(close);
    // A frame of 2 px, the cards' shadow, the buttons' shadow as the cards'.
    await section(page, "shape");
    const border = page.locator('[data-section="border"] .cb-steps').first();
    await border.locator(".cb-steps-labels button").filter({ hasText: /^2$/ }).click();
    await page.locator('[data-section="shadow"] [role="switch"]').click();
    const shadow = page.locator('[data-section="shadow"] .cb-steps');
    await shadow.nth(1).locator(".cb-steps-labels button").filter({ hasText: /^8$/ }).click();
    await section(page, "buttons");
    await page
      .locator('[data-section="button-shadow"] .cb-segmented button')
      .filter({ hasText: "Как у карточек" })
      .click();
    await expect.poll(async () => (await style(main)).border).toBe("2px");
    await expect.poll(async () => (await style(main)).shadow).not.toBe("none");
    // The close of the banner stays as the core draws it, inside its banner.
    expect(await style(close)).toEqual(before);
    const inside = await close.evaluate((node) => {
      const own = node.getBoundingClientRect();
      const banner = node
        .closest(".announcement, [data-part-base='card']")!
        .getBoundingClientRect();
      return own.right <= banner.right + 0.5;
    });
    expect(inside).toBe(true);
    // The shadow is black by default; the dark scheme draws it lighter.
    const token = await app
      .locator("html")
      .evaluate((node) => getComputedStyle(node).getPropertyValue("--theme-shadow"));
    expect(token).toContain("#000000");
    const strength = await app
      .locator("html")
      .evaluate((node) =>
        getComputedStyle(node).getPropertyValue("--theme-shadow-strength").trim()
      );
    expect(Number(strength)).toBe(0.6);
  });

  test("a shadow lost on its background says so until its colour or the scheme changes", async ({
    page,
  }) => {
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    const card = page.locator('[data-section="shadow"]');
    const note = card.locator("[data-shadow-faint]");
    const colour = (name: string) =>
      card.locator(".cb-segmented button").filter({ hasText: name }).click();
    await section(page, "shape");
    // No shadow, nothing to say, and no numbers of what is not there.
    await expect(note).toHaveCount(0);
    await expect(card.locator(".cb-steps")).toHaveCount(0);
    await card.locator('[role="switch"]').click();
    const down = card.locator(".cb-steps").nth(1);
    await down.locator(".cb-steps-labels button").filter({ hasText: /^8$/ }).click();
    await expect(note).toHaveText(
      "На этом фоне чёрная тень почти не видна. Выберите акцент или свой цвет."
    );
    await colour("Акцентом");
    await expect(note).toHaveCount(0);
    await colour("Тёмный");
    await expect(note).toBeVisible();
    // The light scheme's background shows a black shadow.
    await section(page, "colors");
    await page
      .locator('[data-section="scheme"] .cb-segmented')
      .last()
      .locator("button")
      .filter({ hasText: "Светлая" })
      .click();
    await section(page, "shape");
    await expect(card.locator(".cb-steps").first()).toBeVisible();
    await expect(note).toHaveCount(0);
  });

  test("one common spacing for every screen; a screen's own wins", async ({ page }) => {
    await page.goto(url);
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    const app = preview(page);
    const gap = () => app.locator(".home-bottom").evaluate((node) => getComputedStyle(node).rowGap);
    // No preset of density: «Spacing and motion» has the sliders.
    await section(page, "motion");
    await expect(page.locator('[data-section="density"]')).toHaveCount(0);
    const card = page.locator('[data-section="spacing"]');
    const common = card.locator(".cb-steps");
    // Unset, the handle stands on the core's value, named so; the least is 0 px.
    const between = common.first().locator('[role="slider"]');
    await expect(between).toHaveAttribute("aria-valuetext", "12 px · как в ядре");
    await expect(common.first().locator(".cb-steps-labels")).toContainText("0 px");
    await expect(card.locator("[data-reset]")).toHaveCount(0);
    await between.focus();
    await page.keyboard.press("End");
    await expect.poll(gap).toBe("40px");
    // «As in the core» takes it back: the home draws its own 10 px again.
    await card.locator("[data-reset]").click();
    await expect.poll(gap).toBe("10px");
    await expect(between).toHaveAttribute("aria-valuetext", "12 px · как в ядре");
    await between.focus();
    await page.keyboard.press("End");
    await expect.poll(gap).toBe("40px");
    // The home screen's own spacing: its sliders start from what it draws.
    await section(page, "home");
    await page.locator('[data-home-tab="screen"]').click();
    const own = page.locator('[data-section="home-spacing"]');
    await own.getByRole("switch").click();
    await expect(own.locator('[role="slider"]').first()).toHaveAttribute("aria-valuetext", "40 px");
    await own.locator('[role="slider"]').first().focus();
    await page.keyboard.press("Home");
    await expect.poll(gap).toBe("0px");
    // Off again: the common spacing.
    await own.getByRole("switch").click();
    await expect.poll(gap).toBe("40px");
  });

  for (const [width, height] of [
    [1440, 900],
    [1440, 1000],
    [1920, 1080],
    [390, 844],
  ]) {
    test(`the page fills the screen of the preview at ${width}×${height}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto(url);
      await page.getByRole("button", { name: "Настроить «Windows 95»" }).click();
      const editor = page.locator(".cb-editor");
      await expect(editor).toBeVisible();
      /** How far each edge of the page is from the inner edge of the device's screen. */
      const gaps = (scope: Locator) =>
        scope.locator(".theme-preview-frame").evaluate((frame) => {
          const screen = frame.parentElement!;
          const box = screen.getBoundingClientRect();
          const drawn = frame.getBoundingClientRect();
          const left = box.left + screen.clientLeft;
          const top = box.top + screen.clientTop;
          return [
            drawn.left - left,
            drawn.top - top,
            drawn.right - (box.right - screen.clientLeft),
            drawn.bottom - (box.bottom - screen.clientTop),
          ].map((gap) => Math.round(Math.abs(gap)));
        });
      const check = async (scope: Locator) => {
        for (const name of ["Телефон", "Компьютер"]) {
          const button = scope.getByRole("button", { name, exact: true });
          await button.click();
          await expect(button).toHaveAttribute("aria-pressed", "true");
          await expect.poll(() => gaps(scope), name).toEqual([0, 0, 0, 0]);
        }
      };
      if (width > 900) {
        await check(editor);
        await editor.locator("[data-preview-large]").click();
        await expect(editor).toHaveAttribute("data-preview", "large");
        await check(editor);
      } else {
        await page.locator("[data-open-preview]").click();
        await check(page.locator(".cb-preview-over"));
      }
    });
  }

  test("the editor fits a phone and shows the preview over the settings", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(url);
    await page.getByRole("button", { name: "Настроить «Windows 95»" }).click();
    await expect(page.locator(".cb-editor")).toBeVisible();
    await section(page, "about");
    const headerHeight = () =>
      page.locator(".cb-editor-head").evaluate((head) => head.getBoundingClientRect().height);
    const before = await headerHeight();
    await page.locator('[data-section="about"] input').fill("Моя версия темы Windows 95");
    const status = page.locator(".cb-editor-state");
    await expect(status).toHaveText("Не сохранено");
    expect(await status.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
    expect(await headerHeight()).toBe(before);
    await page.locator("[data-open-preview]").click();
    const over = page.locator(".cb-preview-over");
    await expect(over).toBeVisible();
    await expect(over.frameLocator(".theme-preview-frame").locator(".app-shell")).toHaveAttribute(
      "data-look-surface",
      "win95"
    );
  });
});
