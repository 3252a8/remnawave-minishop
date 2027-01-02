import { expect, test } from "@playwright/test";

const token = "F".repeat(43);
const demo = (path: string, state: string, extra = "") =>
  `/demo/runtime${path}?family_demo=${state}&theme_preview=dark${extra}`;

for (const [device, viewport] of [
  ["desktop", { width: 1280, height: 860 }],
  ["mobile", { width: 390, height: 844 }],
] as const) {
  test.describe(device, () => {
    test.use({ viewport });

    test("the owner invites a person, changes the devices and closes the access", async ({
      page,
    }) => {
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(demo("/devices", "empty"));
      await page.locator('[data-part="devices.family"]').click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("button", { name: "Пригласить" }).click();

      const create = dialog.getByRole("button", { name: "Получить ссылку" });
      await expect(create).toBeDisabled();
      await dialog.getByLabel("Имя, его видите только вы").fill("Мама");
      const more = dialog.getByRole("button", { name: "Больше устройств" });
      await more.click();
      await more.click();
      // Two of five devices are in use, so the owner cannot give more than three.
      await expect(more).toBeDisabled();
      await expect(dialog.getByText("Вам остаётся 2 устройства.")).toBeVisible();
      await create.click();

      await expect(dialog.getByRole("heading", { name: "Приглашение: Мама" })).toBeVisible();
      await expect(dialog.getByRole("img", { name: "QR-код приглашения" })).toBeVisible();
      await expect(dialog.getByLabel("Для Telegram")).toHaveValue(/start=family_/);
      await expect(dialog.getByLabel("Для браузера")).toHaveValue(/\?family=/);
      await dialog.getByRole("button", { name: "Отменить приглашение" }).click();
      await expect(dialog.getByRole("button", { name: "Пригласить" })).toBeVisible();

      await page.goto(demo("/devices", "full"));
      await page.locator('[data-part="devices.family"]').click();
      await expect(
        dialog.getByText("На тарифе «Basic» мест для близких: 2. Все заняты.")
      ).toBeVisible();
      await dialog.getByRole("button", { name: /^Мама/ }).click();
      await dialog.getByRole("button", { name: "Меньше устройств" }).click();
      await dialog.getByRole("button", { name: "Сохранить" }).click();
      await expect(dialog.getByText("Занято 1 из 1")).toBeVisible();
      await dialog.getByRole("button", { name: /^Мама/ }).click();
      await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
      await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
      await expect(dialog.getByRole("button", { name: /^Мама/ })).toHaveCount(0);
      expect(errors).toEqual([]);
    });

    test("the code gives way to the person once they have accepted", async ({ page }) => {
      await page.goto(demo("/devices", "accepting"));
      await page.locator('[data-part="devices.family"]').click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("button", { name: /^Мама/ }).click();
      await expect(dialog.getByRole("img", { name: "QR-код приглашения" })).toBeVisible();
      await expect(async () => {
        await page.evaluate(() => window.dispatchEvent(new Event("focus")));
        await expect(dialog.getByRole("heading", { name: "Мама", exact: true })).toBeVisible({
          timeout: 500,
        });
      }).toPass();
      await expect(dialog.getByRole("button", { name: "Отменить приглашение" })).toHaveCount(0);
      await expect(dialog.getByRole("button", { name: "Закрыть доступ" })).toBeVisible();
    });

    test("an invited person chooses among all plans", async ({ page }) => {
      await page.goto(demo("/home", "member"));
      await page.getByRole("button", { name: "Купить свою подписку" }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByText("Стандарт", { exact: true }).first()).toBeVisible();
      const other = dialog.getByText("Plus", { exact: true }).first();
      await other.click();
      await dialog.getByRole("button", { name: "Далее" }).click();
      await dialog.getByRole("button", { name: "К списку тарифов" }).click();
      await expect(other).toBeVisible();
    });

    test("a smaller plan asks who stays and never offers more than fits", async ({ page }) => {
      await page.goto(demo("/devices", "choose"));
      await page.locator('[data-part="devices.family"]').click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("button", { name: "Выбрать, кто останется" }).click();
      const people = dialog.getByRole("checkbox");
      await expect(people).toHaveCount(3);
      await expect(people.nth(0)).toBeChecked();
      await expect(people.nth(2)).not.toBeChecked();
      const keep = dialog.getByRole("button", { name: "Оставить отмеченных" });
      await people.nth(2).click();
      await expect(keep).toBeDisabled();
      await people.nth(0).click();
      await keep.click();
      await expect(dialog.getByRole("button", { name: /^Папа/ })).toBeVisible();
      await expect(dialog.getByRole("button", { name: /^Мама/ })).toHaveCount(0);
    });

    test("an owner whose plan is over can still close the access", async ({ page }) => {
      await page.goto(demo("/devices", "ended"));
      await page.locator('[data-part="devices.family"]').click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("button", { name: /^Мама/ }).click();
      await expect(dialog.getByText(/Ваша подписка закончилась/)).toBeVisible();
      await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
      await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
      await expect(dialog.getByRole("button", { name: /^Мама/ })).toHaveCount(0);
    });

    test("an invited person accepts the link once they are signed in", async ({ page }) => {
      await page.goto(`/demo/runtime/login?mock=auth&theme_preview=dark&family=${token}`);
      await expect(page.getByText("С вами делятся VPN")).toBeVisible();

      await page.goto(demo("/home", "invitation", `&family=${token}`));
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByText("Алексей делится с вами VPN")).toBeVisible();
      await dialog.getByRole("button", { name: "Принять" }).click();
      await expect(dialog.getByRole("heading", { name: "Доступ открыт" })).toBeVisible();
      expect(new URL(page.url()).searchParams.has("family")).toBe(false);
      expect(await page.evaluate(() => localStorage.getItem("minishop.incomingFamily"))).toBeNull();
    });

    test("a lost connection does not cost the person their link", async ({ page }) => {
      await page.goto(demo("/home", "offline", `&family=${token}`));
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByText(/Проверьте связь/)).toBeVisible();
      expect(await page.evaluate(() => localStorage.getItem("minishop.incomingFamily"))).toBe(
        token
      );
      await dialog.getByRole("button", { name: "Повторить" }).click();
      await expect(dialog.getByText("Алексей делится с вами VPN")).toBeVisible();
      await expect(dialog.getByText(/Проверьте связь/)).toHaveCount(0);
    });

    test("a customer with a plan of their own is told why the link does not work", async ({
      page,
    }) => {
      await page.goto(demo("/home", "conflict", `&family=${token}`));
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByText(/У вас есть своя подписка/)).toBeVisible();
      await expect(dialog.getByRole("button", { name: "Принять" })).toHaveCount(0);
    });

    test("the home screen of an invited person does not ask to renew", async ({ page }) => {
      await page.goto(demo("/home", "member"));
      await expect(page.getByRole("button", { name: "Купить свою подписку" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Продлить подписку" })).toHaveCount(0);
      await page.getByRole("button", { name: /^Доступ даёт Алексей/ }).click();
      await expect(page.getByRole("dialog").getByText("Занято 1 из 2")).toBeVisible();

      await page.goto(demo("/home", "paused"));
      await page.getByRole("button", { name: /^Алексей: подписка закончилась/ }).click();
      const paused = page.getByRole("dialog");
      await expect(paused.getByText(/Доступ вернётся сам/)).toBeVisible();
      await expect(paused.getByRole("button", { name: "Отказаться от доступа" })).toBeVisible();
    });

    test("the administrator sees both sides and closes the access", async ({ page }) => {
      await page.goto("/demo/runtime/admin/family?theme_preview=dark");
      await expect(page.getByRole("heading", { name: "Близкие" })).toBeVisible();
      const rows = page.locator(".family-admin tbody tr");
      await expect(rows).toHaveCount(5);
      await rows.first().locator("td").first().getByRole("button").first().click();
      await page.getByRole("tab", { name: "Устройства" }).click();
      const close = page.getByRole("button", { name: "Закрыть доступ" });
      await expect(close).toHaveCount(2);
      await close.first().click();
      await page.getByRole("dialog").getByRole("button", { name: "Закрыть доступ" }).click();
      await expect(close).toHaveCount(1);
    });
  });
}
