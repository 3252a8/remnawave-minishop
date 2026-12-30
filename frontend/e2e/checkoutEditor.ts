/** What the browser tests of the checkout template editor share. */
import { expect, type Locator, type Page } from "@playwright/test";

export const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

/** The file of a picture of the set; which one a tariff gets by itself is not the editor's. */
export const SET_PICTURE = /\/checkout-art\/(glass\/)?[a-z0-9]+-/;

export const STORAGE_KEY = "minishop-demo-checkout-layouts-v1";

export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  return errors;
}

/** Opens "General" or a screen from the editor's list. */
export async function openStep(editor: Locator, step: string) {
  const entry = editor.locator(`.cb-rail-item[data-step="${step}"]`);
  await entry.click();
  await expect(entry).toHaveAttribute("aria-current", "page");
}

export const stepState = (editor: Locator, step: string) =>
  editor.locator(`.cb-rail-item[data-step="${step}"] [data-step-state]`);

export type Tab = "Окно" | "Порядок" | "Фон и постановка" | "Поведение";

export const tabOf = (editor: Locator, name: Tab) =>
  editor.getByRole("tab").filter({ hasText: new RegExp(`^${name}`) });

export async function openTab(editor: Locator, name: Tab) {
  await tabOf(editor, name).click();
  await expect(tabOf(editor, name)).toHaveAttribute("data-state", "active");
}

/** Opens a template to change; a built-in the shop has a version of starts over from itself. */
export async function editTemplate(page: Page, name: string): Promise<Locator> {
  await page
    .locator("[data-checkout-layouts]")
    .getByRole("button", { name: `Настроить «${name}»`, exact: true })
    .click();
  const editor = page.locator(".cb-editor-dialog");
  const fresh = page.getByRole("button", { name: "Начать со встроенного", exact: true });
  await expect(editor.locator(".cb-editor").or(fresh)).toBeVisible();
  if (await fresh.isVisible()) await fresh.click();
  await expect(editor.locator(".cb-editor")).toBeVisible();
  return editor;
}

/** Makes a copy of a template from the menu of its card; the copy opens in the editor. */
export async function copyTemplate(page: Page, name: string): Promise<Locator> {
  await page
    .locator("[data-checkout-layouts]")
    .getByRole("button", { name: `Ещё действия с «${name}»`, exact: true })
    .click();
  await page.getByRole("button", { name: `Сделать копию «${name}»`, exact: true }).click();
  const editor = page.locator(".cb-editor-dialog");
  await expect(editor.locator(".cb-editor")).toBeVisible();
  return editor;
}

export type StoredBlock = {
  type: string;
  view?: string;
  show?: string[];
  badge?: string | number;
  expanded?: boolean;
  figures?: boolean;
  current?: string;
  ribbon?: boolean;
  result?: boolean;
};
export type StoredScreen = {
  backdrop?: string;
  haptics?: string;
  motion?: string;
  animate_values?: boolean;
  window?: { phone?: string; desktop?: string };
  typography?: { price?: string };
  blocks?: StoredBlock[];
};
export type StoredLayout = StoredScreen & {
  scenarios: Record<string, StoredScreen | undefined>;
  tariffs: Record<string, { accent?: string; corner?: string; label?: Record<string, string> }>;
};
export type StoredLayouts = { items: { key: string; layout: StoredLayout }[] };

export async function storedLayout(page: Page, key: string) {
  const state = (await page.evaluate(
    (storage) => JSON.parse(localStorage.getItem(storage) || "{}"),
    STORAGE_KEY
  )) as StoredLayouts;
  return state.items.find((item) => item.key === key)?.layout;
}

/** Changes the stored demo templates behind the editor's back, as an older version would. */
export async function changeStored(page: Page, change: (layout: never) => void) {
  await page.evaluate(
    ([storage, code]) => {
      const state = JSON.parse(localStorage.getItem(storage) || "{}");
      new Function("layout", `(${code})(layout)`)(state.items[0].layout);
      localStorage.setItem(storage, JSON.stringify(state));
    },
    [STORAGE_KEY, change.toString()]
  );
  await page.reload();
}

export const BACK = "Назад к оформлению покупки";
export const saveButton = (editor: Locator) =>
  editor.getByRole("button", { name: "Сохранить", exact: true });
export const state = (editor: Locator) => editor.locator(".cb-editor-state");

export async function saveEditor(editor: Locator) {
  await saveButton(editor).click();
  await expect(state(editor)).toHaveText("Сохранено");
}

/** Saves the demo template once, so that it is stored in this browser. */
export async function storeDemo(page: Page) {
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  // Other tests change it to «Huge»: the stored one is another size.
  await slide(editor, "Размер заголовка", "Мелкий");
  await saveEditor(editor);
}

/**
 * Gives the window a difference of its special style (`surface`, `radius`, `title_font`,
 * `tiles`, `density`, `palette`) by the name of the value, in the step «Special style».
 */
export async function setStyle(editor: Locator, field: string, value: string) {
  await openStep(editor, "style");
  const special = editor.getByRole("button", { name: /^Особый стиль Несколько/ });
  if ((await special.getAttribute("aria-pressed")) !== "true") await special.click();
  const add = editor.locator(`[data-add="${field}"]`);
  if (await add.count()) await add.click();
  const choice = editor
    .locator(`[data-style="${field}"]`)
    .getByRole("button", { name: value, exact: true });
  await choice.click();
  await expect(choice).toHaveAttribute("aria-pressed", "true");
}

/** Opens one part of the window in "Look" and returns it. */
export async function openPart(editor: Locator, block: string): Promise<Locator> {
  await openTab(editor, "Фон и постановка");
  const part = editor.locator(`.cb-part[data-block="${block}"]`);
  const head = part.locator(".cb-part-head");
  if ((await head.getAttribute("aria-expanded")) !== "true") await head.click();
  await expect(head).toHaveAttribute("aria-expanded", "true");
  await expect(editor.locator(".cb-part-body")).toHaveCount(1);
  return part;
}

export const card = (scope: Locator, value: string) =>
  scope.locator(`.cb-option[data-value="${value}"]`);

export async function setView(editor: Locator, block: string, view: string): Promise<Locator> {
  const part = await openPart(editor, block);
  await card(part, view).click();
  await expect(card(part, view)).toHaveAttribute("aria-pressed", "true");
  return part;
}

/** The names of the views a part offers on the current screen. */
export async function offeredViews(editor: Locator, block: string): Promise<string[]> {
  const part = await openPart(editor, block);
  const names = await part.locator(".cb-option strong").allTextContents();
  return names.map((name) => name.trim());
}

export function segment(scope: Locator, group: string, name: string): Locator {
  return scope
    .getByRole("group", { name: group, exact: true })
    .getByRole("button", { name, exact: true });
}

export const slider = (editor: Locator, name: string) =>
  editor.getByRole("slider", { name, exact: true });

/** Moves a slider to a stop by the stop's name. */
export async function slide(editor: Locator, name: string, stop: string) {
  await editor
    .locator(".cb-steps")
    .filter({ has: editor.page().getByRole("slider", { name, exact: true }) })
    .locator(".cb-steps-labels button")
    .filter({ hasText: new RegExp(`^${stop}$`) })
    .click();
  await expect(slider(editor, name)).toHaveAttribute("aria-valuetext", stop);
}

/** The window from top to bottom as "Order" lists it, fixed rows included. */
export const order = (editor: Locator) =>
  editor
    .locator('[data-section="order"] [data-block]')
    .evaluateAll((rows) => rows.map((row) => (row as HTMLElement).dataset.block));

/** The blocks of the window itself, as the preview draws them. */
export const drawn = (editor: Locator) =>
  editor
    .locator(".cb-preview .checkout-block")
    .evaluateAll((rows) => rows.map((row) => (row as HTMLElement).dataset.block));

export function changeSettings(page: Page, values: Record<string, unknown>) {
  return page.addInitScript(
    (entries) => {
      const key = "minishop-demo-settings-changes";
      if (sessionStorage.getItem(key)) return;
      sessionStorage.setItem(key, JSON.stringify(entries));
    },
    Object.entries(values).map(([key, value]) => [key, { value, deleted: false }])
  );
}

export type DemoCall = { path: string; method: string; body: string };
type Answer = { wait?: number; fail?: boolean; result?: unknown };

/**
 * Lets a test answer the demo API itself: slowly, with a refusal or not at all, as a
 * server would. `rule` runs in the page for every call and returns nothing for the rest.
 */
export async function answerApi(page: Page) {
  await page.route("**/subscription_webapp_docs_demo.js*", async (route) => {
    const response = await route.fetch();
    const code = await response.text();
    const mark = "const checkoutLayouts = checkoutLayoutsResponse(cleanPath, options, query);";
    if (!code.includes(mark)) throw new Error("the demo API has no place for the test's answers");
    const hook = `{
      const answer = window.__answerApi?.({ path: cleanPath, method: String(options.method || "GET"), body: String(options.body || "") });
      if (answer?.wait) await new Promise((resolve) => setTimeout(resolve, answer.wait));
      if (answer?.fail) throw new TypeError("no connection");
      if (answer?.result) return answer.result;
    }`;
    await route.fulfill({ response, body: code.replace(mark, hook + mark) });
  });
}

/** Sets the rule of `answerApi`; a string is a part of the path, a method goes before it. */
export async function answer(page: Page, call: string, reply: Answer) {
  await page.evaluate(
    ([wanted, given]) => {
      const [method, part] = wanted.split(" ");
      Object.assign(window, {
        __answerApi: (made: DemoCall) =>
          made.method.toUpperCase() === method && made.path.includes(part) ? given : undefined,
      });
    },
    [call, reply] as const
  );
}

/** The media library's window (`MediaLibraryDialog.svelte`), wherever it was opened from. */
export const mediaWindow = (page: Page) => page.locator(".media-dialog");
export type MediaTab = "uploaded" | "pictures" | "figures" | "objects";

/** Opens the media library of the first place in `scope`. */
export async function openMedia(scope: Locator, tab?: MediaTab): Promise<Locator> {
  await scope.locator("[data-media-open]").first().click();
  const window = mediaWindow(scope.page());
  await expect(window).toBeVisible();
  if (tab) await window.locator(`[data-media-tab="${tab}"]`).click();
  return window;
}

/** The uploaded pictures of the open window (the shop's logo is not one of them). */
export const mediaUploaded = (page: Page) =>
  mediaWindow(page).locator('[data-picture-group="uploaded"] .cb-picture-choice[data-uploaded]');

/** Chooses a card of the open window and puts it into the place. */
export async function chooseMedia(page: Page, card: Locator | string, tab?: MediaTab) {
  const window = mediaWindow(page);
  if (tab) await window.locator(`[data-media-tab="${tab}"]`).click();
  const target =
    typeof card === "string" ? window.locator(`.cb-picture-choice[data-picture="${card}"]`) : card;
  await target.click();
  await window.locator("[data-media-choose]").click();
  await expect(window).toHaveCount(0);
}

/** Puts what stands without a picture («Automatic», «As the tariff's»…) into the place. */
export async function chooseStanding(page: Page, value: string) {
  const window = mediaWindow(page);
  await window.locator(`.media-foot [data-picture="${value}"]`).click();
  await expect(window).toHaveCount(0);
}

/** Closes the open window without choosing. */
export async function closeMedia(page: Page) {
  await page.keyboard.press("Escape");
  await expect(mediaWindow(page)).toHaveCount(0);
}

/**
 * Use today's date for the whole test, even when it runs across UTC midnight.
 * The sample customer has 18 days left before buying another period.
 */
export async function sampleCalendar(page: Page) {
  const now = new Date();
  await page.clock.setFixedTime(now);
  return (daysAfter = 0) => {
    const [year, month, day] = new Date(now.getTime() + (18 + daysAfter) * 86_400_000)
      .toISOString()
      .slice(0, 10)
      .split("-");
    return `${day}.${month}.${year}`;
  };
}
