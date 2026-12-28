/** Uploaded pictures of templates: made small by the browser, chosen anew and deleted by hand. */
import { test, expect, type Locator, type Page } from "@playwright/test";

import {
  chooseMedia,
  closeMedia,
  editTemplate,
  mediaUploaded,
  mediaWindow,
  openMedia,
  openStep,
  openTab,
  saveEditor,
  SET_PICTURE,
  segment,
  state,
  STORAGE_KEY,
  storeDemo,
  url,
  watchErrors,
} from "./checkoutEditor";

const PICTURES_KEY = "minishop-demo-checkout-pictures-v1";
const LIMIT = 300 * 1024;

type Made = { width: number; height: number; type: string; noise?: boolean; clear?: boolean };
type Stored = { url: string; sha256: string; content_type: string; size: number };

/** A picture drawn in the page, as a file of that browser's own making. */
async function makePicture(page: Page, made: Made): Promise<Buffer> {
  const data = await page.evaluate(async ({ width, height, type, noise, clear }) => {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d")!;
    if (noise) {
      const image = context.createImageData(width, height);
      const words = new Uint32Array(image.data.buffer);
      let seed = 7;
      for (let at = 0; at < words.length; at += 1) {
        seed = (seed * 1103515245 + 12345) & 0x7fffffff;
        words[at] = 0xff000000 | (seed & 0xffffff);
      }
      context.putImageData(image, 0, 0);
    } else {
      const light = context.createLinearGradient(0, 0, width, height);
      light.addColorStop(0, "#0a84ff");
      light.addColorStop(1, "#ff9f0a");
      context.fillStyle = light;
      context.fillRect(0, 0, width, height);
    }
    // The top left quarter tells how the picture is turned and that it is see-through.
    if (clear) context.clearRect(0, 0, width / 2, height / 2);
    else {
      context.fillStyle = "#ff0000";
      context.fillRect(0, 0, width / 2, height / 2);
    }
    const blob = await new Promise<Blob>((done) =>
      canvas.toBlob((item) => done(item!), type, 0.95)
    );
    const reader = new FileReader();
    return new Promise<string>((done) => {
      reader.onload = () => done(String(reader.result).split(",")[1]);
      reader.readAsDataURL(blob);
    });
  }, made);
  return Buffer.from(data, "base64");
}

/** The EXIF data of a phone held upright: the stored picture lies on its side. */
function turned(jpeg: Buffer): Buffer {
  const exif = Buffer.from(
    "ffe1002245786966000" + "04d4d002a00000008000101120003000000010006000000000000",
    "hex"
  );
  return Buffer.concat([jpeg.subarray(0, 2), exif, jpeg.subarray(2)]);
}

const pictures = (page: Page) =>
  page.evaluate((key) => JSON.parse(localStorage.getItem(key) || "[]"), PICTURES_KEY) as Promise<
    Stored[]
  >;

/** The stored picture as the browser shows it: its size and two of its corners. */
const seen = (page: Page, address: string) =>
  page.evaluate(async (src) => {
    const image = new Image();
    image.src = src;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    const context = canvas.getContext("2d")!;
    context.drawImage(image, 0, 0);
    const colour = (x: number, y: number) => [
      ...context.getImageData(x * (canvas.width - 1), y * (canvas.height - 1), 1, 1).data,
    ];
    return {
      width: canvas.width,
      height: canvas.height,
      start: colour(0.1, 0.1),
      topEnd: colour(0.9, 0.1),
      end: colour(0.9, 0.9),
    };
  }, address);

const look = (editor: Locator, key: string) => editor.locator(`.cb-look[data-tariff="${key}"]`);

async function openLook(editor: Locator, key: string) {
  const head = look(editor, key).locator(".cb-look-head");
  if ((await head.getAttribute("aria-expanded")) !== "true") await head.click();
}
async function send(editor: Locator, buffer: Buffer, name: string, mimeType: string) {
  await openLook(editor, "standard");
  const control = look(editor, "standard").locator("[data-media-place]");
  // One picture at a time: the button waits for the one before.
  await expect(control.locator(".cb-picture-upload button")).toBeEnabled();
  await look(editor, "standard")
    .locator('input[type="file"]')
    .setInputFiles({ name, mimeType, buffer });
}
/** Sends a picture for the first tariff and returns what was stored. */
async function upload(page: Page, editor: Locator, made: Made, change = (data: Buffer) => data) {
  const before = (await pictures(page)).length;
  const data = change(await makePicture(page, made));
  await send(editor, data, `photo.${made.type.slice(6)}`, made.type);
  await expect.poll(async () => (await pictures(page)).length).toBe(before + 1);
  return { data, stored: (await pictures(page))[0] };
}
/** Opens the media library of a tariff's picture. */
async function openSet(editor: Locator, key = "standard") {
  await openLook(editor, key);
  return openMedia(look(editor, key));
}
/** Asks to delete an uploaded picture of the open media library. */
async function askDelete(page: Page, name: string) {
  await mediaUploaded(page).filter({ hasText: name }).click();
  await mediaWindow(page).getByRole("button", { name: "Удалить…" }).click();
}

test.describe("a picture is made small before it is sent", () => {
  test("a large photo fits the limit and keeps its sides and its turn", async ({ page }) => {
    const errors = watchErrors(page);
    await page.goto(url);
    const editor = await editTemplate(page, "Моя витрина");
    const photo = { width: 3000, height: 2000, type: "image/jpeg", noise: true };
    const { data, stored } = await upload(page, editor, photo);
    expect(data.length).toBeGreaterThan(LIMIT);
    expect(stored.size).toBeLessThanOrEqual(LIMIT);
    expect(["image/webp", "image/jpeg"]).toContain(stored.content_type);
    const lying = await seen(page, stored.url);
    expect(Math.max(lying.width, lying.height)).toBeLessThanOrEqual(1600);
    expect(lying.width / lying.height).toBeCloseTo(1.5, 1);

    const { stored: upright } = await upload(page, editor, photo, turned);
    const shown = await seen(page, upright.url);
    expect(shown.height / shown.width).toBeCloseTo(1.5, 1);
    // A quarter clockwise: what was on the left stands at the top, the red one on its right.
    expect(shown.topEnd[0]).toBeGreaterThan(200);
    expect(shown.topEnd[1]).toBeLessThan(90);
    expect(errors).toEqual([]);
  });

  test("a small one goes untouched, a see-through one stays see-through", async ({ page }) => {
    await page.goto(url);
    const editor = await editTemplate(page, "Моя витрина");
    const small = { width: 400, height: 500, type: "image/png", clear: true };
    const { data, stored } = await upload(page, editor, small);
    expect([stored.size, stored.content_type]).toEqual([data.length, "image/png"]);

    const big = { width: 1800, height: 1200, type: "image/png", clear: true, noise: true };
    const { stored: packed } = await upload(page, editor, big);
    expect(packed.size).toBeLessThanOrEqual(LIMIT);
    const shown = await seen(page, packed.url);
    expect([shown.start[3], shown.end[3]]).toEqual([0, 255]);
  });

  test("a browser without WebP sends JPEG, or PNG where one can see through", async ({ page }) => {
    await page.addInitScript(() => {
      const write = HTMLCanvasElement.prototype.toBlob;
      HTMLCanvasElement.prototype.toBlob = function (done, type, quality) {
        write.call(this, done, type === "image/webp" ? "image/png" : type, quality);
      };
    });
    await page.goto(url);
    const editor = await editTemplate(page, "Моя витрина");
    const photo = { width: 1800, height: 1200, type: "image/png", noise: true };
    const { stored } = await upload(page, editor, photo);
    expect(stored.content_type).toBe("image/jpeg");
    expect(stored.size).toBeLessThanOrEqual(LIMIT);
    const { stored: clear } = await upload(page, editor, { ...photo, clear: true });
    expect(clear.content_type).toBe("image/png");
    expect(clear.size).toBeLessThanOrEqual(LIMIT);
    expect((await seen(page, clear.url)).start[3]).toBe(0);
  });

  test("what cannot be made small says why, and nothing changes", async ({ page }) => {
    await page.goto(url);
    const editor = await editTemplate(page, "Моя витрина");
    const alert = look(editor, "standard").getByRole("alert");
    const filler = Buffer.alloc(LIMIT);
    const moving = Buffer.concat([
      Buffer.from("524946460000000057454250565038580a00000012000000ff0100ff0100", "hex"),
      filler,
    ]);
    await send(editor, moving, "a.webp", "image/webp");
    await expect(alert).toContainText("Анимация больше 300 КБ");
    await send(editor, Buffer.concat([Buffer.from("<svg>"), filler]), "a.svg", "image/svg+xml");
    await expect(alert).toContainText("Файл больше 300 КБ");
    const photo = await makePicture(page, {
      width: 2000,
      height: 1500,
      type: "image/jpeg",
      noise: true,
    });
    // Nothing but the head of it is whole.
    await send(editor, Buffer.concat([photo.subarray(0, 200), filler]), "a.jpg", "image/jpeg");
    await expect(alert).toContainText("Браузер не смог открыть");
    expect(await pictures(page)).toEqual([]);
    await expect(state(editor)).toHaveText("");
  });
});

test.describe("the uploaded pictures of the shop", () => {
  const PICTURE: Made = { width: 60, height: 80, type: "image/png" };

  test("are offered to every tariff and screen, and an unused one is deleted", async ({ page }) => {
    const errors = watchErrors(page);
    await page.goto(url);
    const editor = await editTemplate(page, "Моя витрина");
    const { stored } = await upload(page, editor, PICTURE);
    await upload(page, editor, { ...PICTURE, width: 70 });
    await openSet(editor, "plus");
    await expect(mediaUploaded(page)).toHaveCount(2);
    await chooseMedia(page, mediaWindow(page).locator(`[data-uploaded="${stored.sha256}"]`));
    await expect(look(editor, "plus").locator(".cb-tariff-thumb img")).toHaveAttribute(
      "src",
      stored.url
    );
    await openStep(editor, "renewal");
    await openTab(editor, "Фон и постановка");
    await segment(editor, "Фон окна", "Рисунок").click();
    const screen = editor.locator('[data-section="staging"] [data-media-place]');
    await openMedia(editor.locator('[data-section="staging"]'), "uploaded");
    await chooseMedia(page, mediaUploaded(page).first());
    await expect(screen).toHaveAttribute("data-value", /^data:image\//);

    // Left without saving, no template shows them: they are still there to be deleted.
    await editor.locator("[data-editor-back]").click();
    await page.getByRole("button", { name: "Выйти без сохранения", exact: true }).click();
    await editTemplate(page, "Моя витрина");
    await openSet(editor);
    const dialog = page.locator(".cb-picture-delete");
    await askDelete(page, "Картинка 2");
    await expect(dialog).toContainText("Картинка нигде не используется. Удалить её из медиатеки?");
    await dialog.getByRole("button", { name: "Отмена" }).click();
    expect(await pictures(page)).toHaveLength(2);
    await askDelete(page, "Картинка 2");
    await dialog.getByRole("button", { name: "Удалить", exact: true }).click();
    await expect(dialog).toHaveCount(0);
    expect((await pictures(page)).map((item) => item.sha256)).toEqual([stored.sha256]);
    await expect(mediaUploaded(page)).toHaveCount(1);
    await closeMedia(page);
    await expect(state(editor)).toHaveText("");
    expect(errors).toEqual([]);
  });

  test("in use are deleted only with every template named, unsaved ones too", async ({ page }) => {
    await page.goto(url);
    const library = page.locator("[data-checkout-layouts]");
    await library.getByRole("button", { name: "Активировать «Моя витрина»" }).click();
    const editor = await editTemplate(page, "Моя витрина");
    const { data, stored } = await upload(page, editor, PICTURE);
    await openSet(editor, "plus");
    await chooseMedia(page, mediaUploaded(page));
    const dialog = page.locator(".cb-picture-delete");
    const ask = async () => {
      await openSet(editor, "plus");
      await askDelete(page, "Картинка 1");
    };
    await ask();
    await expect(dialog).toContainText(
      "Здесь она сменится автоматической картинкой: Шаблон, не сохранён «Моя витрина»."
    );
    await dialog.getByRole("button", { name: "Отмена" }).click();
    await closeMedia(page);
    await saveEditor(editor);
    await ask();
    await expect(dialog).toContainText("автоматической картинкой: Шаблон, активный «Моя витрина».");

    // Meanwhile another administrator puts it into one more template: in one step with the
    // press, or a list still on its way names that place in the question first.
    const remove = dialog.getByRole("button", { name: "Удалить", exact: true });
    await remove.evaluate((button: HTMLElement, key) => {
      const all = JSON.parse(localStorage.getItem(key)!);
      const name = { ru: "Зима", en: "Winter" };
      all.items.push({ ...all.items[0], key: "winter", name });
      localStorage.setItem(key, JSON.stringify(all));
      button.click();
    }, STORAGE_KEY);
    await expect(dialog.getByRole("alert")).toContainText("картинку поставили ещё куда-то");
    await expect(dialog).toContainText("Шаблон, активный «Моя витрина», Шаблон «Зима»");
    expect(await pictures(page)).toHaveLength(1);
    await remove.click();
    await expect(dialog).toHaveCount(0);

    // Every place is free: here, in the stored templates and in what is open.
    await expect(mediaUploaded(page)).toHaveCount(0);
    await closeMedia(page);
    for (const key of ["standard", "plus"])
      await expect(look(editor, key).locator(".cb-look-head img")).toHaveCount(0);
    await expect(state(editor)).not.toHaveText("Есть несохранённые изменения");
    const left = await page.evaluate((key) => localStorage.getItem(key)!, STORAGE_KEY);
    expect(left).not.toContain(stored.url);

    // The same file comes back to the same address and works.
    await send(editor, data, "photo.png", "image/png");
    await expect(look(editor, "standard").locator(".cb-look-head img")).toHaveAttribute(
      "src",
      stored.url
    );
  });

  test("lost by the shop leave their place to the automatic one in the preview", async ({
    page,
  }) => {
    await page.goto(url);
    const editor = await editTemplate(page, "Моя витрина");
    await openStep(editor, "first_purchase");
    await openTab(editor, "Фон и постановка");
    await segment(editor, "Фон окна", "Рисунок").click();
    await saveEditor(editor);
    const missing = `/api/checkout-layouts/assets/${"b".repeat(64)}.png`;
    await page.evaluate(
      ([key, address]) => {
        const all = JSON.parse(localStorage.getItem(key)!);
        all.items[0].layout.tariffs.standard.image = address;
        localStorage.setItem(key, JSON.stringify(all));
      },
      [STORAGE_KEY, missing]
    );
    await page.reload();
    await editTemplate(page, "Моя витрина");
    await expect(look(editor, "standard")).toContainText("Картинки нет в этом магазине");
    await expect(look(editor, "standard").locator(".cb-look-head img").last()).toHaveAttribute(
      "src",
      SET_PICTURE
    );
    const preview = editor.locator(".cb-preview .checkout");
    await expect(preview).toBeVisible();
    expect(await preview.innerHTML()).not.toContain(missing);
    await expect(state(editor)).toHaveText("");
  });
});

test("a background that shows nothing new is not offered", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  await storeDemo(page);
  const stored = page.locator(".cb-editor-dialog");
  await openStep(stored, "template");
  const keys = await stored
    .locator("[data-tariff]")
    .evaluateAll((items: HTMLElement[]) => items.map((item) => item.dataset.tariff!));
  expect(keys.length).toBeGreaterThan(1);
  // Every tariff has a picture of its own, and the cards of purchase show it.
  await page.evaluate(
    ([storage, tariffs]) => {
      const stored = JSON.parse(localStorage.getItem(storage)!);
      const looks = stored.items[0].layout.tariffs;
      for (const key of tariffs.split(" ")) looks[key] = { ...looks[key], image: "builtin:flame" };
      localStorage.setItem(storage, JSON.stringify(stored));
    },
    [STORAGE_KEY, keys.join(" ")]
  );
  await page.reload();
  const editor = await editTemplate(page, "Моя витрина");
  await openStep(editor, "first_purchase");
  await openTab(editor, "Фон и постановка");
  const preview = editor.locator(".cb-preview");
  const staging = editor.locator('[data-section="staging"]');
  // «As the tariff's» stands in the window's foot when it shows something new.
  const offersTariff = async () => {
    await openMedia(staging);
    const count = await mediaWindow(page).locator('.media-foot [data-picture="tariff"]').count();
    await closeMedia(page);
    return count;
  };
  for (const name of ["Рисунок", "Предмет"]) {
    await segment(editor, "Фон окна", name).click();
    expect(await offersTariff()).toBe(0);
    await expect(staging.locator("[data-media-place]")).toHaveAttribute("data-value", /^builtin:/);
    await expect(preview.locator(".co-scene-page")).toHaveCount(1);
  }
  // A screen whose cards have no pictures has the tariffs' ones again.
  await openTab(editor, "Порядок");
  await openStep(editor, "addon");
  await openTab(editor, "Фон и постановка");
  expect(await offersTariff()).toBe(1);
  expect(errors).toEqual([]);
});
