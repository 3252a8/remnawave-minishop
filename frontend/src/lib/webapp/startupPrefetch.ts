// Requests the customer screens need right after `/me`, started together with it.
//
// The plugin list and the theme JavaScript check used to wait for `/me` to
// resolve and the cabinet to render, adding a full round trip before plugin
// blocks and theme effects could appear. They are started with `/me` instead and
// handed to their consumers once. A response belongs to the account `/me`
// returned: until that is known nobody may use it, and a consumer for another
// account, or one that comes too late, makes its own request.

import { currentBootSignal } from "./bootBudget";
import type { UserExtensionPlugin } from "./extensionHost";
import { preloadedPlugins, shownPlugins } from "./pluginBlocks.svelte";
import { buildThemeEffectsPath, builtApiPath, unwrap, type ApiClient } from "./publicApi";
import {
  pluginModules,
  preloadStartupFiles,
  preloadWhenIdle,
  screenPluginFiles,
  themeEffectFiles,
} from "./startupModulePreload";
import type { ThemeEffectDescriptor } from "./themeEffectsRuntime";

export type StartupPrefetchKey = "extensions-runtime" | "theme-effects";

type Entry = {
  owner: string | null;
  startedAt: number;
  response: Promise<unknown>;
  controller: AbortController;
  sameSession: () => boolean;
};

// A consumer that mounts later than this re-checks instead of trusting an old answer.
const FRESH_FOR_MS = 15_000;
const entries = new Map<StartupPrefetchKey, Entry>();

function start<T extends { ok: boolean }>(
  key: StartupPrefetchKey,
  sameSession: () => boolean,
  request: (signal: AbortSignal) => Promise<T>
): Entry {
  entries.get(key)?.controller.abort();
  const controller = new AbortController();
  const boot = currentBootSignal();
  const abort = () => controller.abort();
  if (boot?.aborted) abort();
  else boot?.addEventListener("abort", abort, { once: true });
  const response = request(controller.signal)
    .then((reply) => {
      unwrap(reply);
      return reply;
    })
    .finally(() => boot?.removeEventListener("abort", abort));
  // A prefetch nobody takes must not surface as an unhandled rejection.
  response.catch(() => undefined);
  const entry: Entry = { owner: null, startedAt: Date.now(), response, controller, sameSession };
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
  {
    themeEffects,
    sessionKey = () => "",
    screen = "",
  }: { themeEffects: boolean; sessionKey?: () => string; screen?: string }
): (owner: string) => void {
  const session = sessionKey();
  const sameSession = () => sessionKey() === session;
  const runtime = start("extensions-runtime", sameSession, (signal) =>
    client.api(builtApiPath<"/api/extensions/runtime">("/api/extensions/runtime"), {
      background: true,
      signal,
    })
  );
  const started = [runtime];
  // The files of the first screen's plugin views are fetched as soon as the list
  // is known, not after the screen has rendered; the other plugins' modules once
  // the browser is idle (startupModulePreload.ts).
  runtime.response
    .then((reply) => {
      const plugins = (reply as { plugins?: UserExtensionPlugin[] }).plugins ?? [];
      if (!sameSession() || runtime.controller.signal.aborted) return;
      if (screen) preloadStartupFiles(screenPluginFiles(shownPlugins(plugins), screen));
      preloadWhenIdle(() =>
        sameSession() &&
        !runtime.controller.signal.aborted &&
        Date.now() - runtime.startedAt <= FRESH_FOR_MS
          ? pluginModules(preloadedPlugins(plugins))
          : { modules: [], styles: [] }
      );
    })
    .catch(() => undefined);
  if (themeEffects) {
    const effects = start("theme-effects", sameSession, (signal) =>
      client.api(buildThemeEffectsPath(), { background: true, signal })
    );
    started.push(effects);
    effects.response
      .then((reply) => {
        const effect = (reply as { effect?: ThemeEffectDescriptor | null }).effect;
        const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (sameSession() && !effects.controller.signal.aborted)
          preloadStartupFiles(themeEffectFiles(effect, reducedMotion));
      })
      .catch(() => undefined);
  }
  return (owner) => {
    for (const entry of started) entry.owner = sameSession() ? owner || null : null;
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
  if (
    entry &&
    owner &&
    entry.owner === owner &&
    entry.sameSession() &&
    Date.now() - entry.startedAt <= FRESH_FOR_MS
  ) {
    const abort = () => entry.controller.abort();
    if (signal.aborted) abort();
    else signal.addEventListener("abort", abort, { once: true });
    try {
      // Same request as `request`, started earlier by startCustomerStartupPrefetch.
      const response = await abortable(entry.response, signal);
      if (entry.sameSession()) return response as T;
    } catch (error) {
      if (signal.aborted) throw error;
    } finally {
      signal.removeEventListener("abort", abort);
    }
  } else {
    entry?.controller.abort();
  }
  return request();
}
