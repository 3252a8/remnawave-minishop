import type { components } from "$lib/api/openapi.generated";
import type { UserSurvey } from "./userSurvey";

/**
 * What home last showed for an account: its banners, surveys and saved dismissals.
 *
 * Each of them lived in its own component, so every return to home started
 * empty and the cards appeared only after their requests, pushing the page
 * down. They are kept for the lifetime of the page instead: home renders them
 * at once and refreshes them in the background exactly as before. Another
 * account starts empty, and without an account nothing is kept.
 */
export type HomeFeed = {
  banners?: components["schemas"]["BannerVisibleItem"][];
  surveys?: UserSurvey[];
  dismissed?: string[];
};

let owner = "";
let feed: HomeFeed = {};

export function homeFeed(account: string): HomeFeed {
  if (!account) return {};
  if (account !== owner) {
    owner = account;
    feed = {};
  }
  return feed;
}

/** A survey answered outside home: the next visit waits for the server again. */
export function forgetHomeSurveys(): void {
  delete feed.surveys;
}
