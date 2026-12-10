// Requests the customer screens need right after `/me`, started together with it.
//
// The plugin list and the theme JavaScript check used to wait for `/me` to
// resolve and the cabinet to render, adding a full round trip before plugin
// blocks and theme effects could appear. They are started with `/me` instead and
// handed to their consumers once. A response belongs to the account `/me`
// returned: until that is known nobody may use it, and a consumer for another
// account, or one that comes too late, makes its own request.

import { buildThemeEffectsPath, builtApiPath, type ApiClient } from "./publicApi";

export type StartupPrefetchKey = "extensions-runtime" | "theme-effects";

type Entry = { owner: string | null; startedAt: number; response: Promise<unknown> };

// A consumer that mounts later than this re-checks instead of trusting an old answer.
const FRESH_FOR_MS = 15_000;
const entries = new Map<StartupPrefetchKey, Entry>();

function start(key: StartupPrefetchKey, request: () => Promise<unknown>): Entry {
  const response = request();
  // A prefetch nobody takes must not surface as an unhandled rejection.
  response.catch(() => undefined);
  const entry: Entry = { owner: null, startedAt: Date.now(), response };
  entries.set(key, entry);
  return entry;
}

/**
 * Starts the customer startup requests. The returned function assigns them to
 * the account `/me` returned; responses are never handed out before that.
 *
 * The theme check is prefetched only when every signed-in viewer may run theme
 * effects: an administrator without the appearance setting must not check at
 * all (themeEffectsViewer.ts), and who is an administrator is known only from
 * `/me`.
 */
export function startCustomerStartupPrefetch(
  client: ApiClient,
  { themeEffects }: { themeEffects: boolean }
): (owner: string) => void {
  const started = [
    start("extensions-runtime", () =>
      client.api(builtApiPath<"/api/extensions/runtime">("/api/extensions/runtime"))
    ),
  ];
  if (themeEffects) started.push(start("theme-effects", () => client.api(buildThemeEffectsPath())));
  return (owner) => {
    for (const entry of started) entry.owner = owner || null;
  };
}

function abortable<T>(response: Promise<T>, signal: AbortSignal): Promise<T> {
  if (signal.aborted) return Promise.reject(signal.reason);
  return new Promise<T>((resolve, reject) => {
    const abort = () => reject(signal.reason);
    signal.addEventListener("abort", abort, { once: true });
    response.then(resolve, reject).finally(() => signal.removeEventListener("abort", abort));
  });
}

/**
 * The prefetched response for `owner` when there is a fresh one, otherwise a new
 * request. Each prefetch is handed out once; a failed one falls back to a new
 * request, so the consumer behaves exactly as without the prefetch.
 */
export async function prefetchedOr<T>(
  key: StartupPrefetchKey,
  owner: string,
  signal: AbortSignal,
  request: () => Promise<T>
): Promise<T> {
  const entry = entries.get(key);
  entries.delete(key);
  if (entry && owner && entry.owner === owner && Date.now() - entry.startedAt <= FRESH_FOR_MS) {
    try {
      // Same request as `request`, started earlier by startCustomerStartupPrefetch.
      return (await abortable(entry.response, signal)) as T;
    } catch (error) {
      if (signal.aborted) throw error;
    }
  }
  return request();
}
