import { describe, expect, it } from "vitest";

import {
  HOME_BANNER_MIN_POLL_MS,
  HOME_BANNER_POLL_MS,
  homeBannerPollDelay,
} from "./homeBannerPolling";

const now = Date.parse("2026-12-09T12:00:00Z");

describe("home banner polling", () => {
  it("polls shortly after the next scheduled change", () => {
    expect(homeBannerPollDelay("2026-12-09T12:00:20Z", now)).toBe(20_050);
  });

  it("never polls faster than the minimum when the change time has already passed", () => {
    expect(homeBannerPollDelay("2026-12-09T11:59:00Z", now)).toBe(HOME_BANNER_MIN_POLL_MS);
    expect(homeBannerPollDelay("2026-12-09T12:00:00.100Z", now)).toBe(HOME_BANNER_MIN_POLL_MS);
  });

  it("falls back to the regular interval without a valid schedule", () => {
    expect(homeBannerPollDelay(null, now)).toBe(HOME_BANNER_POLL_MS);
    expect(homeBannerPollDelay("not a date", now)).toBe(HOME_BANNER_POLL_MS);
    expect(homeBannerPollDelay("2026-12-10T12:00:00Z", now)).toBe(HOME_BANNER_POLL_MS);
  });
});
