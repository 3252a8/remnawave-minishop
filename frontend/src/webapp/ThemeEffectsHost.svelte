<script lang="ts">
  import { onMount, untrack } from "svelte";
  import type { ApiClient } from "$lib/webapp/publicApi";
  import { buildThemeEffectsPath, unwrap } from "$lib/webapp/publicApi";
  import { prefetchedOr } from "$lib/webapp/startupPrefetch";
  import { canRunThemeEffects, markThemeEffectsFailed } from "$lib/webapp/themeEffectsRecovery";
  import {
    createThemeEffectsRuntime,
    type ThemeEffectDescriptor,
  } from "$lib/webapp/themeEffectsRuntime";
  import type { ThemeEffectContext, ThemeEffectState } from "$lib/webapp/themeEffectsSdk";

  let {
    client,
    enabled,
    identity,
    themeKey,
    previewKey,
    context,
    state: shown,
  }: {
    client: ApiClient;
    enabled: boolean;
    identity: string;
    themeKey: string;
    previewKey: string;
    context: ThemeEffectContext;
    /** The screen and the customer's state, as the shell's attributes say them. */
    state: ThemeEffectState;
  } = $props();

  const runtime = createThemeEffectsRuntime();
  let activeDescriptor: ThemeEffectDescriptor | null = null;
  let request: AbortController | null = null;
  let reducedMotion = false;
  let ready = false;
  let mounted = false;
  let leaving = false;
  // Every stop bumps the epoch, so a mount that finishes after a stop is not
  // taken for a running effect.
  let epoch = 0;
  let mountingEpoch = -1;
  // The effect failed on a change of the screen: it is off, the Mini App stays open.
  let stoppedQuietly = false;

  // Lease. Each confirmed check grants the running version a lease
  // (lease_seconds). Without a new confirmation it may run for at most that much
  // time spent in the Mini App in total: the budget refills only on a confirmed
  // check, and time in the background does not use it. A short failure of the
  // check (a network still waking up after a return from Telegram, a 429, a
  // restarting backend) no longer restarts the Mini App, while a script whose
  // checks keep failing, even because it breaks them itself, is still stopped
  // after one lease: a running script must not outlive a permission that can no
  // longer be confirmed.
  let leaseMs = 60_000;
  let unconfirmedMs = 0;
  let visibleFrom: number | null = null;
  let leaseTimer: ReturnType<typeof setTimeout> | undefined;
  let reloadWhenHidden = false;
  const RETRY_DELAYS_MS = [2_000, 5_000, 10_000];
  let retryStep = 0;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;

  function leaseLeftMs() {
    const visibleNow = visibleFrom === null ? 0 : performance.now() - visibleFrom;
    return leaseMs - unconfirmedMs - visibleNow;
  }

  function confirmLease(descriptor: ThemeEffectDescriptor) {
    leaseMs = Math.max(0, descriptor.lease_seconds) * 1000;
    unconfirmedMs = 0;
    visibleFrom = performance.now();
    activeDescriptor = descriptor;
    reloadWhenHidden = false;
    armLeaseExpiry();
  }

  function armLeaseExpiry() {
    clearTimeout(leaseTimer);
    if (!activeDescriptor || visibleFrom === null || document.hidden || leaving) return;
    const remaining = leaseLeftMs();
    if (remaining > 0) {
      leaseTimer = setTimeout(armLeaseExpiry, remaining);
      return;
    }
    activeDescriptor = null;
    reloadWhenHidden = false;
    stop(true);
  }

  function cancelRetry() {
    clearTimeout(retryTimer);
    retryTimer = undefined;
  }

  function scheduleRetry() {
    cancelRetry();
    const delay = RETRY_DELAYS_MS[retryStep];
    if (delay === undefined || delay >= leaseLeftMs()) return;
    retryStep += 1;
    retryTimer = setTimeout(() => void refresh(), delay);
  }

  function reloadDocument() {
    if (leaving) return;
    leaving = true;
    location.reload();
  }

  function stop(resetDocument: boolean) {
    clearTimeout(leaseTimer);
    cancelRetry();
    request?.abort();
    request = null;
    mounted = false;
    epoch += 1;
    if (leaving) return;
    void runtime.dispose();
    if (resetDocument && runtime.executed) reloadDocument();
  }

  function fail(descriptor: ThemeEffectDescriptor) {
    if (
      leaving ||
      activeDescriptor?.key !== descriptor.key ||
      activeDescriptor.digest !== descriptor.digest
    )
      return;
    markThemeEffectsFailed(descriptor.key, descriptor.digest);
    stop(true);
  }

  /** A failure while the customer walks the screens: no reload in the middle of the way. */
  function failQuietly(descriptor: ThemeEffectDescriptor) {
    if (leaving || activeDescriptor?.digest !== descriptor.digest) return;
    markThemeEffectsFailed(descriptor.key, descriptor.digest);
    stoppedQuietly = true;
    activeDescriptor = null;
    reloadWhenHidden = false;
    stop(false);
  }

  /** The look with the state of the moment: what `mount` and `update` get. */
  const fullContext = (): ThemeEffectContext => ({ ...context, ...shown });

  async function mountEffect(descriptor: ThemeEffectDescriptor) {
    if (
      leaving ||
      mounted ||
      mountingEpoch === epoch ||
      !canRunThemeEffects(descriptor.key, descriptor.digest, reducedMotion)
    )
      return;
    const current = epoch;
    mountingEpoch = current;
    try {
      await runtime.start(descriptor, fullContext());
      if (current !== epoch) return;
      mounted = true;
      await runtime.update(fullContext());
    } catch {
      if (current === epoch) fail(descriptor);
    } finally {
      if (mountingEpoch === current) mountingEpoch = -1;
    }
  }

  async function refresh() {
    if (!ready || leaving || !enabled || document.hidden || request) return;
    if (activeDescriptor && leaseLeftMs() <= 0) {
      armLeaseExpiry();
      return;
    }
    const controller = new AbortController();
    request = controller;
    const timeout = setTimeout(() => controller.abort(), 10_000);
    try {
      let descriptor: ThemeEffectDescriptor | null;
      try {
        const check = () =>
          client.api(buildThemeEffectsPath(previewKey), { signal: controller.signal });
        // A preview is checked on its own; the startup prefetch covers the active theme.
        const result = unwrap(
          await (previewKey
            ? check()
            : prefetchedOr("theme-effects", identity, controller.signal, check))
        );
        descriptor = result.effect ?? null;
      } catch {
        if (request === controller && activeDescriptor) scheduleRetry();
        return;
      } finally {
        clearTimeout(timeout);
      }
      if (request !== controller || !enabled || document.hidden) return;
      if (activeDescriptor && leaseLeftMs() <= 0) {
        armLeaseExpiry();
        return;
      }
      retryStep = 0;
      cancelRetry();
      if (!descriptor || descriptor.key !== themeKey) {
        // Revoked, removed or no longer the active theme: stop at once. Turning
        // JavaScript off is how an administrator gets rid of a broken script.
        activeDescriptor = null;
        reloadWhenHidden = false;
        if (runtime.executed || mountingEpoch === epoch) stop(true);
        return;
      }
      if (runtime.executed && descriptor.digest !== runtime.digest) {
        // A newer allowed version. The running one is no longer confirmed: it
        // stays until the Mini App is hidden, but not beyond its lease, and the
        // reload into the new version happens out of the customer's sight.
        reloadWhenHidden = true;
        return;
      }
      // Nothing runs after a quiet stop, so there is no lease to grant.
      if (stoppedQuietly) return;
      confirmLease(descriptor);
      if (activeDescriptor) await mountEffect(descriptor);
    } finally {
      if (request === controller) request = null;
    }
  }

  $effect(() => {
    void enabled;
    void identity;
    void themeKey;
    void previewKey;
    untrack(() => {
      activeDescriptor = null;
      stoppedQuietly = false;
      reloadWhenHidden = false;
      stop(true);
      void refresh();
    });
  });

  // By value: the look is worked out anew with every screen, mostly to the same, and an
  // effect that did not ask for the screens must not hear of them.
  const lookKey = $derived(JSON.stringify(context));
  $effect(() => {
    void lookKey;
    const descriptor = activeDescriptor;
    void runtime.update(untrack(fullContext)).catch(() => {
      if (descriptor) fail(descriptor);
    });
  });

  // One value: the shell works its state out anew every minute, mostly to the same.
  const stateKey = $derived([shown.screen, shown.sub, shown.traffic].join("|"));
  $effect(() => {
    void stateKey;
    if (!runtime.watchesState) return;
    const descriptor = activeDescriptor;
    void runtime.update(untrack(fullContext)).catch(() => {
      if (descriptor) failQuietly(descriptor);
    });
  });

  onMount(() => {
    const media = matchMedia("(prefers-reduced-motion: reduce)");
    ready = true;
    reducedMotion = media.matches;
    visibleFrom = document.hidden ? null : performance.now();
    const visibility = () => {
      if (document.hidden) {
        if (visibleFrom !== null) unconfirmedMs += performance.now() - visibleFrom;
        visibleFrom = null;
        if (reloadWhenHidden && runtime.executed) {
          stop(false);
          reloadDocument();
          return;
        }
        // A hidden document stops the effect (GPU resources, battery).
        stop(false);
        return;
      }
      if (visibleFrom === null) {
        visibleFrom = performance.now();
        retryStep = 0;
      }
      // Back in the Mini App: start the last confirmed version at once while
      // its lease lasts and confirm it in the background. Waiting for the check
      // first left every return without the theme's script for a round trip.
      armLeaseExpiry();
      if (activeDescriptor && enabled) void mountEffect(activeDescriptor);
      void refresh();
    };
    const motion = () => {
      reducedMotion = media.matches;
      if (!reducedMotion) void refresh();
      else if (request || runtime.executed) stop(true);
    };
    document.addEventListener("visibilitychange", visibility);
    media.addEventListener("change", motion);
    const interval = setInterval(() => void refresh(), 30_000);
    void refresh();
    return () => {
      ready = false;
      clearInterval(interval);
      document.removeEventListener("visibilitychange", visibility);
      media.removeEventListener("change", motion);
      stop(false);
    };
  });
</script>

<style>
  /* A layer of the theme's JavaScript over a part of the contract (themeEffectsSdk.ts). */
  :global(theme-layer) {
    position: absolute;
    inset: 0;
    z-index: 1;
    display: block;
    overflow: hidden;
    border-radius: inherit;
    pointer-events: none;
  }
  :global([data-theme-layered]) {
    position: relative;
  }
</style>
