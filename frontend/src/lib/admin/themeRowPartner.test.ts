import { describe, expect, it } from "vitest";
import type { BlockWidth, CompositionBlock } from "$lib/theme/composition";
import type { PhoneWidth } from "$lib/theme/phoneWidths";
import { rowPartner } from "./themeRowPartner";

type Row = CompositionBlock<string>;
const rows = (...list: [string, BlockWidth?][]): Row[] =>
  list.map(([type, width]) => ({ type, ...(width ? { width } : {}) }));
const phone = (widths: Record<string, PhoneWidth>) => new Map(Object.entries(widths));

function partner(
  list: Row[],
  type: string,
  device: "phone" | "desktop" = "desktop",
  { onPhone = {}, hidden = [], whole = [], heights = {} } = {} as {
    onPhone?: Record<string, PhoneWidth>;
    hidden?: string[];
    whole?: string[];
    heights?: Record<string, number>;
  }
) {
  const shown = list.map((row) => row.type).filter((name) => !hidden.includes(name));
  const drawn = Object.fromEntries(shown.map((name) => [name, heights[name] ?? 60]));
  return rowPartner(list, type, device, { onPhone: phone(onPhone), drawn, whole });
}

describe("the block offered for the empty place of a row", () => {
  it("offers the next block the width that is left", () => {
    const list = rows(["subscription"], ["traffic", 2], ["trial"]);
    expect(partner(list, "traffic")).toEqual({
      type: "trial",
      choice: { device: "desktop", width: 4 },
    });
    expect(partner(rows(["traffic", 4], ["trial"]), "traffic")?.choice.width).toBe(2);
    expect(partner(rows(["traffic", 3], ["trial"]), "traffic")?.choice.width).toBe(3);
  });

  it("passes a block with nothing to show, and takes the one before when none follows", () => {
    const list = rows(["subscription"], ["traffic", 3], ["trial"], ["actions"]);
    expect(partner(list, "traffic", "desktop", { hidden: ["trial"] })?.type).toBe("actions");
    expect(
      partner(list, "traffic", "desktop", { hidden: ["trial"], whole: ["actions"] })?.type
    ).toBe("subscription");
  });

  it("prefers the one nearer in height: a button does not come beside a long list", () => {
    const list = rows(["summary"], ["topup", 3], ["list"]);
    const heights = { summary: 120, topup: 44, list: 400 };
    expect(partner(list, "topup", "desktop", { heights })?.type).toBe("summary");
  });

  it("offers nothing beside a full row, nor a block of another pair", () => {
    expect(partner(rows(["traffic", 3], ["devices", 3], ["trial"]), "traffic")).toBeNull();
    expect(partner(rows(["traffic"], ["trial"]), "traffic")).toBeNull();
    const pairs = rows(["traffic", 3], ["trial", 4], ["devices", 2]);
    expect(partner(pairs, "traffic")).toBeNull();
  });

  it("counts a phone by its own widths and leaves the blocks too wide for half of it", () => {
    const list = rows(["summary"], ["topup"], ["list"]);
    const half = { onPhone: { topup: 3 as const }, whole: ["list"] };
    expect(partner(list, "topup", "phone", half)).toEqual({
      type: "summary",
      choice: { device: "phone", width: 3 },
    });
    expect(partner(list, "topup", "phone")).toBeNull();
  });
});
