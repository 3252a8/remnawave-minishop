import { describe, expect, it } from "vitest";

import { termBarShare } from "../../webapp/parts/termBar.js";
import { checkoutEndDateText, checkoutTerm, currentEndDateText } from "./endDate.js";

const NOW = new Date("2026-12-12T10:00:00Z");
const active = { active: true, end_date: "2027-01-11T10:00:00Z" };
const month = { months: 1, duration_days: 30, price: 190 };

describe("a subscription that never ends", () => {
  const forever = { active: true, end_date: "2099-12-31T00:00:00Z" };

  it("is promised no date, whatever the quote says", () => {
    expect(checkoutEndDateText(month, forever, null, NOW)).toBe("");
    expect(checkoutEndDateText(month, forever, { end_date: "2100-01-30T00:00:00Z" }, NOW)).toBe("");
    expect(currentEndDateText(forever)).toBe("");
    expect(currentEndDateText({ active: true, end_date_text: "31.12.2099 00:00" })).toBe("");
  });

  it("is told from one that ends, and from an old one that is over", () => {
    expect(checkoutEndDateText(month, active, null, NOW)).toBe("10.02.2027");
    expect(currentEndDateText(active)).toBe("11.01.2027");
    expect(checkoutEndDateText(month, { ...forever, active: false }, null, NOW)).toBe("11.01.2027");
  });
});

describe("the term of a renewed subscription", () => {
  it("goes from the current end to the end after paying", () => {
    expect(checkoutTerm(month, active, null, NOW)).toEqual({
      now: "11.01.2027",
      until: "10.02.2027",
      share: 0.5,
      ended: false,
      forever: false,
      days: 30,
      longest: 30,
    });
  });

  it("believes the server's quote: it knows the bonus days", () => {
    const term = checkoutTerm(month, active, { end_date: "2027-03-12T10:00:00Z" }, NOW);
    expect(term.until).toBe("12.03.2027");
    expect(term.share).toBeCloseTo(30 / 90, 5);
  });

  it("leaves both parts of the bar visible", () => {
    const share = (end: string) => {
      const term = checkoutTerm(month, { active: true, end_date: end }, null, NOW);
      return termBarShare(term);
    };
    expect(share("2027-01-11T10:00:00Z")).toBeCloseTo(0.5, 5);
    // Ten years are paid for, and a month is still seen; so are the last hours.
    expect(share("2037-05-15T10:00:00Z")).toBeLessThanOrEqual(0.9);
    expect(share("2037-05-15T10:00:00Z")).toBeGreaterThan(0.88);
    expect(share("2026-12-12T18:00:00Z")).toBeGreaterThanOrEqual(0.1);
    expect(share("2026-12-12T18:00:00Z")).toBeLessThan(0.12);
    // Nothing is left of a subscription that ran out.
    expect(share("2026-12-01T10:00:00Z")).toBe(0);
  });

  it("starts over from the payment when the subscription ran out", () => {
    const term = checkoutTerm(month, { active: true, end_date: "2026-12-01T10:00:00Z" }, null, NOW);
    expect(term).toMatchObject({ now: "01.12.2026", until: "11.01.2027", ended: true, share: 0 });
  });

  it("has no new end where no days are bought or none can be added", () => {
    const packages = { sale_mode: "traffic_package", months: 50, traffic_gb: 50, price: 250 };
    expect(checkoutTerm(packages, active, null, NOW)).toMatchObject({
      now: "11.01.2027",
      until: "",
      share: 0,
    });
    const forever = { active: true, end_date: "2099-12-31T00:00:00Z" };
    expect(checkoutTerm(month, forever, null, NOW)).toMatchObject({ forever: true, until: "" });
    expect(checkoutTerm(null, { active: true }, null, NOW)).toMatchObject({ now: "", until: "" });
  });
});
