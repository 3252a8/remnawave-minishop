import { describe, expect, it } from "vitest";

import { preparePicture } from "./checkoutPictureFile";
import { readPictureHead } from "./checkoutPictureHead";

const bytes = (...parts: (string | number[])[]) =>
  Uint8Array.from(
    parts.flatMap((part) =>
      typeof part === "string" ? [...part].map((char) => char.charCodeAt(0)) : part
    )
  );
const uint32 = (value: number) => [
  value >>> 24,
  (value >>> 16) & 255,
  (value >>> 8) & 255,
  value & 255,
];
const uint16 = (value: number) => [value >> 8, value & 255];
const head = (data: Uint8Array<ArrayBuffer>) => readPictureHead(data.buffer);

const png = (width: number, height: number, ...chunks: string[]) =>
  bytes(
    [0x89, 0x50, 0x4e, 0x47, 13, 10, 26, 10],
    uint32(13),
    "IHDR",
    uint32(width),
    uint32(height),
    [8, 6, 0, 0, 0],
    uint32(0),
    ...chunks.flatMap((chunk) => [uint32(0), chunk, uint32(0)])
  );
const webp = (type: string, data: number[], filling = 0) =>
  bytes("RIFF", [0, 0, 0, 0], "WEBP", type, [0, 0, 0, 0], data, Array<number>(filling).fill(0));
const extended = (flags: number, filling = 0) =>
  webp("VP8X", [flags, 0, 0, 0, 0x7f, 0x07, 0, 0x37, 0x04, 0], filling);
const jpeg = (width: number, height: number, orientation = 0) =>
  bytes(
    [0xff, 0xd8],
    orientation
      ? [0xff, 0xe1, ...uint16(34), ...bytes("Exif", [0, 0], "MM", [0, 42], uint32(8))]
      : [],
    orientation
      ? [...uint16(1), ...uint16(0x0112), ...uint16(3), ...uint32(1), ...uint16(orientation), 0, 0]
      : [],
    orientation ? uint32(0) : [],
    [0xff, 0xc4, 0, 3, 0],
    [0xff, 0xc2, 0, 17, 8, ...uint16(height), ...uint16(width), 3, 0, 0, 0]
  );

describe("the head of a picture", () => {
  it("tells the kind, the size and whether it moves", () => {
    expect(head(png(640, 480, "IDAT"))).toMatchObject({ kind: "png", width: 640, height: 480 });
    expect(head(png(8, 8, "IDAT", "acTL"))?.animated).toBe(false);
    expect(head(png(8, 8, "acTL", "IDAT"))?.animated).toBe(true);
    expect(head(extended(0x10))).toEqual({
      kind: "webp",
      width: 1920,
      height: 1080,
      animated: false,
      turned: false,
    });
    expect(head(extended(0x12))?.animated).toBe(true);
    expect(head(webp("VP8 ", [0, 0, 0, 0x9d, 1, 0x2a, 0x40, 1, 0xf0, 0, 0]))).toMatchObject({
      width: 320,
      height: 240,
    });
    // 14 bits of the width, 14 of the height, each less by one.
    const bits = (300 - 1) | ((200 - 1) << 14);
    const lossless = webp("VP8L", [0x2f, ...uint32(bits).reverse(), 0, 0]);
    expect(head(lossless)).toMatchObject({ width: 300, height: 200 });
  });

  it("reads a JPEG whatever its coding and finds a quarter turn", () => {
    expect(head(jpeg(4000, 3000))).toEqual({
      kind: "jpg",
      width: 4000,
      height: 3000,
      animated: false,
      turned: false,
    });
    expect(head(jpeg(4000, 3000, 3))?.turned).toBe(false);
    expect(head(jpeg(4000, 3000, 6))?.turned).toBe(true);
  });

  it("knows nothing of another or a cut file", () => {
    expect(head(bytes("GIF89a", uint32(0), uint32(0)))).toBeNull();
    expect(head(jpeg(4000, 3000).slice(0, 12))).toBeNull();
    expect(head(bytes([0x89, 0x50, 0x4e, 0x47]))).toBeNull();
    expect(head(bytes(""))).toBeNull();
  });
});

describe("a picture before it is sent", () => {
  const file = (data: BlobPart, name: string, type: string) => new File([data], name, { type });
  const big = new Uint8Array(301 * 1024);

  it("goes as it is when it fits, moves or is drawn with lines", async () => {
    const fitting = [
      file(png(800, 600, "IDAT"), "a.png", "image/png"),
      file(extended(0x12), "a.webp", "image/webp"),
      file("<svg/>", "a.svg", "image/svg+xml"),
      // What it is, the server says.
      file("GIF89a", "a.gif", "image/gif"),
    ];
    for (const item of fitting) expect(await preparePicture(item)).toBe(item);
  });

  it("is refused with the reason when nothing can be done about it", async () => {
    const problem = async (item: File) =>
      preparePicture(item).then(
        () => "",
        (cause: { problem?: string }) => cause.problem
      );
    expect(await problem(file(big, "a.svg", ""))).toBe("svg");
    expect(await problem(file(extended(0x12, big.length), "a.webp", "image/webp"))).toBe(
      "animated"
    );
    expect(await problem(file(big, "a.png", "image/png"))).toBe("unreadable");
    expect(await problem(file(png(20_000, 20_000, "IDAT"), "a.png", "image/png"))).toBe("input");
    const huge = file(new Uint8Array(40 * 1024 * 1024 + 1), "a.jpg", "image/jpeg");
    expect(await problem(huge)).toBe("input");
  });
});
