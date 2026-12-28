import { describe, expect, it } from "vitest";
import type { Translate } from "$lib/webapp/types.js";
import { resetNote, trafficFigures } from "./meterFigures";

const t = ((key: string, params?: Record<string, unknown>) =>
  `${key}:${Object.values(params ?? {}).join()}`) as Translate;
const GB = 1024 ** 3;

describe("the figures of a traffic card", () => {
  it("say one unit once and two units both", () => {
    expect(trafficFigures(62 * GB, 150 * GB, t).value).toBe("62");
    expect(trafficFigures(62 * GB, 150 * GB, t).of).toMatch(/^wa_home_of_limit:150\s\S+$/);
    expect(trafficFigures(500 * GB, 2048 * GB, t).value).toMatch(/^500/);
  });

  it("name the day the traffic starts anew, or the shop's rule without one", () => {
    expect(resetNote("01.01.2027", "Monthly", "en", t)).toBe("wa_home_resets_on:January 1");
    expect(resetNote("", "Monthly", "en", t)).toBe("Monthly");
  });
});
