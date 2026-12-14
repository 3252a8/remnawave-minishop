/** A drawn picture as a small WebP with a transparent background. */
import sharp from "sharp";

const QUALITY = 82;
/** Steps of opacity: the grain hides them, except at the very edge, which keeps them all. */
const ALPHA_STEP = 4;
const FINE_ALPHA = 28;
/** Below this opacity a pixel's own colour is rounding noise: it takes the colour around it. */
const TRUSTED_ALPHA = 64;

/** The colours of the picture without its edges, for the pixels that are almost clear. */
async function colorsAround(source, { width, height }) {
  const small = await sharp(source)
    .resize(Math.round(width / 16), Math.round(height / 16))
    .ensureAlpha()
    .raw()
    .toBuffer({ resolveWithObject: true });
  const { data, info } = small;
  const rgb = Buffer.alloc((data.length / 4) * 3);
  for (let y = 0, o = 0; y < info.height; y += 1) {
    for (let x = 0; x < info.width; x += 1, o += 3) {
      // The nearest painted cells count most, a far one only when nothing is near.
      const sum = [0, 0, 0, 0];
      for (let i = 0; i < data.length; i += 4) {
        const dx = ((i / 4) % info.width) - x;
        const dy = Math.floor(i / 4 / info.width) - y;
        const weight = data[i + 3] / (1 + dx * dx + dy * dy) ** 2;
        for (let c = 0; c < 3; c += 1) sum[c] += data[i + c] * weight;
        sum[3] += weight;
      }
      for (let c = 0; c < 3; c += 1) rgb[o + c] = sum[c] / sum[3];
    }
  }
  return sharp(rgb, { raw: { width: info.width, height: info.height, channels: 3 } })
    .resize(width, height, { fit: "fill", kernel: "cubic" })
    .raw()
    .toBuffer();
}

export async function encodePicture(png) {
  const { data, info } = await sharp(png).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const around = await colorsAround(png, info);
  for (let i = 0, o = 0; i < data.length; i += 4, o += 3) {
    const own = Math.min(1, data[i + 3] / TRUSTED_ALPHA);
    for (let c = 0; c < 3; c += 1) data[i + c] = data[i + c] * own + around[o + c] * (1 - own);
    if (data[i + 3] > FINE_ALPHA)
      data[i + 3] = Math.min(255, Math.round(data[i + 3] / ALPHA_STEP) * ALPHA_STEP);
  }
  const raw = { width: info.width, height: info.height, channels: 4 };
  return sharp(data, { raw }).webp({ quality: QUALITY, effort: 6 }).toBuffer();
}

/** A copy a few pixels wide: stretched, it already shows the colours of a soft picture. */
export async function encodeTiny(png, width) {
  const body = await sharp(png).resize(width).webp({ quality: 50, alphaQuality: 60, effort: 6 });
  return `data:image/webp;base64,${(await body.toBuffer()).toString("base64")}`;
}
