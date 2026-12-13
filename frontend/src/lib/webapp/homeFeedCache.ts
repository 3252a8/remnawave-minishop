import type { components } from "$lib/api/openapi.generated";
import type { UserSurvey } from "./userSurvey";

type Timed<T> = { items: T[]; until: number };
type Banner = components["schemas"]["BannerVisibleItem"];

export type HomeFeed = {
  banners?: Timed<Banner>;
  surveys?: Timed<UserSurvey>;
  dismissed?: string[];
  surveyWrite?: Promise<void>;
  surveyVersion?: number;
};

const BANNER_TTL = 60_000;
const SURVEY_TTL = 30_000;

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

export function cachedHomeItems<T>(entry: Timed<T> | undefined): T[] {
  return entry && Date.now() < entry.until ? entry.items : [];
}

export function cacheHomeBanners(feed: HomeFeed, items: Banner[], nextChangeAt?: string | null) {
  const changeAt = Date.parse(nextChangeAt ?? "");
  feed.banners = {
    items,
    until: Math.min(Date.now() + BANNER_TTL, Number.isFinite(changeAt) ? changeAt : Infinity),
  };
}

export function cacheHomeSurveys(feed: HomeFeed, items: UserSurvey[]) {
  feed.surveys = { items, until: Date.now() + SURVEY_TTL };
}

// Reads on the next visit wait for an in-flight vote to reach the server.
// A read started before the vote must not overwrite the new survey state.
export async function updateHomeSurvey<T>(feed: HomeFeed, write: () => Promise<T>): Promise<T> {
  delete feed.surveys;
  feed.surveyVersion = (feed.surveyVersion ?? 0) + 1;
  const previous = feed.surveyWrite;
  const response = write();
  const settled = response.then(
    () => {},
    () => {}
  );
  const pending = previous ? Promise.all([previous, settled]).then(() => {}) : settled;
  feed.surveyWrite = pending;
  try {
    return await response;
  } finally {
    if (feed.surveyWrite === pending) delete feed.surveyWrite;
  }
}
