/** Traced pixels as files: a still WebP, a small one, and a clip. */
import { spawn } from "node:child_process";
import sharp from "sharp";

/**
 * Pixels under this opacity have too few samples for a colour of their own. The rest
 * keep theirs: a bright rim is often one pixel wide and never quite opaque, and a rim
 * that takes its colour from inside every other pixel looks like a dotted line.
 */
const SOLID = 24;

const raw = (size, channels) => ({ raw: { width: size, height: size, channels } });

export function encodeStill(rgba, size, quality) {
  return sharp(rgba, raw(size, 4)).webp({ quality, alphaQuality: 90, effort: 6 }).toBuffer();
}

/** A figure in a square of its own, small enough for a row of them. */
export function encodeThumb(rgba, size, to) {
  return sharp(rgba, raw(size, 4))
    .resize(to, to, { kernel: "lanczos3" })
    .webp({ quality: 78, alphaQuality: 85, effort: 6 })
    .toBuffer();
}

/**
 * The colours of an object carried on over its edge, each level of a pyramid
 * filling what the finer one leaves empty. A hard edge against black would cost
 * the clip more than the object itself, and would shine through as a dark rim.
 */
function bleed(rgba, size) {
  const top = new Float32Array(size * size * 4);
  for (let i = 0; i < rgba.length; i += 4)
    if (rgba[i + 3] >= SOLID) top.set([rgba[i], rgba[i + 1], rgba[i + 2], 1], i);
  const levels = [{ side: size, data: top }];
  for (let { side, data } = levels[0]; side > 1; { side, data } = levels.at(-1)) {
    const half = Math.ceil(side / 2);
    const next = new Float32Array(half * half * 4);
    for (let y = 0; y < side; y += 1)
      for (let x = 0; x < side; x += 1)
        for (let c = 0; c < 4; c += 1)
          next[((y >> 1) * half + (x >> 1)) * 4 + c] += data[(y * side + x) * 4 + c];
    for (let i = 0; i < next.length; i += 4) {
      const weight = Math.max(1, next[i + 3]);
      for (let c = 0; c < 4; c += 1) next[i + c] /= weight;
    }
    levels.push({ side: half, data: next });
  }
  for (let level = levels.length - 2; level >= 0; level -= 1) {
    const { side, data } = levels[level];
    const { side: half, data: below } = levels[level + 1];
    const place = (at) => {
      const exact = Math.min(half - 1, Math.max(0, (at - 0.5) / 2));
      const low = Math.floor(exact);
      return [low, Math.min(half - 1, low + 1), exact - low];
    };
    for (let y = 0; y < side; y += 1)
      for (let x = 0; x < side; x += 1) {
        const i = (y * side + x) * 4;
        const empty = 1 - data[i + 3];
        if (empty <= 0) continue;
        const [x0, x1, fx] = place(x);
        const [y0, y1, fy] = place(y);
        for (let c = 0; c < 3; c += 1) {
          const at = (cx, cy) => below[(cy * half + cx) * 4 + c];
          const upper = at(x0, y0) * (1 - fx) + at(x1, y0) * fx;
          const lower = at(x0, y1) * (1 - fx) + at(x1, y1) * fx;
          data[i + c] += empty * (upper * (1 - fy) + lower * fy);
        }
        data[i + 3] = 1;
      }
  }
  return top;
}

/** One frame of a clip: the colours of every layer, and under them the mask they share. */
function clipFrame(layers, size) {
  const part = size * size * 3;
  const frame = Buffer.alloc(part * (layers.length + 1));
  layers.forEach((rgba, index) => {
    const colors = bleed(rgba, size);
    for (let i = 0; i < size * size; i += 1)
      for (let c = 0; c < 3; c += 1)
        frame[part * index + i * 3 + c] = Math.min(255, Math.max(0, colors[i * 4 + c]));
  });
  const mask = part * layers.length;
  for (let i = 0; i < size * size; i += 1)
    frame.fill(layers[0][i * 4 + 3], mask + i * 3, mask + i * 3 + 3);
  return frame;
}

/**
 * H.264, the one video format every phone decodes in hardware. No frame waits
 * for a later one, so a decoder gives them back in the order they were written,
 * and the colours are named: nobody has to guess the matrix or the gamma.
 * `ends` first and last frames get twice the bits: there the object stands still.
 */
export async function encodeClip(frames, size, { quality, ends = 0, file }) {
  const last = frames.length - 1;
  const zones = `zones=0,${ends - 1},b=2/${last - ends + 1},${last},b=2`;
  const colors = "colorspace=bt709:color_primaries=bt709:color_trc=iec61966-2-1:range=tv";
  const encoder = spawn(
    process.env.FFMPEG || "ffmpeg",
    [
      ["-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24"],
      ["-s", `${size}x${size * (frames[0].length + 1)}`, "-framerate", "30", "-i", "pipe:0"],
      ["-vf", `scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=${colors}`],
      ["-c:v", "libx264", "-preset", "veryslow", "-crf", String(quality), "-profile:v", "high"],
      ends ? ["-x264-params", zones] : [],
      ["-g", "999", "-bf", "0", "-movflags", "+faststart", "-map_metadata", "-1", file],
    ].flat(),
    { stdio: ["pipe", "inherit", "inherit"] }
  );
  const done = new Promise((resolve, reject) => {
    encoder.on("error", reject);
    encoder.on("close", (code) => (code ? reject(new Error(`ffmpeg: ${code}`)) : resolve()));
  });
  for (const layers of frames) encoder.stdin.write(clipFrame(layers, size));
  encoder.stdin.end();
  await done;
}
