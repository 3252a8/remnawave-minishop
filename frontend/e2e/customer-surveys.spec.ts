import { expect, test } from "@playwright/test";

test("customers can dismiss ordinary home banners while critical announcements remain visible", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const items = (["info", "danger"] as const).map((tone, index) => ({
      id: index + 1,
      enabled: true,
      tone,
      audience_targets: [],
      texts: {
        ru: { title: tone === "danger" ? "Срочное предупреждение" : "Плановые работы", body: "" },
      },
    }));
    localStorage.setItem("minishop-demo-home-banners-v1", JSON.stringify(items));
  });
  await page.goto("/demo/runtime/home?survey_preview=1");
  const notice = page.getByRole("article").filter({ hasText: "Плановые работы" });
  const critical = page.getByRole("article").filter({ hasText: "Срочное предупреждение" });
  const quick = page.locator('[data-survey-id="1"]');
  await expect(critical).toBeVisible();
  await expect(critical.getByRole("button", { name: "Скрыть баннер" })).toHaveCount(0);
  const dismiss = notice.getByRole("button", { name: "Скрыть баннер", exact: true });
  const corner = await dismiss.evaluate((button) => {
    const banner = button.closest("article")!.getBoundingClientRect();
    const target = button.getBoundingClientRect();
    return { top: target.top - banner.top, right: banner.right - target.right };
  });
  expect(corner.top).toBeLessThanOrEqual(2);
  expect(corner.right).toBeLessThanOrEqual(2);
  await dismiss.click();
  await expect(notice).toHaveCount(0);
  await quick.getByRole("button", { name: "Скрыть баннер опроса" }).click();
  await expect(quick).toHaveCount(0);
  await page.reload();
  await expect(critical).toBeVisible();
  await expect(notice).toHaveCount(0);
  await expect(quick).toHaveCount(0);
  await page.goto("/demo/runtime/home/surveys?survey=1&survey_preview=1");
  await expect(page.getByRole("radio", { name: "В Telegram" })).toBeVisible();
});

test("admin can manage completed banners and close an active survey", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 900 });
  const query = "?survey_preview=1";
  await page.goto("/demo/runtime/admin/surveys" + query);
  await page.locator('[data-admin-action="create-surveys"]').click();
  const setting = page.getByRole("switch", { name: "Скрывать баннер после ответа" });
  await expect(setting).toBeChecked();
  await page.goto("/demo/runtime/admin/surveys" + query);
  const previewButton = page.getByRole("button", {
    name: "Предпросмотр «Как удобнее узнавать об обновлениях?»",
  });
  await previewButton.click();
  const preview = page.getByRole("dialog", { name: "Предпросмотр" });
  await expect(preview.getByText("Награда за ответ: +3 дня подписки")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(preview).toBeHidden();
  const survey = page.getByRole("row", { name: /Ваш опыт использования сервиса/ });
  const response = survey.getByRole("button", { name: /^Результаты/ });
  await expect(response).toHaveText("23 из 75");
  expect(
    await survey.evaluate((row) => {
      const status = row.querySelector(".admin-badge")!.getBoundingClientRect();
      const answers = row.querySelector(".survey-results-link")!.getBoundingClientRect();
      return status.right <= answers.left;
    })
  ).toBe(true);
  await survey.getByRole("button", { name: /Настройки опроса/ }).click();
  await expect(setting).not.toBeChecked();
  await setting.click();
  await page.getByRole("button", { name: "Сохранить опрос" }).click();
  await survey.getByRole("button", { name: /Настройки опроса/ }).click();
  await expect(setting).toBeChecked();
  const results = page.getByRole("region", { name: "Результаты", exact: true });
  await expect(results.getByText("Телефон", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "К списку опросов" }).click();
  await response.click();
  await expect(results).toBeVisible();
  await expect(results).toBeFocused();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const close = results.getByRole("button", { name: "Завершить опрос", exact: true });
  await close.click();
  const confirmation = page.getByRole("dialog", { name: "Завершить опрос?" });
  await confirmation.getByRole("button", { name: "Отмена" }).click();
  await expect(confirmation).toBeHidden();
  await expect(close).toBeVisible();
  await close.click();
  await confirmation.getByRole("button", { name: "Завершить опрос", exact: true }).click();
  await expect(results.getByText("Завершён", { exact: true })).toBeVisible();
  await expect(results.getByText("Телефон", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "К списку опросов" }).click();
  await expect(survey.getByText("Завершён", { exact: true })).toBeVisible();
  await expect(response).toHaveText("23 из 75");
  await page.goto("/demo/runtime/home" + query);
  await expect(page.locator('[data-survey-id="1"]')).toBeVisible();
  await expect(page.locator('[data-survey-id="2"]')).toHaveCount(0);
  await page.goto("/demo/runtime/home/surveys" + query + "&survey=2");
  const ended = page.getByRole("dialog", { name: "Опрос уже завершён." });
  await expect(ended).toBeVisible();
  await expect(page).toHaveURL(/\/home\/?(?:\?.*)?$/);
  await ended.getByRole("button", { name: "ОК", exact: true }).click();
  await expect(ended).toBeHidden();
  await expect(page.getByRole("radio")).toHaveCount(0);
});

test("cash survey answers update the home wallet once, including after a multi-step survey", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const key = "minishop-demo-surveys-v2";
    if (sessionStorage.getItem(key)) return;
    const qs = [
      { question: "Как вы читаете руководство?", options: ["В браузере", "В приложении"] },
      { question: "Какие инструкции добавить?", options: ["Для телефона", "Для компьютера"] },
    ];
    const surveys = [1, 2].map((steps) => ({
      id: steps,
      question: steps === 1 ? qs[0].question : "О руководстве",
      options: qs[0].options,
      questions: qs.slice(0, steps),
      appearance: { tone: "info", color: "", icon: "", customEmojiId: "" },
      amount_minor: steps === 1 ? 12550 : 1025,
      currency: "RUB",
      mode: "instant",
      days: steps === 1 ? 50 : 0,
      regular_gb: steps === 1 ? 1.25 : 0,
      premium_gb: steps === 1 ? 2 : 0,
      closed: false,
      hide_answered_banner: steps === 2,
      choice: null,
      promo_code: null,
      progress: [],
      sent: 1,
      answers: [0, 0],
      results: qs.slice(0, steps).map(() => [0, 0]),
      targets: ["all"],
      enrolled: true,
    }));
    sessionStorage.setItem(key, JSON.stringify(surveys));
  });
  await page.goto("/demo/runtime/home?mock=user-balance");
  const balance = page.locator(".home-balance-summary strong");
  const completion = page.getByRole("dialog", { name: "Спасибо за участие в опросе" });
  await expect(balance).toHaveText(/1\s?284[.,]50/);
  const quick = page.locator('[data-survey-id="1"]');
  await expect(quick.locator('[data-slot="badge"]')).toHaveText(
    /Награда за ответ: \+50 дней подписки.*\+1\.25 ГБ обычного трафика.*\+2 ГБ премиум-трафика.*\+125[.,]50.*на баланс/
  );
  await quick.getByRole("button", { name: "В браузере" }).click();
  await expect(completion.getByRole("listitem")).toHaveText([
    "+50 дней подписки",
    "+1.25 ГБ обычного трафика",
    "+2 ГБ премиум-трафика",
    /\+125[.,]50.*на баланс/,
  ]);
  await completion.getByRole("button", { name: "ОК", exact: true }).click();
  await expect(quick.locator('[data-slot="badge"]')).toHaveText(
    /^\+50 дней подписки.*\+1\.25 ГБ обычного трафика.*\+2 ГБ премиум-трафика.*\+125[.,]50.*на баланс$/
  );
  await expect(quick.locator('[data-slot="badge"]')).toHaveClass(/admin-cn-badge-success/);
  await expect(quick).not.toContainText("В браузере");
  await quick.getByRole("button", { name: "Скрыть баннер опроса" }).click();
  await expect(quick).toHaveCount(0);
  await expect(balance).toHaveText(/^1\s?410(?:[.,]00)?\s?₽$/);
  const series = page.locator('[data-survey-id="2"]');
  await series.getByRole("button", { name: "Начать опрос" }).click();
  await page.getByRole("radio", { name: "В приложении" }).check();
  await page.getByRole("button", { name: "Дальше" }).click();
  await page.getByRole("radio", { name: "Для компьютера" }).check();
  await page.getByRole("button", { name: "Завершить опрос" }).click();
  await expect(completion.getByRole("listitem")).toHaveText(/10[.,]25.*на баланс/);
  await completion.getByRole("button", { name: "ОК", exact: true }).click();
  await expect(page.getByText(/\+10[.,]25.*на баланс/)).toBeVisible();
  await page.getByRole("button", { name: "На главную", exact: true }).last().click();
  await expect(balance).toHaveText(/1\s?420[.,]25/);
  await page.reload();
  await expect(balance).toHaveText(/1\s?420[.,]25/);
  await expect(quick).toHaveCount(0);
  await expect(series).toHaveCount(0);
});

for (const width of [390, 1440]) {
  test(`customer can answer on home and resume a survey at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/home?survey_preview=1");
    const quick = page.locator('[data-survey-id="1"]');
    const completion = page.getByRole("dialog", { name: "Спасибо за участие в опросе" });
    await quick.getByRole("button", { name: "В Telegram", exact: true }).click();
    await expect(completion.getByRole("heading", { name: "Бонус начислен" })).toBeVisible();
    await expect(completion.getByRole("listitem")).toHaveText("+3 дня подписки");
    await completion.getByRole("button", { name: "ОК", exact: true }).click();
    await expect(quick.getByRole("status")).toContainText("+3 дня подписки");
    const invitation = page.locator('[data-survey-id="2"]');
    const homeDocument = await page.evaluate(() => performance.timeOrigin);
    await invitation.getByRole("button", { name: "Начать опрос" }).click();
    await expect(page).toHaveURL(/\/surveys\/?\?/);
    const next = page.getByRole("button", { name: "Дальше" });
    await expect(next).toBeDisabled();
    expect(await page.evaluate(() => performance.timeOrigin)).toBe(homeDocument);
    await page.getByRole("radio", { name: "Телефон" }).check();
    await next.click();
    await expect(page.getByText("Вопрос 2 из 2")).toBeVisible();
    await page.reload();
    await expect(page.getByText("Вопрос 2 из 2")).toBeVisible();
    await page.getByRole("radio", { name: "Установку" }).check();
    await page.getByRole("button", { name: "Завершить опрос" }).click();
    const promoHeading = completion.getByRole("heading", {
      name: "После активации промокода: +7 дней подписки",
    });
    await expect(promoHeading.locator('[data-slot="badge"]')).toHaveClass(/admin-cn-badge-success/);
    await expect(completion.getByRole("textbox", { name: "Промокод" })).toHaveValue(
      "DEMO-SURVEY-2"
    );
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    await completion.getByRole("button", { name: "Копировать", exact: true }).click();
    await expect(completion.getByRole("button", { name: "Скопировано" })).toBeVisible();
    await expect
      .poll(() => page.evaluate(() => navigator.clipboard.readText()))
      .toBe("DEMO-SURVEY-2");
    await completion.getByRole("button", { name: "Активировать промокод" }).click();
    const activation = page.getByRole("dialog", { name: "Промокод активирован", exact: true });
    await expect(activation).toContainText("DEMO-SURVEY-2");
    await activation.getByRole("button", { name: "ОК", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Спасибо за участие в опросе" })).toBeVisible();
    await page.reload();
    await expect(completion).toBeHidden();
    await expect(page.getByRole("textbox", { name: "Промокод" })).toHaveValue("DEMO-SURVEY-2");
    await expect(page.getByText("После активации промокода: +7 дней подписки")).toBeVisible();
    await page.getByRole("button", { name: "На главную", exact: true }).last().click();
    await expect(invitation.getByRole("status")).toContainText("Спасибо за участие");
  });
}
