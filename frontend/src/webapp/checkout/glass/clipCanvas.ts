/**
 * Showing a clip with a transparent background: every frame holds the colours
 * over their mask, and no video element can put them together. The whole clip is
 * decoded once into textures, so it plays there and back, at any speed, with
 * neighbouring frames melted into each other. A ring has its colours twice, empty
 * and full, and the end of its filling is drawn between them.
 */
import type { ClipFile } from "./clipFile.js";
import { RING_FILLING } from "./ringPlane.js";
/** A matrix from the picture to the plane of the ring at a place of its clip. */
export type ClipPlane = (place: number) => Float32Array;

export type ClipCanvas = {
  /**
   * Draws a place of the clip, 0 to 1. With `melt` the two frames around it are mixed:
   * smooth while they are alike, a double picture when the object moves fast. `level`
   * is the share of a ring that is filled.
   */
  show(position: number, melt: boolean, level: number): void;
  destroy(): void;
};

const CORNERS = `
attribute vec2 at;
varying vec2 uv;
void main() {
  uv = at;
  gl_Position = vec4(at * 2. - 1., 0., 1.);
}`;

/** Colours and mask of a decoded frame become one picture, the first row at the top. */
const UNPACK = `
precision mediump float;
varying vec2 uv;
uniform sampler2D frame;
uniform float layer, layers;
void main() {
  // Half a point away from the next part of the frame, or it would shine in at the edge.
  float row = clamp(uv.y, .001, .999);
  vec3 color = texture2D(frame, vec2(uv.x, (row + layer) / (layers + 1.))).rgb;
  // Compressed black and white are a little off.
  float mask = texture2D(frame, vec2(uv.x, (row + layers) / (layers + 1.))).g;
  mask = clamp(mask * 1.04 - .02, 0., 1.);
  gl_FragColor = vec4(color * mask, mask);
}`;

const MELT = `
precision mediump float;
varying vec2 uv;
uniform sampler2D now, next;
uniform float share;
void main() {
  vec2 at = vec2(uv.x, 1. - uv.y);
  gl_FragColor = mix(texture2D(now, at), texture2D(next, at), share);
}`;

const FILL = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 uv;
uniform sampler2D now, next, nowFull, nextFull;
uniform float share;
${RING_FILLING}
void main() {
  vec2 at = vec2(uv.x, 1. - uv.y);
  gl_FragColor = mix(
    mix(texture2D(now, at), texture2D(next, at), share),
    mix(texture2D(nowFull, at), texture2D(nextFull, at), share),
    filling(at)
  );
}`;

function link(gl: WebGLRenderingContext, fragment: string): WebGLProgram {
  const program = gl.createProgram();
  for (const [type, source] of [
    [gl.VERTEX_SHADER, CORNERS],
    [gl.FRAGMENT_SHADER, fragment],
  ] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.bindAttribLocation(program, 0, "at");
  gl.linkProgram(program);
  return program;
}

function texture(gl: WebGLRenderingContext): WebGLTexture {
  const made = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, made);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  return made;
}

/** Whether this browser can decode a clip and draw it; the still picture stays otherwise. */
export function clipsWork(): boolean {
  return typeof VideoDecoder === "function" && typeof WebGLRenderingContext === "function";
}

const FRAME_US = 33_333;

async function decode(file: ClipFile, take: (frame: VideoFrame) => void): Promise<void> {
  let failure: unknown;
  const decoder = new VideoDecoder({
    output(frame) {
      try {
        if (!failure) take(frame);
      } catch (error) {
        failure = error;
      } finally {
        frame.close();
      }
    },
    error: (error) => (failure = error),
  });
  try {
    const { codec, description, width, height } = file;
    decoder.configure({ codec, description, codedWidth: width, codedHeight: height });
    file.frames.forEach((data, index) =>
      decoder.decode(
        new EncodedVideoChunk({
          type: index ? "delta" : "key",
          timestamp: index * FRAME_US,
          data,
        })
      )
    );
    await decoder.flush();
  } finally {
    if (decoder.state !== "closed") decoder.close();
  }
  if (failure) throw failure;
}

/**
 * Decodes a clip for a canvas. Rejects when anything on the way is missing; the
 * canvas then shows nothing. `signal` ends the work early; `plane` is of a clip of a ring.
 */
export async function openClip(
  canvas: HTMLCanvasElement,
  file: ClipFile,
  signal: AbortSignal,
  plane?: ClipPlane
): Promise<ClipCanvas> {
  const side = file.width;
  const layers = file.height / side - 1;
  if (layers !== (plane ? 2 : 1)) throw new Error("clip is of another kind");
  canvas.width = canvas.height = side;
  const gl = canvas.getContext("webgl", {
    alpha: true,
    antialias: false,
    depth: false,
    premultipliedAlpha: true,
    powerPreference: "low-power",
  });
  if (!gl) throw new Error("no WebGL");
  const destroy = () => {
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    canvas.width = canvas.height = 0;
  };
  try {
    gl.viewport(0, 0, side, side);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);

    const unpack = link(gl, UNPACK);
    const melt = link(gl, plane ? FILL : MELT);
    const source = texture(gl);
    const target = gl.createFramebuffer();
    /** Every frame by its layers. */
    const frames: WebGLTexture[][] = [];
    gl.useProgram(unpack);
    gl.uniform1f(gl.getUniformLocation(unpack, "layers"), layers);
    const layer = gl.getUniformLocation(unpack, "layer");
    gl.bindFramebuffer(gl.FRAMEBUFFER, target);
    await decode(file, (frame) => {
      if (signal.aborted || gl.isContextLost()) throw new Error("clip is not needed");
      gl.bindTexture(gl.TEXTURE_2D, source);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, frame);
      const pictures = Array.from({ length: layers }, (_, index) => {
        const picture = texture(gl);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, side, side, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, picture, 0);
        gl.bindTexture(gl.TEXTURE_2D, source);
        gl.uniform1f(layer, index);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        return picture;
      });
      frames.push(pictures);
    });
    if (signal.aborted) throw new Error("clip is not needed");
    // Asked once everything is under way: an earlier question would hold the page up
    // until the shaders are compiled.
    const linked = [unpack, melt].every((made) => gl.getProgramParameter(made, gl.LINK_STATUS));
    if (!linked || frames.length !== file.frames.length || gl.getError())
      throw new Error("clip was not decoded");

    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.deleteFramebuffer(target);
    gl.deleteTexture(source);
    gl.useProgram(melt);
    const uniform = (name: string) => gl.getUniformLocation(melt, name);
    ["now", "next", "nowFull", "nextFull"].forEach((name, unit) =>
      gl.uniform1i(uniform(name), unit)
    );
    const [share, filled, turned] = [uniform("share"), uniform("level"), uniform("plane")];
    const last = frames.length - 1;
    const put = (unit: number, picture: WebGLTexture) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, picture);
    };
    return {
      show(position, melting, level) {
        const place = Math.min(1, Math.max(0, position)) * last;
        const exact = melting ? place : Math.round(place);
        const now = Math.min(last, Math.floor(exact));
        [frames[now], frames[Math.min(last, now + 1)]].forEach((pictures, next) =>
          pictures.forEach((picture, index) => put(index * 2 + next, picture))
        );
        gl.uniform1f(share, exact - now);
        if (plane) {
          gl.uniformMatrix3fv(turned, false, plane(exact / last));
          gl.uniform1f(filled, level);
        }
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      },
      destroy,
    };
  } catch (error) {
    destroy();
    throw error;
  }
}
