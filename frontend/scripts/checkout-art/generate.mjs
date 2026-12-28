/* global document, window */
/**
 * Draws the built-in checkout pictures into `frontend/public/checkout-art` and
 * writes their catalogue for the Mini App:
 *
 *   npm --prefix frontend run generate:checkout-art
 *   npm --prefix frontend run generate:checkout-art -- --sheet <file.png>
 *
 * A picture is a small smooth WebP with a transparent background. The grain of
 * the whole set is one shared texture laid over it by the styles: baked in, it
 * would not compress. A tiny copy of each picture goes into the catalogue, so a
 * window has its colours in the very first frame.
 */
import { createHash } from "node:crypto";
import { mkdir, readdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import { format, resolveConfig } from "prettier";
import sharp from "sharp";
import { createBrush } from "./brush.mjs";
import { encodePicture, encodeTiny } from "./encode.mjs";
import { HEIGHT, PICTURES, WIDTH } from "./pictures.mjs";
import { contactSheet } from "./sheet.mjs";

const frontendRoot = path.resolve(fileURLToPath(new URL("../..", import.meta.url)));
const outputDir = path.join(frontendRoot, "public", "checkout-art");
const catalogPath = path.join(
  frontendRoot,
  "src",
  "lib",
  "appearance",
  "art",
  "pictures.generated.json"
);

/** Pixels per unit: blurred shapes need no more, hard edges do. */
const SCALE = { soft: 1, sharp: 1.8 };
const TINY_WIDTH = 16;
const GRAIN_SIZE = 192;
const TONES = ["light", "dark"];

const sheetIndex = process.argv.indexOf("--sheet");
const sheetPath = sheetIndex > 0 ? path.resolve(process.argv[sheetIndex + 1]) : "";

const bytes = (dataUrl) => Buffer.from(dataUrl.split(",")[1], "base64");

async function drawAll(page) {
  await page.addScriptTag({ content: `window.createBrush = ${createBrush}` });
  const drawn = [];
  for (const picture of PICTURES) {
    for (const tone of TONES) {
      const { url, lines } = await page.evaluate(
        ({ draw, light, dark, width, height, scale }) => {
          const brush = window.createBrush({ width, height, scale, dark, light });
          // The `draw` method of the catalogue, called on the brush of the page.
          new Function("b", `({ ${draw} }).draw(b)`)(brush);
          return { url: brush.canvas.toDataURL("image/png"), lines: brush.lines };
        },
        {
          draw: picture.draw.toString(),
          light: picture.light,
          dark: tone === "dark",
          width: WIDTH,
          height: HEIGHT,
          scale: picture.sharp ? SCALE.sharp : SCALE.soft,
        }
      );
      const png = bytes(url);
      const tiny = await encodeTiny(png, TINY_WIDTH);
      drawn.push({ picture, tone, lines, tiny, body: await encodePicture(png) });
    }
  }
  return drawn;
}

/** Grey noise of a fixed seed in a few levels: middle grey changes nothing under `overlay`. */
function drawGrain(page) {
  return page.evaluate((size) => {
    let seed = 20261212;
    const random = () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = size;
    const ctx = canvas.getContext("2d");
    const image = ctx.createImageData(size, size);
    for (let i = 0; i < image.data.length; i += 4) {
      const level = Math.round(random() * 7) / 7;
      image.data.fill(Math.round(64 + level * 127), i, i + 3);
      image.data[i + 3] = 255;
    }
    ctx.putImageData(image, 0, 0);
    return canvas.toDataURL("image/png");
  }, GRAIN_SIZE);
}

const version = (body) => createHash("sha256").update(body).digest("hex").slice(0, 8);

async function main() {
  const browser = await chromium.launch(
    process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {}
  );
  try {
    const page = await browser.newPage();
    await page.setContent("<!doctype html>");
    const drawn = await drawAll(page);
    const grain = await sharp(bytes(await drawGrain(page)))
      .toColourspace("b-w")
      .webp({ lossless: true, effort: 6 })
      .toBuffer();

    await mkdir(outputDir, { recursive: true });
    for (const name of await readdir(outputDir))
      if (name.endsWith(".webp")) await rm(path.join(outputDir, name));

    const catalog = { width: WIDTH, height: HEIGHT, grain: version(grain), pictures: {} };
    let total = grain.length;
    await writeFile(path.join(outputDir, "grain.webp"), grain);
    for (const { picture, tone, lines, body, tiny } of drawn) {
      await writeFile(path.join(outputDir, `${picture.name}-${tone}.webp`), body);
      total += body.length;
      const entry = (catalog.pictures[picture.name] ??= { dot: picture.dot, lines });
      entry[tone] = { accent: picture.accent[tone], version: version(body), tiny };
      if (tone === "dark" && picture.light) entry.dark.edge = picture.light[0];
    }
    const config = await resolveConfig(catalogPath);
    await writeFile(
      catalogPath,
      await format(JSON.stringify(catalog), { ...config, filepath: catalogPath })
    );

    const sizes = drawn.map(({ picture, tone, body }) => ({
      picture: `${picture.name}-${tone}`,
      kb: Number((body.length / 1024).toFixed(1)),
    }));
    console.table(sizes);
    console.log(
      `grain ${(grain.length / 1024).toFixed(1)} KB, set ${(total / 1024).toFixed(0)} KB`
    );
    if (sheetPath) await contactSheet(browser, { drawn, grain, sheetPath });
  } finally {
    await browser.close();
  }
}

await main();
