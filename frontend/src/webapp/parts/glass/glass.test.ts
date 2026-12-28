import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { glassView } from "$lib/appearance/art/glass.js";
import { clipsWork } from "./clipCanvas.js";
import { loadClip, readClip } from "./clipFile.js";
import {
  glassFilling,
  glassMayMove,
  glassPlayhead,
  restingPlace,
  slowFrames,
  startingPlace,
} from "./glassMotion.js";
import { ringPlane } from "./ringPlane.js";
import { stageLines } from "./stageLines.js";

const file = readFileSync(
  new URL("../../../../public/checkout-art/glass/crystal-dark.mp4", import.meta.url),
  "latin1"
);
const bytes = () => Uint8Array.from(file, (letter) => letter.charCodeAt(0)).buffer;

describe("a clip of the set", () => {
  it("says how to decode it and has all its frames", () => {
    const clip = readClip(bytes());
    expect(clip.codec).toMatch(/^avc1\.64[0-9a-f]{4}$/);
    expect(clip.description[0]).toBe(1);
    expect([clip.width, clip.height]).toEqual([720, 1440]);
    expect(clip.frames).toHaveLength(29);
    // Each frame is a whole number of pieces, each with its length before it.
    for (const frame of clip.frames) {
      const view = new DataView(frame.buffer, frame.byteOffset, frame.byteLength);
      let at = 0;
      while (at < frame.byteLength) at += 4 + view.getUint32(at);
      expect(at).toBe(frame.byteLength);
    }
  });

  it("is refused when it is something else", () => {
    expect(() => readClip(new ArrayBuffer(0))).toThrow();
    expect(() => readClip(new TextEncoder().encode("<!doctype html>").buffer)).toThrow();
  });

  it("is asked for once, and again after a failure", async () => {
    const answers = [new Response("", { status: 503 }), new Response(bytes())];
    const fetched = vi.fn(async () => answers.shift()!);
    vi.stubGlobal("fetch", fetched);
    await expect(loadClip("/a.mp4")).rejects.toThrow("503");
    const [first, second] = [loadClip("/a.mp4"), loadClip("/a.mp4")];
    expect((await first).frames).toBe((await second).frames);
    expect(fetched).toHaveBeenCalledTimes(2);
    vi.unstubAllGlobals();
  });
});

/** All places a playhead goes through in so many seconds. */
function walk(head: ReturnType<typeof glassPlayhead>, seconds: number): number[] {
  const places: number[] = [];
  for (let time = 0; time < seconds; time += 1 / 60) {
    const place = head.next(1 / 60);
    if (place === null) break;
    places.push(place);
  }
  return places;
}
const longestStep = (places: number[]) =>
  Math.max(...places.slice(1).map((place, index) => Math.abs(place - places[index])));

describe("the motion of an object", () => {
  it("starts from the pose of its picture, without a jump", () => {
    for (const motion of ["sway", "spin", "arrive"] as const) {
      const places = walk(glassPlayhead(motion), 4);
      expect(Math.abs(places[0] - startingPlace(motion)), motion).toBeLessThan(0.02);
      expect(longestStep(places), motion).toBeLessThan(0.03);
    }
  });

  it("sways on and on, or once where the motion is subtle", () => {
    for (const motion of ["sway", "fill"] as const) {
      const going = walk(glassPlayhead(motion), 20);
      expect(going.length, motion).toBeGreaterThan(1190);
      expect(Math.min(...going), motion).toBeLessThan(0.02);
      expect(Math.max(...going), motion).toBeGreaterThan(0.98);
      const once = walk(glassPlayhead(motion, true), 20);
      expect(once.length, motion).toBeLessThan(400);
      expect(longestStep(once), motion).toBeLessThan(0.03);
      expect(once.at(-1), motion).toBeCloseTo(0.5, 1);
    }
  });

  it("ends where the still picture stands", () => {
    for (const motion of ["spin", "arrive"] as const)
      expect(walk(glassPlayhead(motion), 5).at(-1)).toBe(1);
    expect([restingPlace("arrive", 0), restingPlace("sway", 0), restingPlace("fill", 0.7)]).toEqual(
      [1, 0.5, 0.7]
    );
  });
});

describe("the filling of a ring", () => {
  it("follows a share wherever it goes and then rests exactly there", () => {
    let level = 0.64;
    const filling = glassFilling(0, () => level);
    expect(walk(filling, 5).at(-1)).toBe(0.64);
    level = 0.9;
    expect(walk(filling, 5).at(-1)).toBe(0.9);
    level = 0.5;
    expect(walk(filling, 5).at(-1)).toBe(0.5);
    expect(filling.next(1 / 60)).toBeNull();
  });

  it("starts and stops softly and never passes its place", () => {
    const places = walk(
      glassFilling(0, () => 1),
      5
    );
    const steps = places.map((place, index) => place - (places[index - 1] ?? 0));
    expect(Math.min(...steps)).toBeGreaterThanOrEqual(0);
    expect(steps[0]).toBeLessThan(0.01);
    const changes = steps.slice(1).map((step, index) => Math.abs(step - steps[index]));
    expect(Math.max(...changes)).toBeLessThan(0.01);
  });

  it("lies on the ring of the picture, however it is turned", () => {
    const { camera, square } = glassView("ring", { tone: "dark" });
    const on = (place: number, x: number, y: number) => {
      const m = ringPlane(camera!, square, place);
      const [px, py, far] = [0, 1, 2].map((i) => m[i] * x + m[3 + i] * y + m[6 + i]);
      return [px / far, py / far];
    };
    // The hole is in the middle of every pose, and the glass around it.
    for (const place of [0, 0.5, 1]) {
      expect(Math.hypot(...on(place, 0.5, 0.5))).toBeLessThan(0.2);
      const [, top] = on(place, 0.5, 0.1);
      expect(top).toBeGreaterThan(0.6);
      expect(on(place, 0.9, 0.5)[0]).toBeGreaterThan(0.6);
    }
  });
});

describe("standing still", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("is chosen by the template, the network and the browser", () => {
    expect(glassMayMove("smooth")).toBe(true);
    expect(glassMayMove("none")).toBe(false);
    vi.stubGlobal("navigator", { connection: { saveData: true } });
    expect(glassMayMove("smooth")).toBe(false);
    vi.stubGlobal("navigator", { connection: { effectiveType: "slow-2g" } });
    expect(glassMayMove("smooth")).toBe(false);
    vi.stubGlobal("navigator", { connection: { effectiveType: "4g" } });
    expect(glassMayMove("smooth")).toBe(true);
    // No decoder here: the still picture stays.
    expect(clipsWork()).toBe(false);
  });

  it("is better than slow frames, and a pause of the page is not slowness", () => {
    const run = (frames: number[]) => {
      const slow = slowFrames();
      return frames.some((frame) => slow(frame));
    };
    expect(run(Array(60).fill(16))).toBe(false);
    expect(run(Array(60).fill(60))).toBe(true);
    expect(run([...Array(12).fill(16), 5000, ...Array(12).fill(16)])).toBe(false);
  });
});

it("draws the same lines round the same object", () => {
  expect(stageLines("ring").lines).toHaveLength(3);
  expect(stageLines("shield")).toBe(stageLines("shield"));
  expect(stageLines(null).lines.length).toBeGreaterThan(0);
});
