import { expect, test, type Page } from "@playwright/test";

// Every section, tab and opened row of the theme editor in both base languages: no key of
// the locales in place of its words, and what a card is about stands close under its
// heading, with a pause before what the card holds.

const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

/** Keys shown instead of words: in the text, or in what a reader or a pointer is told. */
const rawKeys = (page: Page, where: string) =>
  page.evaluate((place) => {
    const found: string[] = [];
    const editor = document.querySelector(".cb-editor")!;
    const key = /\b[a-z]+(?:_[a-z0-9]+){2,}\b/g;
    const words = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT);
    while (words.nextNode()) found.push(...(words.currentNode.textContent?.match(key) || []));
    for (const node of editor.querySelectorAll("[aria-label], [title], [placeholder], [alt]"))
      for (const name of ["aria-label", "title", "placeholder", "alt"])
        found.push(...(node.getAttribute(name)?.match(key) || []));
    return [...new Set(found)].map((item) => `${place}: ${item}`);
  }, where);

/** The first note of every card: how far it is from the heading and from what follows. */
const looseNotes = (page: Page, where: string) =>
  page.evaluate((place) => {
    const found: string[] = [];
    for (const note of document.querySelectorAll<HTMLElement>(
      ".cb-editor .cb-card > h3 + .cb-card-body > .cb-note:first-child"
    )) {
      const card = note.closest(".cb-card")!;
      const heading = card.querySelector("h3")!;
      const own = note.getBoundingClientRect();
      if (!own.height) continue;
      const over =
        own.top -
        (heading.getBoundingClientRect().bottom -
          parseFloat(getComputedStyle(heading).paddingBottom));
      const next = note.nextElementSibling ?? note.parentElement!.nextElementSibling;
      if (!next) continue;
      const css = getComputedStyle(next);
      const framed = parseFloat(css.borderTopWidth) > 0 && !next.matches(".cb-row");
      const under =
        next.getBoundingClientRect().top + (framed ? 0 : parseFloat(css.paddingTop)) - own.bottom;
      if (over < 4 || over > 10 || under < 12 || under > 18)
        found.push(
          `${place}: «${heading.textContent?.trim()}» ${over.toFixed(0)}/${under.toFixed(0)}`
        );
    }
    return found;
  }, where);

for (const language of ["ru", "en"])
  test(`the theme editor shows words and even notes everywhere (${language})`, async ({ page }) => {
    test.slow();
    await page.addInitScript(
      (value) => localStorage.setItem("rw_minishop_demo_language", value),
      language
    );
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(url);
    const tune = language === "ru" ? /^Настроить «/ : /^Customize “/;
    await page
      .locator('.appearance-library [data-theme-key="dark"]')
      .getByRole("button", { name: tune })
      .click();
    const rail = page.locator(".cb-editor .cb-rail-item[data-step]");
    await expect(page.locator('.cb-rail-item[data-step="motion"]')).toBeVisible();
    const steps = await rail.evaluateAll((items) =>
      items.map((item) => item.getAttribute("data-step") || "")
    );
    expect(steps.length).toBeGreaterThan(15);
    const problems = new Set<string>();
    const look = async (where: string) => {
      for (const item of [...(await rawKeys(page, where)), ...(await looseNotes(page, where))])
        problems.add(item);
    };
    let opened = 0;
    for (const step of steps) {
      await page.locator(`.cb-rail-item[data-step="${step}"]`).click();
      await expect(page.locator(".cb-editor")).toHaveAttribute("data-step", step);
      const tabs = page.locator('.cb-editor-middle [role="tab"]');
      const count = await tabs.count();
      for (let tab = 0; tab < Math.max(1, count); tab += 1) {
        if (count) await tabs.nth(tab).click();
        const where = count ? `${step}/${tab}` : step;
        await look(where);
        const rows = page.locator(".cb-editor-middle [data-expand]:visible");
        for (let row = 0; row < (await rows.count()); row += 1) {
          const name = await rows.nth(row).getAttribute("data-expand");
          // The home's group of buttons leads to its own tab.
          if (step === "home" && name === "actions") continue;
          await rows.nth(row).click();
          opened += 1;
          await look(`${where}/${name}`);
        }
      }
    }
    // The blocks of the home screen and of four more, each with its views.
    expect(opened).toBeGreaterThan(20);
    expect([...problems]).toEqual([]);
  });
