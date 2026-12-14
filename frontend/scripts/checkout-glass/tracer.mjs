/* global document, window */
/**
 * Traces the objects in a page of a real browser: WebGL2 with float textures on
 * the video card. Every sample is one draw of the whole frame added to the sum.
 */
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import { drawingField } from "./field.mjs";
import { phoneScreen } from "./phoneScreen.mjs";

const here = (name) => fileURLToPath(new URL(name, import.meta.url));
const scene = (name) => readFile(here(`./scene/${name}.glsl`), "utf8");

const HEADER = `#version 300 es
precision highp float;
precision highp sampler2D;
out vec4 color;
uniform sampler2D sums, outline, filling, phoneScreen;
uniform float frame, full, drawingScale, halfDepth, bevel, zoom, density, dispersion, param;
uniform vec2 corner;
uniform vec3 turn, tint;`;

const font = (part) => readFile(here(`../../public/fonts/Manrope-${part}.woff2`), "base64");

/** Runs in the page. */
function createTracer({ drawingField, phoneScreen }) {
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl2", { antialias: false });
  gl.getExtension("EXT_color_buffer_float");
  gl.getExtension("OES_texture_float_linear");
  const programs = new Map();
  const textures = new Map();

  function compile(type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    return shader;
  }

  function program(source) {
    if (programs.has(source)) return programs.get(source);
    const made = gl.createProgram();
    const corners = `#version 300 es
      void main() {
        vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
        gl_Position = vec4(p * 2. - 1., 0, 1);
      }`;
    gl.attachShader(made, compile(gl.VERTEX_SHADER, corners));
    gl.attachShader(made, compile(gl.FRAGMENT_SHADER, source));
    gl.linkProgram(made);
    if (!gl.getProgramParameter(made, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(made));
    programs.set(source, made);
    return made;
  }

  function texture(key, make) {
    if (textures.has(key)) return textures.get(key);
    const made = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, made);
    make();
    for (const side of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER])
      gl.texParameteri(gl.TEXTURE_2D, side, gl.LINEAR);
    for (const side of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
      gl.texParameteri(gl.TEXTURE_2D, side, gl.CLAMP_TO_EDGE);
    textures.set(key, made);
    return made;
  }

  function field(drawing) {
    return texture(JSON.stringify(drawing), () => {
      const { size, data } = drawingField(drawing);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, size, size, 0, gl.RED, gl.FLOAT, data);
    });
  }

  function target(size) {
    const sum = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, sum);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA32F, size, size);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    const frame = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, sum, 0);
    return { sum, frame };
  }

  /** Lets the page breathe without the delay of a timer. */
  const breath = () =>
    new Promise((resolve) => {
      const { port1, port2 } = new MessageChannel();
      port1.onmessage = resolve;
      port2.postMessage(0);
    });

  const tone = (x) =>
    Math.min(1, Math.max(0, (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)));

  /** The pixels of a square part of the picture: `box` is its corner and side, in shares. */
  return async ({ source, item, box, size, samples }) => {
    canvas.width = canvas.height = size;
    const made = program(source);
    gl.useProgram(made);
    const at = (name) => gl.getUniformLocation(made, name);
    const full = size / box[2];
    const numbers = {
      full,
      drawingScale: item.scale,
      halfDepth: item.depth,
      bevel: item.bevel,
      zoom: item.zoom,
      density: item.density,
      dispersion: item.dispersion,
      param: item.param ?? 0,
    };
    for (const [name, value] of Object.entries(numbers)) gl.uniform1f(at(name), value);
    // The picture is counted from its top, pixels of the card from the bottom.
    gl.uniform2f(at("corner"), box[0] * full, (1 - box[1] - box[2]) * full);
    const [x, y, z] = item.turn;
    gl.uniform3f(at("turn"), x, y + (item.yaw ?? 0), z);
    gl.uniform3f(at("tint"), ...item.tint);

    const { fill, line, width, letter } = item;
    const inputs = [
      field({ fill, line, width, letter }),
      field(item.filled ?? {}),
      texture(`screen ${item.words} ${item.tone}`, () => {
        const drawn = phoneScreen(item.tone === "light", item.phoneWords);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, drawn);
      }),
    ];
    ["outline", "filling", "phoneScreen"].forEach((name, index) => {
      gl.activeTexture(gl.TEXTURE1 + index);
      gl.bindTexture(gl.TEXTURE_2D, inputs[index]);
      gl.uniform1i(at(name), index + 1);
    });
    gl.uniform1i(at("sums"), 0);
    gl.activeTexture(gl.TEXTURE0);
    gl.viewport(0, 0, size, size);

    let [from, to] = [target(size), target(size)];
    for (let sample = 0; sample < samples; sample += 1) {
      gl.bindTexture(gl.TEXTURE_2D, from.sum);
      gl.bindFramebuffer(gl.FRAMEBUFFER, to.frame);
      gl.uniform1f(at("frame"), sample);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      [from, to] = [to, from];
      if (sample % 16 === 15) {
        gl.finish();
        await breath();
      }
    }
    const sums = new Float32Array(size * size * 4);
    gl.bindFramebuffer(gl.FRAMEBUFFER, from.frame);
    gl.readPixels(0, 0, size, size, gl.RGBA, gl.FLOAT, sums);
    for (const { sum, frame } of [from, to]) {
      gl.deleteTexture(sum);
      gl.deleteFramebuffer(frame);
    }

    const pixels = new Uint8Array(sums.length);
    for (let row = 0; row < size; row += 1) {
      for (let column = 0; column < size; column += 1) {
        const i = ((size - 1 - row) * size + column) * 4;
        const o = (row * size + column) * 4;
        const alpha = sums[i + 3] / samples;
        for (let c = 0; c < 3; c += 1)
          pixels[o + c] = alpha ? 255 * tone(sums[i + c] / samples / alpha) ** (1 / 2.2) : 0;
        pixels[o + 3] = 255 * alpha;
      }
    }
    return pixels.toBase64();
  };
}

export async function openTracer() {
  const [shapes, light, trace, words, latin, cyrillic] = await Promise.all([
    scene("shapes"),
    scene("light"),
    scene("trace"),
    readFile(here("./phoneWords.json"), "utf8").then(JSON.parse),
    font("Latin"),
    font("Cyrillic"),
  ]);
  const browser = await chromium.launch({
    channel: process.env.PLAYWRIGHT_CHANNEL || "chrome",
    args: ["--enable-gpu", "--ignore-gpu-blocklist"],
  });
  const page = await browser.newPage();
  const face = (file, range) => `@font-face {
    font-family: Manrope; font-weight: 400 800; unicode-range: ${range};
    src: url(data:font/woff2;base64,${file});
  }`;
  const faces = face(latin, "U+0-2FF, U+2000-22FF") + face(cyrillic, "U+400-4FF");
  await page.setContent(`<!doctype html><style>${faces}</style>`);
  // A Latin letter and a Cyrillic one: each asks for its own file.
  await page.evaluate(() => document.fonts.load("800 40px Manrope", "A\u0416"));
  await page.evaluate(
    `window.trace = (${createTracer})({ drawingField: ${drawingField}, phoneScreen: ${phoneScreen} })`
  );

  return {
    /** RGBA of one pose, `size` x `size`. */
    async trace(item, { box = [0, 0, 1], size, samples }) {
      const source = [
        HEADER,
        `const bool DAY = ${item.tone === "light"}, PHONES = ${item.solid === "phones"};`,
        `const bool filled = ${Boolean(item.filled)};`,
        shapes,
        `vec3 object(vec3 p) { return ${item.solid ?? (item.filled ? "filledPlate" : "plate")}(p); }`,
        light,
        trace,
      ].join("\n");
      const job = { source, item: { ...item, phoneWords: words[item.words] }, box, size, samples };
      return Buffer.from(await page.evaluate((what) => window.trace(what), job), "base64");
    },
    close: () => browser.close(),
  };
}
