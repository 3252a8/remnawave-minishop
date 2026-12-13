/** How often the home screen re-reads its banners when nothing is scheduled sooner. */
export const HOME_BANNER_POLL_MS = 60_000;
/**
 * The shortest wait between two banner polls. A `next_change_at` that is already in the
 * past (a clock ahead of the server, or a schedule the server has not applied yet) must not
 * turn the poll into a request every quarter of a second.
 */
export const HOME_BANNER_MIN_POLL_MS = 5_000;

/** Delay before the next banner poll: shortly after the next scheduled change, within limits. */
export function homeBannerPollDelay(nextChangeAt: unknown, now = Date.now()): number {
  const changeAt = typeof nextChangeAt === "string" ? Date.parse(nextChangeAt) : Number.NaN;
  if (!Number.isFinite(changeAt)) return HOME_BANNER_POLL_MS;
  return Math.min(HOME_BANNER_POLL_MS, Math.max(HOME_BANNER_MIN_POLL_MS, changeAt - now + 50));
}
