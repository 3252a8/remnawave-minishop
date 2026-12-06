import { expect, test } from "@playwright/test";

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
      days: 0,
      regular_gb: 0,
      premium_gb: 0,
      closed: false,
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
  await quick.getByRole("button", { name: "В браузере" }).click();
  await expect(completion.getByRole("listitem")).toHaveText(/125[.,]50.*на баланс/);
  await completion.getByRole("button", { name: "ОК", exact: true }).click();
  await expect(quick).toContainText(/125[.,]50/);
  await expect(balance).toHaveText(/^1\s?410(?:[.,]00)?\s?₽$/);
  const series = page.locator('[data-survey-id="2"]');
  await series.getByRole("button", { name: "Начать опрос" }).click();
  await page.getByRole("radio", { name: "В приложении" }).check();
  await page.getByRole("button", { name: "Дальше" }).click();
  await page.getByRole("radio", { name: "Для компьютера" }).check();
  await page.getByRole("button", { name: "Завершить опрос" }).click();
  await expect(completion.getByRole("listitem")).toHaveText(/10[.,]25.*на баланс/);
  await completion.getByRole("button", { name: "ОК", exact: true }).click();
  await expect(page.getByText(/На ваш баланс начислено.*10[.,]25/)).toBeVisible();
  await page.getByRole("button", { name: "На главную", exact: true }).last().click();
  await expect(balance).toHaveText(/1\s?420[.,]25/);
  await page.reload();
  await expect(balance).toHaveText(/1\s?420[.,]25/);
  await expect(quick.getByRole("button")).toHaveCount(0);
  await expect(series).toContainText("Спасибо за участие");
});

for (const width of [390, 1440]) {
  test(`customer can answer on home and resume a survey at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/home?survey_preview=1");
    const quick = page.locator('[data-survey-id="1"]');
    const completion = page.getByRole("dialog", { name: "Спасибо за участие в опросе" });
    await quick.getByRole("button", { name: "В Telegram", exact: true }).click();
    await expect(completion.getByRole("heading", { name: "Бонус начислен" })).toBeVisible();
    await expect(completion.getByRole("listitem")).toHaveText("3 дн.");
    await completion.getByRole("button", { name: "ОК", exact: true }).click();
    await expect(quick.getByRole("status")).toContainText("В Telegram");
    const invitation = page.locator('[data-survey-id="2"]');
    await invitation.getByRole("button", { name: "Начать опрос" }).click();
    await expect(page).toHaveURL(/\/surveys\/?\?/);
    const next = page.getByRole("button", { name: "Дальше" });
    await expect(next).toBeDisabled();
    await page.getByRole("radio", { name: "Телефон" }).check();
    await next.click();
    await expect(page.getByText("Вопрос 2 из 2")).toBeVisible();
    await page.reload();
    await expect(page.getByText("Вопрос 2 из 2")).toBeVisible();
    await page.getByRole("radio", { name: "Установку" }).check();
    await page.getByRole("button", { name: "Завершить опрос" }).click();
    const promoHeading = completion.getByRole("heading", {
      name: "Выдан промокод: +7 дней подписки",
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
    await expect(page.getByText("Ваш промокод — DEMO-SURVEY-2")).toBeVisible();
    await page.getByRole("button", { name: "На главную", exact: true }).last().click();
    await expect(invitation.getByRole("status")).toContainText("Спасибо за участие");
  });
}
