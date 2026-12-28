import { expect, test } from "@playwright/test";

test("the home banner offers one method and Security shows rewards and receipts", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const demo = "/demo/runtime";
  await page.goto(`${demo}/home`);
  const banner = page.getByRole("heading", { name: "Награды за привязку способов входа" });
  await expect(page.locator("main")).toBeVisible();
  await expect(banner).toHaveCount(0);

  const offers = "mock=future-providers&provider_demo=future&reward_preview=offers";
  await page.goto(`${demo}/home?${offers}&theme_preview=dark`);
  await expect(banner).toBeVisible();
  const offer = page.locator(".home-login-reward-card");
  const action = offer.getByRole("button", { name: "Привязать Google" });
  await expect(action).toBeVisible();
  await expect(offer.locator(".reward-link-action")).toHaveCount(1);
  await expect(offer.getByRole("button", { name: "Скрыть баннер" })).toBeVisible();
  const logo = action.locator('[data-provider-logo="google"]');
  await expect(logo.locator('path[fill="#ffc107"]')).toHaveCount(1);
  await expect(action).toHaveCSS("background-image", "none");
  await expect(action).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  await expect(action).toHaveCSS("border-top-color", "rgb(0, 254, 122)");
  await expect(action.locator('[data-slot="attention-dot"]')).toBeVisible();
  await expect(offer.locator('[data-slot="badge"]')).toHaveClass(/admin-cn-badge-success/);
  await expect(offer).toContainText(
    "При активной оплаченной подписке или после покупки и активации"
  );

  await page.goto(`${demo}/home?${offers}&theme_preview=light`);
  await expect(logo.locator('path[fill="#ffc107"]')).toHaveCount(1);
  await expect(action).toHaveCSS("background-image", "none");
  await expect(action).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  await expect(action).toHaveCSS("border-top-color", "rgb(4, 120, 87)");
  await expect(action.locator('[data-slot="attention-dot"]')).toBeVisible();

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${demo}/settings/security?${offers}`);
  const method = page.getByRole("button", { name: /Google.*\+7 дней подписки.*\+15 ГБ/ });
  await expect(method.locator('[data-slot="attention-dot"]')).toBeVisible();
  const badge = method.locator('[data-slot="badge"]');
  await expect(badge).toHaveClass(/admin-cn-badge-success/);
  const label = method.getByText("Привязать аккаунт", { exact: true });
  // Both at once: the screen may still be settling under them.
  const [labelBox, badgeBox] = await Promise.all([
    label.elementHandle(),
    badge.elementHandle(),
  ]).then((nodes) =>
    page.evaluate(
      (items) =>
        items.map((node) => {
          const { x, y } = node!.getBoundingClientRect();
          return { x, y };
        }),
      nodes
    )
  );
  expect(badgeBox?.x).toBeGreaterThan(labelBox?.x ?? 0);
  expect(Math.abs((badgeBox?.y ?? 0) - (labelBox?.y ?? 0))).toBeLessThan(8);
  await expect(page.locator("main.security-screen > :last-child")).toContainText(
    "Очистка неактивных устройств"
  );

  await page.goto(`${demo}/settings/security?reward_preview=receipts`);
  const receipt = page.getByRole("button", { name: /Google.*После покупки подписки/ });
  await receipt.click();
  const dialog = page.getByRole("dialog", { name: "Награда за привязку: Google" });
  await expect(dialog.getByRole("heading", { name: "После покупки подписки" })).toBeVisible();
  await expect(dialog.getByRole("listitem")).toHaveCount(2);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(receipt).toBeFocused();

  await page.getByRole("button", { name: /Почта.*Бонус начислен/ }).click();
  await expect(page.getByRole("dialog").getByRole("listitem")).toHaveText(/125[.,]50.*на баланс/);
});

test("the next eligible home offer follows a confirmed email link", async ({ page }) => {
  await page.goto(
    "/demo/runtime/home?mock=future-providers&provider_demo=future&reward_preview=link-email"
  );
  const offer = page.locator(".home-login-reward-card");
  await offer.getByRole("button", { name: "Привязать почту" }).click();
  await page.getByRole("textbox").filter({ visible: true }).last().fill("reader@example.net");
  await page.getByRole("button", { name: /отправить код/i }).click();
  const confirmation = page.locator(".webapp-link-email-code-dialog");
  await confirmation.getByRole("button", { name: /подтвердить/i }).click();
  const receipt = page.getByRole("dialog", { name: "Награда за привязку: Почта" });
  await expect(receipt.getByRole("heading", { name: "Бонус начислен" })).toBeVisible();
  await receipt.getByRole("button", { name: "ОК", exact: true }).click();
  await expect(receipt).toBeHidden();
  await expect(page).toHaveURL(/\/home/);
  await expect(offer.getByRole("button", { name: "Привязать Google" })).toBeVisible();
  await expect(offer.locator(".reward-link-action")).toHaveCount(1);
  await expect(offer).not.toContainText("после покупки");
});

test("the home Google button starts account linking", async ({ page }) => {
  await page.route("**/auth/google/start?**", (route) =>
    route.fulfill({ contentType: "text/html", body: "<title>Mock OAuth</title>" })
  );
  await page.goto(
    "/demo/runtime/home?mock=future-providers&provider_demo=future&reward_preview=offers"
  );
  await page.getByRole("button", { name: "Привязать Google" }).click();
  await expect(page).toHaveURL(/\/auth\/google\/start\?purpose=link/);
});

test("referral and first-link rewards fit in one home banner", async ({ page }) => {
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/home?mock=referral_welcome_telegram&reward_preview=combined");
    const banner = page.locator(".home-login-reward-card");
    const heading = banner.getByRole("heading", { name: "Бонус ждёт привязки Telegram" });
    await expect(banner).toHaveCount(1);
    const action = banner.getByRole("button", { name: "Привязать и получить бонус" });
    const logo = action.locator('[data-provider-logo="telegram"]');
    await expect(logo).toHaveAttribute("width", "26");
    await expect(logo.locator('path[fill="#2aabee"]')).toBeVisible();
    await expect(logo.locator("circle")).toHaveCount(0);
    await expect(banner.locator(".reward-link-action")).toHaveCount(1);
    await expect(banner.locator('[data-slot="badge"]').first()).toContainText("+3 дня подписки");
    expect((await heading.boundingBox())?.width).toBeGreaterThan(200);
  }
});
