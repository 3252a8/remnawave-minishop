import { recordField } from "./domainTypes";

type CheckoutCheck = () => Promise<void>;
const RECENT_PAYMENT_LIMIT = 32;

function retryDelay(value: unknown): number {
  const error = recordField(value);
  const hint = recordField(error.payload).retry_after ?? error.retry_after ?? error.retryAfter;
  const seconds = Number(hint);
  const delay = Number.isFinite(seconds)
    ? seconds * 1000
    : typeof hint === "string"
      ? Date.parse(hint) - Date.now()
      : 0;
  return Number.isFinite(delay) && delay > 0 ? Math.min(delay, 2_147_483_647) : 0;
}

// A checkout owns the result (toast, profile reload and activation). The handoff
// takes over after a page reload, or if checkout has moved on to another payment.
function paymentCheck(current: () => boolean) {
  let busy = false;
  let nextAt = 0;
  return {
    current,
    succeeded: false,
    checkout: null as CheckoutCheck | null,
    stopCheckout: null as (() => void) | null,
    delay: () => Math.max(0, nextAt - Date.now()),
    idle: () => !busy && nextAt <= Date.now(),
    async read<T>(request: () => Promise<T>, intervalMs: number): Promise<T | undefined> {
      if (!current() || busy || nextAt > Date.now()) return;
      busy = true;
      try {
        const reply = await request();
        nextAt = Date.now() + Math.max(intervalMs, retryDelay(reply));
        if (current()) return reply;
      } catch (error) {
        nextAt = Date.now() + Math.max(intervalMs, retryDelay(error));
        throw error;
      } finally {
        busy = false;
      }
    },
  };
}

export function createPaymentPolling(account: () => string = () => "") {
  const checks = new Map<string, ReturnType<typeof paymentCheck>>();
  function lookup(paymentId: string | number) {
    const owner = account();
    const id = String(paymentId);
    for (const [key, check] of checks) {
      // Retain a bounded history for late Telegram callbacks. Never evict
      // in-flight checks or an invoice still waiting out Retry-After.
      const disposable = key !== id && !check.checkout && check.idle();
      if (
        !check.current() ||
        (disposable && (!check.succeeded || checks.size >= RECENT_PAYMENT_LIMIT))
      ) {
        checks.delete(key);
      }
    }
    const existing = checks.get(id);
    if (existing) return existing;
    const check: ReturnType<typeof paymentCheck> = paymentCheck(
      () => account() === owner && checks.get(id) === check
    );
    checks.set(id, check);
    return check;
  }
  lookup.cancel = (paymentId: string | number) => {
    const key = String(paymentId);
    checks.get(key)?.stopCheckout?.();
    checks.delete(key);
  };
  lookup.reset = () => {
    for (const check of checks.values()) check.stopCheckout?.();
    checks.clear();
  };
  return lookup;
}

export type PaymentPolling = ReturnType<typeof createPaymentPolling>;

export function startCheckoutPolling<T>(
  check: ReturnType<PaymentPolling>,
  request: () => Promise<T>,
  handle: (reply: T) => Promise<boolean>
) {
  let timer: ReturnType<typeof setTimeout>;
  let running = false;
  let attempts = 0;
  const current = () => check.current() && check.checkout === poll && !check.succeeded;

  function stop() {
    clearTimeout(timer);
    if (check.checkout === poll) {
      check.checkout = null;
      check.stopCheckout = null;
    }
  }

  function schedule(delay: number) {
    timer = setTimeout(() => void poll(), Math.max(delay, check.delay()));
  }

  async function poll() {
    if (running) return;
    if (!current()) return stop();
    clearTimeout(timer);
    if (!check.idle()) return schedule(check.delay() || 2000);
    running = true;
    attempts += 1;
    try {
      const reply = await check.read(request, 2000);
      if (current() && reply && (await handle(reply))) stop();
    } catch {
      // A temporary failure is retried on the next allowed check.
    } finally {
      running = false;
      if (!current() || attempts >= 45) stop();
      else schedule(2000);
    }
  }

  check.checkout = poll;
  check.stopCheckout = stop;
  schedule(1500);
  return stop;
}
