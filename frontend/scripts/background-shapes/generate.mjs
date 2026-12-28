/* global document, window */
/**
 * Renders the forms of the background `shapes` and the garland of the effects into
 * `public/checkout-art/shapes`:
 *
 *   npm --prefix frontend run generate:background-shapes
 *   npm --prefix frontend run generate:background-shapes -- rings
 *
 * The garland (`garland.glsl`) is one tile in its own colours: the wire with its bulbs, and
 * the light of the even and of the odd ones, which `styles/effects/fall.css` lights in turn.
 *
 * A form is path traced by a fragment shader (`scene.glsl`) in a neutral grey, once with
 * the light of the dark scheme and once with that of the light one, on a transparent
 * background. `styles/theme-background.css` lays the theme's two colours under it. The grain
 * is not baked in: it would not compress, and a theme may switch it off.
 *
 * Browsers keep a picture for a year by its address: after a change raise `?v=` where the
 * pictures are named (`theme-background.css`, `ThemeBackgroundStep.svelte`).
 *
 * It needs Chrome with a graphics card (`--use-angle`), so the pictures are kept in the
 * repository and are not drawn by the build.
 */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import sharp from "sharp";

const frontendRoot = path.resolve(fileURLToPath(new URL("../..", import.meta.url)));
const outputDir = path.join(frontendRoot, "public", "checkout-art", "shapes");

/** The forms by their number in the shader; the ribbons fill a wide screen. */
const FORMS = [
  { name: "spheres", size: 1200 },
  { name: "rings", size: 1200 },
  { name: "ribbons", size: 1600 },
];
const TONES = ["dark", "light"];
/** A tile of the garland by the parts of its shader, six bulbs wide. */
const GARLAND = { parts: ["wire", "even", "odd"], width: 1080, height: 324 };
/** Enough samples to leave no noise: noise takes most of a picture's bytes. */
const SAMPLES = 2500;
const WEBP = { quality: 78, alphaQuality: 85, effort: 6, smartSubsample: true };

/** Sets the shader up in the page and gives `window.renderForm`. */
function prepare(fragmentSource) {
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl2");
  gl.getExtension("EXT_color_buffer_float");
  const vertexSource = `#version 300 es
    void main() {
      vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
      gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
    }`;
  const program = gl.createProgram();
  for (const [type, source] of [
    [gl.VERTEX_SHADER, vertexSource],
    [gl.FRAGMENT_SHADER, fragmentSource],
  ]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
      throw new Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  gl.useProgram(program);

  const target = (size, height) => {
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA32F, size, height);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    const buffer = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, buffer);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    return { texture, buffer };
  };

  window.renderForm = async ({ form, light, size, height = size, samples, garland }) => {
    let [from, to] = [target(size, height), target(size, height)];
    gl.viewport(0, 0, size, height);
    const place = (name) => gl.getUniformLocation(program, name);
    gl.uniform1i(place("shape"), form);
    gl.uniform1i(place("light"), light ? 1 : 0);
    gl.uniform2f(place("res"), size, height);
    for (let sample = 0; sample < samples; sample += 1) {
      gl.bindTexture(gl.TEXTURE_2D, from.texture);
      gl.bindFramebuffer(gl.FRAMEBUFFER, to.buffer);
      gl.uniform1f(place("frame"), sample);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      [from, to] = [to, from];
      // The screen of whoever runs it stays alive.
      if (sample % 4 === 3) {
        gl.finish();
        await new Promise((resolve) => setTimeout(resolve, 4));
      }
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, from.buffer);
    const sums = new Float32Array(size * height * 4);
    gl.readPixels(0, 0, size, height, gl.RGBA, gl.FLOAT, sums);

    const pixels = new Uint8Array(size * height * 4);
    const exposure = light ? 0.6 : 0.72;
    for (let y = 0; y < height; y += 1)
      for (let x = 0; x < size; x += 1) {
        const source = ((height - 1 - y) * size + x) * 4;
        const out = (y * size + x) * 4;
        const alpha = sums[source + 3] / samples;
        if (garland) {
          // In its own colours; the light parts are drawn as they show.
          for (let channel = 0; channel < 3 && alpha > 0; channel += 1)
            pixels[out + channel] =
              255 * Math.min(1, sums[source + channel] / samples / alpha) ** (form ? 0.8 : 1 / 2.2);
          pixels[out + 3] = 255 * alpha;
          continue;
        }
        const value = alpha > 0 ? (sums[source] / samples / alpha) * exposure : 0;
        const toned = Math.min(1, (value * (1 + value / 9)) / (1 + value)) ** (1 / 2.2);
        pixels.fill(255 * toned, out, out + 3);
        pixels[out + 3] = 255 * alpha;
      }
    let binary = "";
    for (let at = 0; at < pixels.length; at += 32768)
      binary += String.fromCharCode(...pixels.subarray(at, at + 32768));
    return btoa(binary);
  };
}

const chosen = process.argv.slice(2);
const browser = await chromium.launch({
  channel: "chrome",
  args: ["--enable-gpu", "--ignore-gpu-blocklist"],
});
const save = async (name, drawn, width, height, options) => {
  const raw = { width, height, channels: 4 };
  const picture = await sharp(Buffer.from(drawn, "base64"), { raw }).webp(options).toBuffer();
  await writeFile(path.join(outputDir, `${name}.webp`), picture);
  console.log(`${name}.webp ${(picture.length / 1024).toFixed(0)} KB`);
};
const program = async (file) => {
  const page = await browser.newPage();
  await page.evaluate(prepare, await readFile(new URL(file, import.meta.url), "utf8"));
  return (job) => page.evaluate((given) => window.renderForm(given), job);
};
try {
  await mkdir(outputDir, { recursive: true });
  const draw = await program("./scene.glsl");
  for (const [form, { name, size }] of FORMS.entries()) {
    if (chosen.length && !chosen.includes(name)) continue;
    for (const tone of TONES) {
      const drawn = await draw({ form, light: tone === "light", size, samples: SAMPLES });
      await save(`${name}-${tone}`, drawn, size, size, WEBP);
    }
  }
  if (!chosen.length || chosen.includes("garland")) {
    const { parts, width, height } = GARLAND;
    const hang = await program("./garland.glsl");
    for (const [form, part] of parts.entries()) {
      const drawn = await hang({ form, size: width, height, samples: 260, garland: true });
      await save(`garland-${part}`, drawn, width, height, { ...WEBP, quality: 82 });
    }
  }
} finally {
  await browser.close();
}
