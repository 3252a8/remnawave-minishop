/**
 * Draws the glass objects of the checkout windows into
 * `frontend/public/checkout-art/glass` and writes their catalogue for the Mini App:
 *
 *   npm --prefix frontend run generate:checkout-glass
 *   npm --prefix frontend run generate:checkout-glass -- --only crystal,ring
 *
 * The files are kept in the repository and no build runs this: it needs a video
 * card, Chrome and ffmpeg with libx264, and takes about an hour.
 * `--only` draws some objects anew and leaves the rest as they are, `--missing`
 * goes on with a set that was interrupted. `--large` draws only the large stills, a
 * quarter of an hour for all of them.
 *
 * Every object has a still picture, a large one for a place wider than that (the
 * background of a theme), a small one for rows of figures and a short clip of its
 * motion, cut to the square the object ever takes.
 */
import { createHash } from "node:crypto";
import { mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { format, resolveConfig } from "prettier";
import { encodeClip, encodeStill, encodeThumb } from "./encode.mjs";
import { glassSet, MOTIONS } from "./figures.mjs";
import { openTracer } from "./tracer.mjs";

const frontendRoot = path.resolve(fileURLToPath(new URL("../..", import.meta.url)));
const outputDir = path.join(frontendRoot, "public", "checkout-art", "glass");
const catalogPath = path.join(
  frontendRoot,
  "src",
  "lib",
  "appearance",
  "art",
  "glass.generated.json"
);

const STILL = { size: 720, samples: 8000, quality: 72 };
/** Four points in place of one: each needs fewer samples for the same calm glass. */
const LARGE = { size: 1440, samples: 4000, quality: 72 };
/** On a large screen an object takes 600 to 900 points: a smaller clip looks blurred there. */
const CLIP = { size: 720, samples: 2000, quality: 31 };
const THUMB = 128;
/** A quick look at the poses, to know the square they take. */
const OUTLINE = { size: 200, samples: 6 };
const MARGIN = 0.012;

const option = (name) => {
  const at = process.argv.indexOf(name);
  return at > 0 ? process.argv[at + 1] : "";
};
const only = option("--only").split(",").filter(Boolean);
const missingOnly = process.argv.includes("--missing");
const largeOnly = process.argv.includes("--large");

const round = (value) => Math.round(value * 1000) / 1000;

/** The smallest square around all of these poses: left, top, side, in shares of the picture. */
async function squareOf(tracer, poses) {
  const { size } = OUTLINE;
  let [left, top, right, bottom] = [size, size, 0, 0];
  for (const pose of poses) {
    const rgba = await tracer.trace(pose, OUTLINE);
    for (let i = 3; i < rgba.length; i += 4) {
      if (!rgba[i]) continue;
      const x = ((i - 3) / 4) % size;
      const y = Math.floor((i - 3) / 4 / size);
      [left, right] = [Math.min(left, x), Math.max(right, x + 1)];
      [top, bottom] = [Math.min(top, y), Math.max(bottom, y + 1)];
    }
  }
  const side = Math.max(right - left, bottom - top) / size + MARGIN * 2;
  const start = (from, to) => round((from + to) / 2 / size - side / 2);
  return [start(left, right), start(top, bottom), round(side)];
}

const isLarge = (file) => file.endsWith("-large.webp");

/** One version for all files of an object: they are only ever drawn together. The large
    ones, drawn by themselves too, have their own. */
async function versionOf(items, large = false) {
  const hash = createHash("sha256");
  const names = (await readdir(outputDir)).filter((file) => isLarge(file) === large).sort();
  for (const name of names.filter((file) => items.some((item) => isFileOf(file, item))))
    hash.update(await readFile(path.join(outputDir, name)));
  return hash.digest("hex").slice(0, 8);
}

/** "ring-dark-75.webp", "phones-ru-small.webp" belong to the items they are named after. */
function isFileOf(file, { file: own, name, variant }) {
  const small = [name, variant, "small.webp"].filter(Boolean).join("-");
  return file === small || file.startsWith(`${own}.`) || file.startsWith(`${own}-`);
}

const hex = (color) =>
  `#${color
    .map((c) =>
      Math.round(255 * c)
        .toString(16)
        .padStart(2, "0")
    )
    .join("")}`;

function luminance(color) {
  const [r, g, b] = color.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** The darker sky of the light studio: words in an object's colour are read on it. */
const STUDIO = luminance([0.765, 0.812, 0.839]);

/** The light of a tariff without a colour of its own, and its words in the light studio. */
function accents(tint) {
  let ink = tint.map((c) => c * 0.8);
  while ((STUDIO + 0.05) / (luminance(ink) + 0.05) < 4.6) ink = ink.map((c) => c * 0.97);
  return { dark: hex(tint.map((c) => Math.min(1, c * 0.9 + 0.06))), light: hex(ink) };
}

/** A pose of the clip: of what it shows on its own way, or of an object that turns to and fro. */
const clipPose = ({ turn, pose }, t) => (turn ? { yaw: turn * (t - 0.5) } : pose(t));

/** How the Mini App finds the filling of an object that turns: the camera it was drawn with. */
const cameraOf = ({ turn: [tilt, yaw], zoom, motion }) => {
  const { turn } = MOTIONS[motion];
  return turn && { camera: { tilt, yaw, turn, zoom } };
};

/** The still to show when nothing moves, large. */
async function drawLarge(tracer, item, square) {
  const started = performance.now();
  const motion = MOTIONS[item.motion];
  const pose = { ...item, ...motion.pose(motion.states[0]) };
  const rgba = await tracer.trace(pose, { ...LARGE, box: square });
  const body = await encodeStill(rgba, LARGE.size, LARGE.quality);
  await writeFile(path.join(outputDir, `${item.file}-large.webp`), body);
  console.log(item.file, `large ${Math.round((performance.now() - started) / 1000)} s`);
}

async function draw(tracer, item, square) {
  const motion = MOTIONS[item.motion];
  const still = { ...STILL, ...motion.still };
  const look = { ...CLIP, ...motion.clip, ...item.clip };
  const started = performance.now();
  const save = (name, body) => writeFile(path.join(outputDir, name), body);

  for (const [index, state] of motion.states.entries()) {
    const pose = { ...item, ...motion.pose(state) };
    const rgba = await tracer.trace(pose, { ...still, box: square });
    const suffix = index ? `-${Math.round(state * 100)}` : "";
    await save(`${item.file}${suffix}.webp`, await encodeStill(rgba, still.size, still.quality));
    if (!index && item.tone === "dark")
      await save(
        item.file.replace(/dark$/, "small.webp"),
        await encodeThumb(rgba, still.size, THUMB)
      );
  }

  const frames = [];
  for (let i = 0; i < motion.frames; i += 1) {
    const pose = { ...item, ...clipPose(motion, i / (motion.frames - 1)) };
    const layers = [];
    for (const layer of motion.layers ?? [{}])
      layers.push(await tracer.trace({ ...pose, ...layer }, { ...look, box: square }));
    frames.push(layers);
  }
  const { size, quality, ends } = look;
  const file = path.join(outputDir, `${item.file}.mp4`);
  await encodeClip(frames, size, { quality, ends, file });
  console.log(item.file, `${Math.round((performance.now() - started) / 1000)} s`);
}

/** Every file an item has; the clip is written last. */
const isDrawn = (files, items) => items.every((item) => files.includes(`${item.file}.mp4`));

async function saveCatalog(catalog) {
  const config = await resolveConfig(catalogPath);
  const text = await format(JSON.stringify(catalog), { ...config, filepath: catalogPath });
  await writeFile(catalogPath, text);
}

async function main() {
  await mkdir(outputDir, { recursive: true });
  const before = await readFile(catalogPath, "utf8").then(JSON.parse, () => ({}));
  const set = glassSet();
  const names = [...new Set(set.map((item) => item.name))];
  const catalog = Object.fromEntries(
    names.flatMap((name) => (before[name] ? [[name, before[name]]] : []))
  );
  const tracer = await openTracer();
  try {
    for (const name of only.length ? only : names) {
      const items = set.filter((item) => item.name === name);
      if (largeOnly) {
        for (const item of items) await drawLarge(tracer, item, catalog[name].square);
        catalog[name] = { ...catalog[name], large: await versionOf(items, true) };
        await saveCatalog(catalog);
        continue;
      }
      const drawn = missingOnly && isDrawn(await readdir(outputDir), items);
      if (drawn && catalog[name]) continue;
      const [dark] = items;
      const motion = MOTIONS[dark.motion];
      const poses = Array.from({ length: 9 }, (_, i) => ({ ...dark, ...clipPose(motion, i / 8) }));
      const square = await squareOf(tracer, poses);
      for (const item of drawn ? [] : items) {
        await draw(tracer, item, square);
        await drawLarge(tracer, item, square);
      }
      catalog[name] = {
        motion: dark.motion,
        square,
        ...cameraOf(dark),
        accent: dark.accent ?? accents(dark.tint),
        version: await versionOf(items),
        large: await versionOf(items, true),
      };
      await saveCatalog(catalog);
    }
  } finally {
    await tracer.close();
  }
  for (const file of await readdir(outputDir))
    if (!set.some((item) => isFileOf(file, item))) await rm(path.join(outputDir, file));
}

await main();
