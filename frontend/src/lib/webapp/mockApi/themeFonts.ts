/**
 * The demo's upload of a theme's font (`POST /admin/appearance/fonts`): the server keeps
 * it in the media library; the demo answers with the file itself as a data address,
 * checked by its signature as the server checks it (`prepare_theme_font`).
 */
const FONT_MAX_BYTES = 300 * 1024;
const SIGNATURES: [number[], string][] = [
  [[0x77, 0x4f, 0x46, 0x32], "woff2"],
  [[0x77, 0x4f, 0x46, 0x46], "woff"],
  [[0x00, 0x01, 0x00, 0x00], "ttf"],
  [[0x74, 0x72, 0x75, 0x65], "ttf"],
  [[0x4f, 0x54, 0x54, 0x4f], "otf"],
];

export async function demoFontUpload(options: RequestInit) {
  const file = options.body instanceof FormData ? options.body.get("file") : null;
  if (!(file instanceof File)) return { ok: false, error: "theme_font_invalid" };
  if (file.size > FONT_MAX_BYTES) return { ok: false, error: "theme_font_too_large" };
  const bytes = new Uint8Array(await file.arrayBuffer());
  const kind = SIGNATURES.find(([magic]) => magic.every((byte, index) => bytes[index] === byte));
  if (!kind || bytes.length < 64) return { ok: false, error: "theme_font_unsupported" };
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 8192)
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const sha256 = [...new Uint8Array(digest)]
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
  return { ok: true, url: `data:font/${kind[1]};base64,${btoa(binary)}`, sha256 };
}
