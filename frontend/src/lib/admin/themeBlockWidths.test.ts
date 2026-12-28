import { describe, expect, it } from "vitest";
import type { CompositionBlock } from "$lib/theme/composition";
import type { CabinetPluginBlock } from "./themePluginBlocks";
import {
  drawnOnPhone,
  forDesktop,
  rowWidths,
  widthSummary,
  withBlockSetting,
  withBlockWidth,
} from "./themeBlockWidths";

type Block = CompositionBlock<string>;
const list: Block[] = [{ type: "subscription" }, { type: "traffic" }, { type: "balance" }];
const phone = (blocks: Block[]) => [...drawnOnPhone(blocks).values()].join(" ");
const on = (blocks: Block[], type: string, device: "phone" | "desktop", width: 6 | 3) =>
  withBlockWidth(blocks, type, { device, width });

describe("the width of a block in the editor", () => {
  it("of a phone changes the phone, and back leaves nothing", () => {
    const half = on(list, "subscription", "phone", 3);
    expect(half[0]).toEqual({ type: "subscription", phone_width: 3 });
    expect(phone(half)).toBe("3 6 6");
    expect(on(half, "subscription", "phone", 6)).toEqual(list);
  });

  it("of a computer leaves every block of the phone as it was", () => {
    // The core would put a number of half a row in half a phone's too.
    const wide = on(list, "traffic", "desktop", 3);
    expect(wide[1]).toEqual({ type: "traffic", width: 3, phone_width: 6 });
    expect(phone(wide)).toBe("6 6 6");
    expect(on(wide, "traffic", "desktop", 6)).toEqual(list);
    // Beside another block a number fills the phone's row; without it, it must not shrink.
    const older: Block[] = [
      { type: "subscription", width: 3 },
      { type: "traffic", width: 3 },
    ];
    expect(phone(older)).toBe("6 6");
    const changed = on(older, "subscription", "desktop", 6);
    expect(phone(changed)).toBe("6 6");
    expect(on(changed, "subscription", "desktop", 3)).toEqual(older);
  });

  it("writes no width where the core draws the same", () => {
    const pair: Block[] = [
      { type: "traffic", width: 3 },
      { type: "balance", width: 3 },
    ];
    expect(phone(pair)).toBe("3 3");
    const whole = on(pair, "traffic", "phone", 6);
    expect(phone(whole)).toBe("6 3");
    expect(on(whole, "traffic", "phone", 3)).toEqual(pair);
  });

  it("of a computer's own list says nothing of a phone", () => {
    const own = forDesktop([{ type: "traffic", width: 3, phone_width: 6 }]);
    expect(own).toEqual([{ type: "traffic", width: 3 }]);
    const choice = { device: "desktop", width: 6 } as const;
    expect(withBlockWidth(own, "traffic", choice, { list: "desktop" })).toEqual([
      { type: "traffic" },
    ]);
  });

  it("is said for each device where they differ", () => {
    const at = (key: string, params?: Record<string, unknown>) =>
      params ? `${params.phone} / ${params.desktop}` : key.replace("theme_builder_home_width_", "");
    const words = (own: "phone" | "desktop", separate: boolean) =>
      widthSummary(at, rowWidths({ type: "a", width: 4 }, new Map([["a", 6]]), own, separate));
    expect(words("phone", false)).toBe("short_6 / short_4");
    expect(words("phone", true)).toBe("short_6");
    expect(words("desktop", true)).toBe("short_4");
  });
});

describe("a picture or an outline of a block in the editor", () => {
  const banner = {
    block: "plugin.demo.banner",
    screen: "home",
    plugin: "Demo",
    label: "Banner",
    target: "user.home.subscription",
    placement: "before",
    order: 0,
  } satisfies CabinetPluginBlock;
  const picture = { source: "builtin:spark" };

  it("is written for a plugin's block no list names yet, where the block stands", () => {
    const type = "plugin.demo.banner";
    const next = withBlockSetting(list, type, { picture }, { plugins: [banner] });
    expect(next).toEqual([{ type, picture }, ...list]);
    const desktop = withBlockSetting(
      list,
      type,
      { outline: {} },
      { list: "desktop", plugins: [banner] }
    );
    expect(desktop[0]).toEqual({ type, outline: {} });
    // And taken back; a core's block is changed in its place.
    const without = withBlockSetting(next, type, { picture: undefined }, { plugins: [banner] });
    expect(without[0]).toEqual({ type });
    expect(withBlockSetting(list, "traffic", { picture })[1]).toEqual({ type: "traffic", picture });
  });

  it("leaves the widths of the others on a phone as they were", () => {
    const pair: Block[] = [
      { type: "traffic", width: 3 },
      { type: "balance", width: 3 },
    ];
    const between = { ...banner, target: "user.home.balance" };
    const next = withBlockSetting(pair, banner.block, { picture }, { plugins: [between] });
    const widths = drawnOnPhone(next);
    for (const [type, width] of drawnOnPhone(pair)) expect(widths.get(type), type).toBe(width);
  });
});
