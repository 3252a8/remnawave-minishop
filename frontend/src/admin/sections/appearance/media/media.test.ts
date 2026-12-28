import { describe, expect, it } from "vitest";
import type { CheckoutPicture } from "$lib/admin/checkoutLayoutsApi";
import { fileKind, fileOff, tabOf, uploadedNumber } from "./media";

const picture = (sha: string, at: string): CheckoutPicture => ({
  url: `/api/checkout-layouts/assets/${sha.repeat(64)}.webp`,
  sha256: sha.repeat(64),
  content_type: "image/webp",
  size: 1,
  created_at: at,
  used_in: [],
  themes: [],
  tariffs: [],
});

describe("the media library", () => {
  it("tells a file's kind by its address or the demo's inline file", () => {
    expect(fileKind("/api/checkout-layouts/assets/aa.jpg")).toBe("jpg");
    expect(fileKind("/webapp-uploaded-logo/logo-1.svg?v=2")).toBe("svg");
    expect(fileKind("data:image/svg+xml;base64,AAA")).toBe("svg");
    expect(fileKind("data:image/jpeg;base64,AAA")).toBe("jpg");
  });

  it("says why a dropped file does not fit the place", () => {
    const at = (key: string, params?: Record<string, unknown>) => `${key} ${params?.format ?? ""}`;
    const file = (name: string) => new File([""], name);
    const place = { title: "", tabs: ["uploaded"], formats: ["svg", "png"] } as const;
    expect(fileOff(at, place, file("a.SVG"))).toBe("");
    expect(fileOff(at, place, file("a.gif"))).toContain("gif");
    expect(fileOff(at, { ...place, formatReason: "why" }, file("a.gif"))).toBe("why");
    expect(fileOff(at, { ...place, formats: undefined }, file("a.gif"))).toBe("");
  });

  it("opens on the tab of the value", () => {
    expect(tabOf("builtin:wave")).toBe("pictures");
    expect(tabOf("builtin:crystal")).toBe("figures");
    expect(tabOf("builtin:ring")).toBe("objects");
    expect(tabOf("/api/checkout-layouts/assets/a.png")).toBe("uploaded");
  });

  it("keeps a picture's number when another one is uploaded", () => {
    const first = picture("a", "2026-12-01T00:00:00Z");
    const second = picture("b", "2026-12-02T00:00:00Z");
    expect(uploadedNumber([first], first.url)).toBe(1);
    expect(uploadedNumber([second, first], first.url)).toBe(1);
    expect(uploadedNumber([second, first], second.url)).toBe(2);
  });
});
