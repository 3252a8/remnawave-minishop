import { describe, expect, it } from "vitest";
import { demoTariffChangeOptions } from "./demoData.js";
import { checkoutEndDateText } from "./endDate.js";
import { SAMPLE_DAYS_LEFT, sampleEndDate, sampleEndText } from "./sampleSubscription";

describe("the subscription of the samples", () => {
  it("ends the same number of days from any day, over a month and a year", () => {
    expect(sampleEndText(0, new Date("2026-12-20T12:00:00Z"))).toBe("07.01.2027");
    expect(sampleEndText(30, new Date("2026-12-20T12:00:00Z"))).toBe("06.02.2027");
    expect(sampleEndText(0, new Date("2028-02-20T12:00:00Z"))).toBe("09.03.2028");
  });

  it("is still active, so a renewal is counted from its end", () => {
    const today = new Date("2031-05-01T12:00:00Z");
    const subscription = { active: true, end_date: sampleEndDate(0, today).toISOString() };
    const plan = { duration_days: 30, price: 100 };
    expect(checkoutEndDateText(plan, subscription, null, today)).toBe(sampleEndText(30, today));
  });

  it("has the days left the change of a tariff counts with", () => {
    const { current, targets } = demoTariffChangeOptions("en");
    expect(current.expires_at).toBe(sampleEndText());
    for (const target of targets)
      expect(target.actions.at(-1)).toMatchObject({ remaining_days: SAMPLE_DAYS_LEFT });
  });
});
