import { expect, test, type Page } from "@playwright/test";

const userCard = /\/admin\/users\/[^/?]+/;

const openCampaignContacts = async (page: Page) => {
  await page.getByRole("button", { name: "Открыть кампанию", exact: true }).first().click();
  await page.getByRole("tab", { name: "Контакты и покупки", exact: true }).click();
};

const lists: { name: string; path: string; open?: (page: Page) => Promise<void> }[] = [
  { name: "dashboard payments", path: "stats" },
  { name: "users", path: "users" },
  { name: "payments", path: "payments" },
  { name: "gifts", path: "gifts" },
  { name: "logs", path: "logs" },
  { name: "campaign contacts", path: "ads", open: openCampaignContacts },
  {
    name: "audience members",
    path: "audiences",
    open: async (page) => {
      await page.getByRole("button", { name: "Участники" }).first().click();
    },
  },
  {
    name: "code activations",
    path: "promos?issues_demo=1&merge_demo=shared-promo",
    open: async (page) => {
      await page.locator("[data-admin-action=open-code-activations]").first().click();
    },
  },
  {
    name: "invited users",
    path: "users/910001",
    open: async (page) => {
      await page.locator("[data-admin-action=open-user-referrals]").click();
    },
  },
];

for (const width of [1440, 390]) {
  for (const { name, path, open } of lists) {
    test(`the photo and the name open the user card: ${name} at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      for (const target of ["photo", "name"]) {
        await page.goto(
          `/demo/runtime/admin/${path}${path.includes("?") ? "&" : "?"}theme_preview=dark`
        );
        await open?.(page);
        const cell = page
          .locator(".admin-user-cell:visible")
          .filter({ has: page.locator("button.identity") })
          .first();
        await cell.scrollIntoViewIfNeeded();
        await expect(cell).toBeVisible();
        const box = (await cell
          .locator(target === "photo" ? ".admin-avatar" : ".admin-user-cell-name")
          .boundingBox())!;
        // A plain mouse click: whatever lies on top of the photo receives it.
        await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
        await expect(page).toHaveURL(userCard);
      }
    });
  }

  test(`the photo and the name in a support message open the user card at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const target of [".ticket-message-avatar", ".ticket-message-author"]) {
      await page.goto("/demo/runtime/admin/support/4101?theme_preview=dark");
      await page.locator(`.ticket-message-row--user button${target}`).first().click();
      await expect(page).toHaveURL(userCard);
    }
  });

  test(`the partner of a payout opens the partner card at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const partnerCard = /\/admin\/partners\/partner\/[^/?]+/;
    // The payouts opened by link: the partner list itself was never loaded.
    await page.goto("/demo/runtime/admin/partners/withdrawals?theme_preview=dark");
    await page.locator("tbody .is-person .admin-avatar").first().click();
    await expect(page).toHaveURL(partnerCard);

    await page.goto("/demo/runtime/admin/partners?theme_preview=dark");
    const queue = page.getByRole("table", { name: "Очередь выводов" });
    await queue.locator(".is-person .admin-avatar").first().click();
    await expect(page).toHaveURL(partnerCard);

    await page.goto("/demo/runtime/admin/partners?theme_preview=dark");
    await queue.getByTitle("Открыть заявку на вывод").first().click();
    await expect(page).toHaveURL(/\/admin\/partners\/withdrawals\/[^/?]+/);
  });

  test(`the person in a support ticket opens the user card at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/support/4101?theme_preview=dark");
    const person = page.locator("button.support-user-context-head");
    if (width < 721) {
      await page.getByRole("button", { name: "Сведения об обращении", exact: true }).click();
    }
    await person.locator(".support-user-context-avatar").click();
    await expect(page).toHaveURL(userCard);
  });
}

test("a gift nobody claimed keeps the shape of a recipient", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 900 });
  await page.goto("/demo/runtime/admin/gifts?theme_preview=dark");
  const cards = page.locator(".gift-mobile-users");
  const vacant = cards.locator(".admin-user-cell.vacant").first();
  await expect(vacant.locator(".admin-avatar")).toHaveText("?");
  await expect(vacant.locator("button")).toHaveCount(0);
  const vacantBox = (await vacant.locator(".admin-avatar").boundingBox())!;
  const known = (await cards
    .locator("button.identity")
    .first()
    .locator("xpath=../..")
    .boundingBox())!;
  expect(vacantBox.height).toBe(36);
  expect((await vacant.boundingBox())!.height).toBe(known.height);
});

test("a badge in two lines keeps the corners of a one-line badge", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 900 });
  await page.goto("/demo/runtime/admin/broadcast?theme_preview=dark");
  const badge = (text: string) =>
    page.locator("tbody .admin-badge").filter({ hasText: text }).first();
  await badge("Завершена с ошибками").scrollIntoViewIfNeeded();
  const shape = (text: string) =>
    badge(text).evaluate((node) => ({
      height: node.getBoundingClientRect().height,
      radius: parseFloat(getComputedStyle(node).borderTopLeftRadius),
    }));
  const one = await shape("Запланирована");
  const two = await shape("Завершена с ошибками");
  expect(two.height).toBeGreaterThan(one.height * 1.4);
  expect(two.radius).toBe(one.radius);
  expect(Math.abs(one.radius - one.height / 2)).toBeLessThanOrEqual(0.5);
});
