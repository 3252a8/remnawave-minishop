/* global window */
/**
 * Draws the built-in pictures for a whole screen, the backgrounds of themes, into
 * `frontend/public/checkout-art/screen` and writes the versions of their files:
 *
 *   npm --prefix frontend run generate:screen-art
 *   npm --prefix frontend run generate:screen-art -- --sheet <file.png>
 *   npm --prefix frontend run generate:screen-art -- --only fold,wave
 *
 * Apart from `generate.mjs`: the purchase pictures are cached for a year by their version,
 * and another build of Chrome or sharp may encode the same picture into other bytes.
 */
import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import { format, resolveConfig } from "prettier";
import sharp from "sharp";
import { createBrush } from "./brush.mjs";
import { SCREENS, SCREEN_SIZE } from "./screens.mjs";
import { screenSheet } from "./sheet.mjs";

const frontendRoot = path.resolve(fileURLToPath(new URL("../..", import.meta.url)));
const outputDir = path.join(frontendRoot, "public", "checkout-art", "screen");
const catalogPath = path.join(frontendRoot, "src/lib/appearance/art/pictureScreens.generated.json");

/**
 * A blurred picture is stretched unseen, so it has few pixels; their quality is high, for
 * the squares of the codec do show on an even ground three times their size.
 */
const SOFT = { scale: 0.8, quality: 94 };
const TONES = ["light", "dark"];

const option = (name) => {
  const at = process.argv.indexOf(name);
  return at > 0 ? process.argv[at + 1] : "";
};
const only = option("--only").split(",").filter(Boolean);
const sheetPath = option("--sheet");

async function draw(page, screen, tone) {
  const { scale, quality } = screen.encode ?? SOFT;
  const url = await page.evaluate(
    ({ draw, ground, veil, dark, size, scale }) => {
      const brush = window.createBrush({ width: size, height: size, scale, dark, light: null });
      const clear = (color, amount) =>
        `${color}${Math.round(amount * 255)
          .toString(16)
          .padStart(2, "0")}`;
      const [top, middle, bottom] = ground;
      brush.wash([
        [0, top],
        [0.5, middle],
        [1, bottom],
      ]);
      new Function("b", `({ ${draw} }).draw(b)`)(brush);
      brush.wash([
        [0, clear(top, veil[0])],
        [0.12, clear(top, veil[0])],
        [0.36, clear(middle, veil[1])],
        [0.7, clear(middle, veil[1])],
        [1, clear(bottom, veil[2])],
      ]);
      return brush.canvas.toDataURL("image/png");
    },
    {
      draw: screen.draw.toString(),
      ground: screen.ground[tone],
      veil: screen.veil[tone],
      dark: tone === "dark",
      size: SCREEN_SIZE,
      scale,
    }
  );
  return sharp(Buffer.from(url.split(",")[1], "base64"))
    .removeAlpha()
    .webp({ quality, effort: 6, smartSubsample: true })
    .toBuffer();
}

const version = (body) => createHash("sha256").update(body).digest("hex").slice(0, 8);

async function main() {
  const browser = await chromium.launch(
    process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {}
  );
  try {
    const page = await browser.newPage();
    await page.setContent("<!doctype html>");
    await page.addScriptTag({ content: `window.createBrush = ${createBrush}` });
    await mkdir(outputDir, { recursive: true });

    const catalog = {};
    const drawn = [];
    for (const screen of SCREENS) {
      catalog[screen.name] = {};
      for (const tone of TONES) {
        const file = path.join(outputDir, `${screen.name}-${tone}.webp`);
        const skip = only.length > 0 && !only.includes(screen.name);
        const body = skip ? await readFile(file) : await draw(page, screen, tone);
        if (!skip) await writeFile(file, body);
        catalog[screen.name][tone] = version(body);
        drawn.push({ name: screen.name, tone, body });
      }
    }
    const config = await resolveConfig(catalogPath);
    await writeFile(
      catalogPath,
      await format(JSON.stringify(catalog), { ...config, filepath: catalogPath })
    );
    console.table(
      drawn.map(({ name, tone, body }) => ({
        picture: `${name}-${tone}`,
        kb: Number((body.length / 1024).toFixed(1)),
      }))
    );
    const total = drawn.reduce((sum, { body }) => sum + body.length, 0);
    console.log(`set ${(total / 1024).toFixed(0)} KB`);
    if (sheetPath) await screenSheet(browser, { drawn, sheetPath: path.resolve(sheetPath) });
  } finally {
    await browser.close();
  }
}

await main();
