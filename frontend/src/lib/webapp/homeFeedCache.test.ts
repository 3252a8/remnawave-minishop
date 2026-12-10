import { afterEach, describe, expect, it, vi } from "vitest";

import {
  cacheHomeBanners,
  cacheHomeSurveys,
  cachedHomeItems,
  homeFeed,
  updateHomeSurvey,
} from "./homeFeedCache";
import type { UserSurvey } from "./userSurvey";

afterEach(() => vi.useRealTimers());

describe("homeFeed", () => {
  it("keeps the previous visit for the same account only", () => {
    homeFeed("1").dismissed = ["announcement:7"];
    expect(homeFeed("1").dismissed).toEqual(["announcement:7"]);
    expect(homeFeed("2")).toEqual({});
    expect(homeFeed("1")).toEqual({});
  });

  it("keeps nothing without an account", () => {
    homeFeed("").dismissed = ["survey:1"];
    expect(homeFeed("")).toEqual({});
  });

  it("expires cached banners at the server boundary and cached surveys after 30 seconds", () => {
    vi.useFakeTimers();
    const feed = homeFeed("3");
    const banner = { id: 1 } as NonNullable<typeof feed.banners>["items"][number];
    const survey = { id: 2 } as UserSurvey;
    cacheHomeBanners(feed, [banner], new Date(Date.now() + 1_000).toISOString());
    cacheHomeSurveys(feed, [survey]);

    expect(cachedHomeItems(feed.banners)).toEqual([banner]);
    vi.advanceTimersByTime(1_000);
    expect(cachedHomeItems(feed.banners)).toEqual([]);
    expect(cachedHomeItems(feed.surveys)).toEqual([survey]);
    vi.advanceTimersByTime(29_000);
    expect(cachedHomeItems(feed.surveys)).toEqual([]);
  });

  it("invalidates the list as soon as a vote starts without evicting another account", async () => {
    const feed = homeFeed("4");
    const survey = { id: 1 } as UserSurvey;
    cacheHomeSurveys(feed, [survey]);
    let finish = (_value: string) => {};
    const vote = new Promise<string>((resolve) => {
      finish = resolve;
    });
    const pending = updateHomeSurvey(feed, () => vote);
    expect(cachedHomeItems(feed.surveys)).toEqual([]);
    expect(feed.surveyWrite).toBeDefined();
    expect(feed.surveyVersion).toBe(1);

    const other = homeFeed("5");
    cacheHomeSurveys(other, [survey]);
    finish("saved");
    await expect(pending).resolves.toBe("saved");
    expect(feed.surveyWrite).toBeUndefined();
    expect(cachedHomeItems(other.surveys)).toEqual([survey]);
  });
});
