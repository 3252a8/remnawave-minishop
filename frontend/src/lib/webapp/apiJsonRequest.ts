import { currentBootSignal, recordClientTiming } from "./bootBudget";
import { requestSignal } from "./requestSignal";
import { isMaintenanceResponse, maintenanceFailure } from "./maintenance";

// Checking an existing invoice and creating its replacement can each take 20s by default.
const PAYMENT_CREATION_TIMEOUT_MS = 45_000;

const REQUEST_TIMEOUTS = new Map([
  ["/payments", PAYMENT_CREATION_TIMEOUT_MS],
  ["/tariffs/change-payment", PAYMENT_CREATION_TIMEOUT_MS],
  ["/balance/topup", PAYMENT_CREATION_TIMEOUT_MS],
  ["/api/extensions/checkout", PAYMENT_CREATION_TIMEOUT_MS],
  ["/admin/plugins/preview", 660_000],
  ["/admin/plugins/stage", 660_000],
  ["/admin/plugins/repository/preview", 370_000],
  ["/admin/plugins/repository/stage", 370_000],
  ["/admin/plugins/install", 370_000],
]);

export async function fetchApiJson(
  url: string,
  path: string,
  options: RequestInit,
  requestTimeoutMs: number,
  onUnauthorized: () => void,
  onMaintenance: () => void = () => {}
): Promise<Record<string, unknown>> {
  const { signal, cleanup } = requestSignal(
    options.signal || currentBootSignal(),
    REQUEST_TIMEOUTS.get(path) ?? requestTimeoutMs
  );
  const started = performance.now();
  let outcome = "failed";
  let requestId: string | undefined;
  try {
    const response = await fetch(url, {
      // The Telegram Mini App WebView keeps its HTTP cache across openings,
      // so a GET answered from it can show settings the server no longer
      // serves. The server says no-store too; this covers the leg where a
      // proxy drops the header.
      cache: "no-store",
      ...options,
      credentials: "same-origin",
      signal,
    });
    const payload = await response.json().catch(() => ({}));
    requestId = response.headers?.get("X-Request-ID") || undefined;
    if (signal?.aborted) throw new DOMException("request_cancelled", "AbortError");
    outcome = String(response.status);
    if (isMaintenanceResponse(response.status, payload)) {
      onMaintenance();
      throw maintenanceFailure();
    }
    if (
      response.status >= 500 ||
      response.status === 429 ||
      (path === "/api/extensions/runtime" && response.status === 408)
    ) {
      throw Object.assign(new Error("service_unavailable"), {
        status: response.status,
        retryAfter: response.headers?.get("Retry-After"),
        payload,
      });
    }
    if (response.status === 401) onUnauthorized();
    return payload as Record<string, unknown>;
  } finally {
    recordClientTiming(
      path.startsWith("/auth/") ? "auth" : path.split("?")[0] === "/me" ? "profile" : "api",
      started,
      signal?.aborted ? "cancelled" : outcome,
      requestId
    );
    cleanup();
  }
}
