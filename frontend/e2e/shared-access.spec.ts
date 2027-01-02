import { expect, test, type Page } from "@playwright/test";

const family = "F".repeat(43);
const gift = "G".repeat(43);
const demo = (path: string, state: string, extra = "") =>
  `/demo/runtime${path}?family_demo=${state}&theme_preview=dark${extra}`;
const guest = (link: string) => `/demo/runtime/login?mock=auth&theme_preview=dark&${link}`;
const arrival = (page: Page) => page.locator(".arrival-screen");

for (const [device, viewport] of [
  ["desktop", { width: 1280, height: 860 }],
  ["mobile", { width: 390, height: 844 }],
] as const) {
  test.describe(device, () => {
    test.use({ viewport });

    test("the owner learns what sharing is, invites a person and changes their devices", async ({
      page,
    }) => {
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(demo("/devices", "empty"));
      await page.locator('[data-part="devices.family"]').click();
      await expect(page).toHaveURL(/\/family/);
      const screen = page.locator(".family-screen");
      await expect(screen.getByRole("heading", { name: "Как это работает" })).toBeVisible();
      await expect(screen.getByText("На вашем тарифе 2 места для близких.")).toBeVisible();
      await screen.getByRole("button", { name: "Пригласить" }).click();

      const dialog = page.getByRole("dialog");
      const create = dialog.getByRole("button", { name: "Получить ссылку" });
      await expect(create).toBeDisabled();
      await dialog.getByLabel("Имя, приглашённый его не увидит").fill("Мама");
      const more = dialog.getByRole("button", { name: "Больше устройств" });
      await more.click();
      await more.click();
      // Two of five devices are in use, so the owner cannot give more than three.
      await expect(more).toBeDisabled();
      await expect(dialog.getByText("Вам остаётся 2 устройства.")).toBeVisible();
      await create.click();

      await expect(dialog.getByRole("heading", { name: "Приглашение: Мама" })).toBeVisible();
      await expect(dialog.getByRole("img", { name: "QR-код приглашения" })).toBeVisible();
      // The address of the cabinet comes first; the code and the message follow the choice.
      const link = dialog.getByLabel("Ссылка-приглашение");
      await expect(link).toHaveValue(/\?family=/);
      await dialog.getByRole("button", { name: "В Telegram", exact: true }).click();
      await expect(link).toHaveValue(/start=family_/);
      await dialog.getByRole("button", { name: "Отменить приглашение" }).click();
      await expect(screen.getByRole("heading", { name: "Как это работает" })).toBeVisible();

      await page.goto(demo("/devices", "full"));
      const entry = page.locator('[data-part="devices.family"]');
      await expect(entry).toContainText("Отдано 3 устройства: Мама, Аня");
      await entry.click();
      await expect(screen.getByText(/Свободных мест нет: на вашем тарифе 2 места/)).toBeVisible();
      await screen.getByRole("button", { name: /^Мама/ }).click();
      const save = dialog.getByRole("button", { name: "Сохранить" });
      await expect(save).toBeDisabled();
      await dialog.getByRole("button", { name: "Меньше устройств" }).click();
      await save.click();
      await expect(dialog).toHaveCount(0);
      await expect(screen.getByText("Занято 1 из 1")).toBeVisible();
      await screen.getByRole("button", { name: /^Мама/ }).click();
      await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
      await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
      await expect(screen.getByRole("button", { name: /^Мама/ })).toHaveCount(0);
      expect(errors).toEqual([]);
    });

    test("without a device limit a person has none until the owner sets it", async ({ page }) => {
      await page.goto(demo("/family", "unlimited-empty"));
      const screen = page.locator(".family-screen");
      await expect(screen.getByText(/Лимита устройств нет, поэтому хватит всем/)).toBeVisible();
      await screen.getByRole("button", { name: "Пригласить" }).click();
      const dialog = page.getByRole("dialog");
      await dialog.getByLabel("Имя, приглашённый его не увидит").fill("Мама");
      const limit = dialog.getByRole("checkbox", { name: /Ограничить число устройств/ });
      await expect(limit).not.toBeChecked();
      await expect(dialog.getByRole("button", { name: "Больше устройств" })).toHaveCount(0);
      await dialog.getByRole("button", { name: "Получить ссылку" }).click();
      await expect(dialog.getByRole("heading", { name: "Приглашение: Мама" })).toBeVisible();

      await page.goto(demo("/family", "unlimited"));
      await expect(screen.getByText("Подключено: 4 устройства")).toBeVisible();
      await screen.getByRole("button", { name: /^Мама/ }).click();
      await limit.click();
      await expect(dialog.getByRole("group", { name: "Устройств" })).toContainText("4");
      // Devices in use are not taken away by the limit.
      await expect(dialog.getByRole("button", { name: "Меньше устройств" })).toBeDisabled();
      await dialog.getByRole("button", { name: "Сохранить" }).click();
      await expect(screen.getByText("Занято 4 из 4")).toBeVisible();
    });

    test("the plan sets the most devices of a person and one traffic limit for all", async ({
      page,
    }) => {
      await page.goto(demo("/family", "capped-empty"));
      const screen = page.locator(".family-screen");
      await expect(screen.getByText(/Каждый получит 3 устройства/)).toBeVisible();
      await expect(screen.getByText(/Трафик тарифа общий/)).toBeVisible();
      await screen.getByRole("button", { name: "Пригласить" }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByRole("checkbox", { name: /Ограничить/ })).toHaveCount(0);
      const devices = dialog.getByRole("group", { name: "Устройств" });
      await expect(devices).toContainText("3");
      await expect(dialog.getByRole("button", { name: "Больше устройств" })).toBeDisabled();
      await dialog.getByRole("button", { name: "Меньше устройств" }).click();
      await expect(devices).toContainText("2");

      await page.goto(demo("/family", "member-traffic"));
      await expect(screen.getByText("Трафик общий с владельцем подписки")).toBeVisible();
      await page.goto(`${demo("/home", "invitation-traffic")}&family=${"F".repeat(43)}`);
      await expect(page.getByText("Трафик общий с владельцем подписки")).toBeVisible();
    });

    test("the code gives way to the person once they have accepted", async ({ page }) => {
      await page.goto(demo("/family", "accepting"));
      await page.getByRole("button", { name: /^Мама/ }).click();
      const dialog = page.getByRole("dialog");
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

    test("after a move to a smaller plan the extra people are removed", async ({ page }) => {
      await page.goto(demo("/devices", "excess"));
      const entry = page.locator('[data-part="devices.family"]');
      await expect(entry).toContainText("Уберите лишних до");
      await entry.click();
      const screen = page.locator(".family-screen");
      await expect(screen.getByText("Не хватает места для всех близких")).toBeVisible();
      // Who loses the access is named; the one invited first stays.
      await expect(screen.getByText(/^Доступ закроется/)).toHaveCount(2);
      await expect(screen.getByRole("button", { name: "Пригласить ещё" })).toHaveCount(0);
      const dialog = page.getByRole("dialog");
      for (const name of ["Аня", "Папа"]) {
        await screen.getByRole("button", { name: `Убрать: ${name}` }).click();
        await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
        await expect(screen.getByRole("button", { name: `Убрать: ${name}` })).toHaveCount(0);
      }
      await expect(screen.getByText("Не хватает места для всех близких")).toHaveCount(0);
      await expect(screen.getByRole("button", { name: /^Мама/ })).toBeVisible();
    });

    test("a plan without places leads to one that has them", async ({ page }) => {
      await page.goto(demo("/family", "unavailable"));
      await expect(page.getByText(/На тарифе «Стандарт» нет мест для близких/)).toBeVisible();
      await expect(page.getByText(/Тариф «Plus»: 4 места для близких, 10 устройств/)).toBeVisible();
      await expect(page.getByRole("button", { name: "Пригласить" })).toHaveCount(0);
      await page.getByRole("button", { name: "Сменить тариф" }).click();
      await expect(page.getByRole("dialog")).toBeVisible();

      // An old message may still lead here after the shop has stopped sharing.
      await page.goto("/demo/runtime/family?theme_preview=dark");
      await expect(page.getByText("Сейчас делиться доступом нельзя")).toBeVisible();
      await page.getByRole("button", { name: "На главную" }).click();
      await expect(page).toHaveURL(/\/home/);
    });

    test("what helps depends on what is missing", async ({ page }) => {
      const screen = page.locator(".family-screen");
      await page.goto(demo("/family", "overgiven"));
      await expect(screen.getByText(/Нужно вернуть себе 2 устройства/)).toBeVisible();
      await expect(screen.getByText(/^Отдайте меньше устройств до/)).toBeVisible();
      await expect(screen.getByRole("button", { name: /^Убрать/ })).toHaveCount(0);
      const dialog = page.getByRole("dialog");
      for (const name of [/^Мама/, /^Аня/]) {
        await screen.getByRole("button", { name }).click();
        await dialog.getByRole("button", { name: "Меньше устройств" }).click();
        await dialog.getByRole("button", { name: "Сохранить" }).click();
        await expect(dialog).toHaveCount(0);
      }
      await expect(screen.getByText("Не хватает места для всех близких")).toHaveCount(0);

      await page.goto(demo("/family", "gone"));
      await expect(screen.getByText(/Вашего тарифа больше нет в магазине/)).toBeVisible();
      await expect(screen.getByRole("button", { name: "Выбрать тариф" })).toHaveCount(0);
      await expect(screen.getByText("Занято 1 из 2")).toBeVisible();

      await page.goto(demo("/family", "many"));
      await expect(screen.getByRole("listitem")).toHaveCount(11);
      // One stripe for a person: forty cells would not fit a phone.
      await expect(screen.locator(".family-bar i")).toHaveCount(11);
    });

    test("an owner whose plan is over can still close the access", async ({ page }) => {
      await page.goto(demo("/family", "ended"));
      await expect(page.getByText(/Ваша подписка закончилась/)).toBeVisible();
      await page.getByRole("button", { name: /^Мама/ }).click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
      await dialog.getByRole("button", { name: "Закрыть доступ" }).click();
      await expect(page.getByRole("button", { name: /^Мама/ })).toHaveCount(0);
    });

    test("an invitation is on the whole screen before and after signing in", async ({ page }) => {
      await page.goto(guest(`family=${family}`));
      await expect(page.getByRole("heading", { name: "Алексей делится с вами VPN" })).toBeVisible();
      await expect(page.getByText("2 устройства")).toBeVisible();
      await expect(page.locator("input").first()).toBeVisible();

      await page.goto(demo("/home", "invitation", `&family=${family}`));
      const screen = arrival(page);
      await expect(
        screen.getByRole("heading", { name: "Алексей делится с вами VPN" })
      ).toBeVisible();
      await expect(screen.getByText("Доступ откроется в аккаунте")).toBeVisible();
      await expect(page.getByRole("navigation")).toHaveCount(0);
      await screen.getByRole("button", { name: "Принять" }).click();
      await expect(screen.getByRole("heading", { name: "Доступ открыт" })).toBeVisible();
      expect(new URL(page.url()).searchParams.has("family")).toBe(false);
      expect(await page.evaluate(() => localStorage.getItem("minishop.incomingFamily"))).toBeNull();
      await screen.getByRole("button", { name: "На главную" }).click();
      await expect(screen).toHaveCount(0);
      await expect(page.getByRole("navigation").first()).toBeVisible();
      // The cabinet already knows of the access, without opening it again.
      await expect(page.getByRole("button", { name: /^Доступ даёт Алексей/ })).toBeVisible();
    });

    test("a saved link keeps nobody waiting while the shop does not answer", async ({ page }) => {
      await page.addInitScript(
        (token) => localStorage.setItem("minishop.incomingFamily", token),
        family
      );
      await page.goto(demo("/home", "lost"));
      await expect(page.getByRole("button", { name: /^С вами делятся VPN/ })).toBeVisible();
      await expect(arrival(page)).toHaveCount(0);
      // Asked once, not in a loop: the page of the link never comes back over the home one.
      const returned = await page.evaluate(
        () =>
          new Promise<boolean>((resolve) => {
            const watch = new MutationObserver(() => {
              if (document.querySelector(".arrival-screen")) resolve(true);
            });
            watch.observe(document.body, { childList: true, subtree: true });
            setTimeout(() => resolve(false), 1_000);
          })
      );
      expect(returned).toBe(false);
      await page.getByRole("button", { name: /^С вами делятся VPN/ }).click();
      await expect(arrival(page).getByText(/Проверьте связь/)).toBeVisible();
    });

    test("a put-off invitation waits at home", async ({ page }) => {
      await page.goto(demo("/family", "invitation", `&family=${family}`));
      await arrival(page).getByRole("button", { name: "Позже" }).click();
      await expect(arrival(page)).toHaveCount(0);
      await page.getByRole("button", { name: /^С вами делятся VPN/ }).click();
      await expect(arrival(page).getByRole("button", { name: "Принять" })).toBeVisible();
    });

    test("a lost connection does not cost the person their link", async ({ page }) => {
      await page.goto(demo("/home", "offline", `&family=${family}`));
      const screen = arrival(page);
      await expect(screen.getByText(/Проверьте связь/)).toBeVisible();
      expect(await page.evaluate(() => localStorage.getItem("minishop.incomingFamily"))).toBe(
        family
      );
      await screen.getByRole("button", { name: "Повторить" }).click();
      await expect(
        screen.getByRole("heading", { name: "Алексей делится с вами VPN" })
      ).toBeVisible();
      await expect(screen.getByText(/Проверьте связь/)).toHaveCount(0);
    });

    test("a link that cannot be taken says why and lets the person go on", async ({ page }) => {
      await page.goto(demo("/home", "conflict", `&family=${family}`));
      const screen = arrival(page);
      await expect(screen.getByText(/У вас есть своя подписка/)).toBeVisible();
      await expect(screen.getByRole("button", { name: "Принять" })).toHaveCount(0);
      await screen.getByRole("button", { name: "На главную" }).click();
      await expect(screen).toHaveCount(0);

      await page.goto(guest(`family_demo=used&family=${family}`));
      await expect(
        page.getByRole("heading", { name: "Эта ссылка больше не работает" })
      ).toBeVisible();
      await expect(page.locator("input").first()).toBeVisible();
    });

    test("a gift opens the same way", async ({ page }) => {
      await page.goto(guest(`gift=${gift}`));
      await expect(page.getByRole("heading", { name: "Вам подарили подписку" })).toBeVisible();
      await expect(page.getByText(/Premium\s*на 90/)).toBeVisible();

      // The buyer of this one allowed the name.
      await page.goto(guest(`gift=${"N".repeat(43)}`));
      await expect(page.getByRole("heading", { name: "Анна дарит вам подписку" })).toBeVisible();

      await page.goto(`/demo/runtime/home?theme_preview=dark&gift=${gift}`);
      const screen = arrival(page);
      await expect(screen.getByText("Подарок попадёт в аккаунт")).toBeVisible();
      await screen.getByRole("button", { name: "Активировать подарок" }).click();
      await expect(screen.getByRole("heading", { name: "Подарок активирован" })).toBeVisible();
      await screen.getByRole("button", { name: "Подключить устройство" }).click();
      await expect(page).toHaveURL(/\/install/);
    });

    test("the home screen of an invited person does not ask to renew", async ({ page }) => {
      await page.goto(demo("/home", "member"));
      await expect(page.getByRole("button", { name: "Купить свою подписку" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Продлить подписку" })).toHaveCount(0);
      await page.getByRole("button", { name: /^Доступ даёт Алексей/ }).click();
      await expect(page).toHaveURL(/\/family/);
      await expect(page.getByText("Занято 1 из 2")).toBeVisible();

      await page.goto(demo("/home", "paused"));
      await page.getByRole("button", { name: /^Доступ даёт Алексей.*закончилась/ }).click();
      await expect(page.getByText(/Доступ вернётся сам/)).toBeVisible();
      await page.getByRole("button", { name: "Отказаться от доступа" }).click();
      await expect(
        page.getByRole("dialog").getByRole("heading", { name: "Отказаться от доступа?" })
      ).toBeVisible();
    });

    test("the administrator sees both sides and closes the access", async ({ page }) => {
      await page.goto("/demo/runtime/admin/users?theme_preview=dark");
      await page.getByRole("tab", { name: "Близкие" }).click();
      await expect(page).toHaveURL(/\/admin\/family/);
      await expect(page.getByRole("heading", { name: "Пользователи" })).toBeVisible();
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
