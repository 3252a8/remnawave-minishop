import type { FrameLocator, Page } from "@playwright/test";

/** A word on the page: its contrast with what is really drawn under it, and what it needs. */
export type WordContrast = { key: string; contrast: number; needed: number };

/**
 * The words of `selector` in the frame at the corner of the page, each against the pixels
 * under it: glass, pictures and shapes have no colour in the styles. The halo of a word is
 * not counted.
 */
export async function wordContrasts(
  page: Page,
  app: FrameLocator,
  selector: string
): Promise<WordContrast[]> {
  const words = await app.locator("body").evaluate((body, within) => {
    const context = document.createElement("canvas").getContext("2d", {
      willReadFrequently: true,
    })!;
    const out: { key: string; box: number[]; ink: number[]; needed: number }[] = [];
    for (const root of body.querySelectorAll(within)) {
      const texts = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      for (let text = texts.nextNode(); text; text = texts.nextNode()) {
        const element = text.parentElement!;
        if (!text.textContent!.trim() || !element.checkVisibility() || element.closest("svg"))
          continue;
        const range = document.createRange();
        range.selectNodeContents(text);
        const rect = range.getClientRects()[0];
        if (!rect || rect.width < 3 || rect.top < 0 || rect.bottom > innerHeight) continue;
        const over = document.elementFromPoint(rect.left + rect.width / 2, rect.top + 4);
        // Scrolled out of its pane, a word has a box all the same.
        let pane: Element | null = element;
        const outside = (at: Element) => {
          const { top, bottom } = at.getBoundingClientRect();
          return (
            getComputedStyle(at).overflowY !== "visible" && (rect.top < top || rect.bottom > bottom)
          );
        };
        while (pane && !outside(pane)) pane = pane.parentElement;
        if (pane && pane !== document.documentElement && pane !== body) continue;
        // Under the menu or a window it is not read; the tap of its own card is no cover.
        if (over && over.closest("[data-block]") !== element.closest("[data-block]")) continue;
        const style = getComputedStyle(element);
        context.clearRect(0, 0, 1, 1);
        context.fillStyle = style.color;
        context.fillRect(0, 0, 1, 1);
        const size = parseFloat(style.fontSize);
        const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
        out.push({
          key: `${text.textContent!.trim().slice(0, 30)} @${Math.round(rect.left)},${Math.round(rect.top)}`,
          box: [rect.left, rect.top + rect.height * 0.15, rect.width, rect.height * 0.7],
          ink: [...context.getImageData(0, 0, 1, 1).data],
          needed: large ? 3 : 4.5,
        });
      }
    }
    const style = document.createElement("style");
    style.id = "no-ink";
    style.textContent =
      "*,*::before,*::after{-webkit-text-fill-color:transparent!important;" +
      "text-shadow:none!important;text-decoration-color:transparent!important;" +
      "transition:none!important}";
    document.head.append(style);
    return out;
  }, selector);
  const shot = await page.screenshot({ animations: "disabled" });
  await app.locator("#no-ink").evaluate((style) => style.remove());
  return page.evaluate(
    async ([data, list]) => {
      const image = new Image();
      image.src = `data:image/png;base64,${data}`;
      await image.decode();
      const canvas = document.createElement("canvas");
      [canvas.width, canvas.height] = [image.width, image.height];
      const context = canvas.getContext("2d", { willReadFrequently: true })!;
      context.drawImage(image, 0, 0);
      const scale = image.width / innerWidth;
      const light = (rgb: ArrayLike<number>) => {
        const [r, g, b] = [rgb[0], rgb[1], rgb[2]].map((value) => {
          const share = value / 255;
          return share <= 0.03928 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      return list.map(({ key, box, ink, needed }) => {
        const [x, y, w, h] = box.map((value) => Math.max(1, Math.round(value * scale)));
        const { data: under } = context.getImageData(x, y, w, h);
        const found: number[] = [];
        for (let at = 0; at < under.length; at += 4 * 3) {
          const ground = under.subarray(at, at + 3);
          const share = ink[3] / 255;
          const seen = [0, 1, 2].map((part) => ink[part] * share + ground[part] * (1 - share));
          const [a, b] = [light(seen), light(ground)];
          found.push((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05));
        }
        // A stray point of a grain or of a line crossing the word does not decide.
        found.sort((a, b) => a - b);
        return { key, contrast: found[Math.floor(found.length * 0.05)], needed };
      });
    },
    [shot.toString("base64"), words] as const
  );
}
