import type { LoadDataOptions } from "./dataClient";
import { activationPaymentFailed } from "./activationHandoff";
import { paymentOutcome } from "../paymentStatus.js";
import { createPaymentPolling, type PaymentPolling } from "./paymentPolling";

const ACTIVATION_PENDING_WATCH_INTERVAL_MS = 2000;
const ACTIVATION_PENDING_WATCH_MAX_ATTEMPTS = 45;
const ACTIVATION_RESUME_CHECK_COOLDOWN_MS = 1500;

type PendingActivation = {
  paymentId?: string | number | null;
};
type ActivationState = {
  pending?: PendingActivation | null;
};
type ActivationHandoff = {
  clearPending(): void;
  hasPending(payload?: unknown): boolean;
  read(): ActivationState;
};
type PaymentStatus = Record<string, unknown> & {
  paid?: boolean;
  status?: string;
};
type BillingWithStatus = {
  fetchPaymentStatus?: (paymentId: string | number) => Promise<PaymentStatus | null | undefined>;
  paymentPolling?: PaymentPolling;
};
type ActivationWatcherDeps = {
  activationHandoff: ActivationHandoff;
  billing: BillingWithStatus;
  canRefreshOnResume: () => boolean;
  getData: () => unknown;
  loadData: (options?: LoadDataOptions & Record<string, unknown>) => Promise<unknown>;
  maybeShowActivationSuccessDialog: (context?: Record<string, unknown>) => Promise<boolean>;
  shouldWatch: () => boolean;
  onPaymentReview?: () => void;
  intervalMs?: number;
  maxAttempts?: number;
  resumeCooldownMs?: number;
};

export function createActivationWatcher({
  activationHandoff,
  billing,
  canRefreshOnResume,
  getData,
  loadData,
  maybeShowActivationSuccessDialog,
  shouldWatch,
  onPaymentReview = () => {},
  intervalMs = ACTIVATION_PENDING_WATCH_INTERVAL_MS,
  maxAttempts = ACTIVATION_PENDING_WATCH_MAX_ATTEMPTS,
  resumeCooldownMs = ACTIVATION_RESUME_CHECK_COOLDOWN_MS,
}: ActivationWatcherDeps) {
  let watchTimer: number | null = null;
  let watchAttempts = 0;
  let watchBusy = false;
  let watching = false;
  const paymentPolling = billing.paymentPolling ?? createPaymentPolling();
  let generation = 0;
  let resumeLastCheckAt = -Infinity;

  function hasPending() {
    return activationHandoff.hasPending(getData());
  }

  function stop() {
    generation += 1;
    watching = false;
    if (watchTimer) {
      window.clearTimeout(watchTimer);
      watchTimer = null;
    }
    watchAttempts = 0;
  }

  function schedule() {
    if (!watching || watchTimer || !shouldWatch() || !hasPending()) return;
    const id = activationHandoff.read().pending?.paymentId;
    const delay = id ? paymentPolling(id).delay() : 0;
    watchTimer = window.setTimeout(
      () => {
        watchTimer = null;
        void checkNow();
      },
      Math.max(intervalMs, delay)
    );
  }

  function start() {
    if (!shouldWatch() || !hasPending()) {
      stop();
      return;
    }
    watching = true;
    if (watchTimer || watchBusy) return;
    schedule();
  }

  async function checkNow(resume = false) {
    if (watchBusy) return;
    if ((!resume && (!watching || !shouldWatch())) || !hasPending()) {
      stop();
      return;
    }
    if (!resume && watchAttempts >= maxAttempts) {
      stop();
      return;
    }
    const pending = activationHandoff.read().pending;
    const id = pending?.paymentId;
    const check = id ? paymentPolling(id) : null;
    const token = generation;
    const current = () =>
      token === generation &&
      (!check || (check.current() && !check.checkout)) &&
      hasPending() &&
      activationHandoff.read().pending?.paymentId === id;
    if (!resume) watchAttempts += 1;
    watchBusy = true;
    try {
      if (check?.checkout) {
        if (resume) await check.checkout();
        return;
      }
      if (check && id && billing.fetchPaymentStatus) {
        const fetchStatus = billing.fetchPaymentStatus;
        const paymentStatus = await check.read(() => fetchStatus(id), intervalMs);
        if (!current() || !paymentStatus || paymentStatus.ok === false) return;
        const outcome = paymentOutcome(paymentStatus);
        if (outcome === "review") {
          activationHandoff.clearPending();
          stop();
          onPaymentReview();
          return;
        }
        if (outcome !== "fulfilled" && activationPaymentFailed(paymentStatus)) {
          activationHandoff.clearPending();
          stop();
          return;
        }
        if (outcome === "finalizing" || (!resume && outcome !== "fulfilled")) return;
      } else if (id && !resume) return;

      await loadData({ fresh: true });
      if (!current()) return;
      const shown = await maybeShowActivationSuccessDialog(
        resume ? { source: "resume" } : { source: "watch", paymentId: id }
      );
      if (shown || !hasPending()) stop();
    } catch {
      // Retain the handoff while the payment service is unavailable.
    } finally {
      watchBusy = false;
      schedule();
    }
  }

  async function refreshOnResume() {
    if (!canRefreshOnResume() || !hasPending()) return;
    const now = Date.now();
    if (watchBusy || now - resumeLastCheckAt < resumeCooldownMs) {
      // The WebView may have been hidden and stopped while the old check was
      // in flight. Its answer is stale, but the handoff still needs a timer.
      start();
      return;
    }
    resumeLastCheckAt = now;
    watching = true;
    if (watchTimer) window.clearTimeout(watchTimer);
    watchTimer = null;
    await checkNow(true);
  }

  return {
    cancel(paymentId: string | number) {
      if (
        hasPending() &&
        String(activationHandoff.read().pending?.paymentId) === String(paymentId)
      ) {
        stop();
        activationHandoff.clearPending();
      }
    },
    checkNow,
    refreshOnResume,
    start,
    stop,
  };
}
