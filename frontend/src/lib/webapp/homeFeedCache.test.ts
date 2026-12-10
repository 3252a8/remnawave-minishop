import { describe, expect, it } from "vitest";

import { forgetHomeSurveys, homeFeed } from "./homeFeedCache";
import type { UserSurvey } from "./userSurvey";

describe("homeFeed", () => {
  it("keeps what home showed for the same account between visits", () => {
    homeFeed("1").dismissed = ["announcement:7"];
    expect(homeFeed("1").dismissed).toEqual(["announcement:7"]);
  });

  it("starts empty for another account", () => {
    homeFeed("1").banners = [];
    expect(homeFeed("2")).toEqual({});
    expect(homeFeed("1")).toEqual({});
  });

  it("keeps nothing without an account", () => {
    homeFeed("").dismissed = ["survey:1"];
    expect(homeFeed("")).toEqual({});
  });

  it("forgets surveys answered outside home", () => {
    const feed = homeFeed("3");
    feed.surveys = [{ id: 1 } as UserSurvey];
    feed.dismissed = [];
    forgetHomeSurveys();
    expect(homeFeed("3")).toEqual({ dismissed: [] });
  });
});
