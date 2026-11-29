import { vi } from "vitest";
import { createBillingStore } from "./billingStore.js";

export function makeBillingStore(overrides: Record<string, unknown> = {}) {
  const { billing: rawBillingOverrides, ...depOverrides } = overrides;
  const billingOverrides = (rawBillingOverrides || {}) as Record<string, unknown>;
  const billing = {
    fetchTopupOptions: vi.fn(),
    fetchDeviceTopupOptions: vi.fn(),
    fetchTariffChangeOptions: vi.fn(),
    notifyPlansViewed: vi.fn().mockResolvedValue({ ok: true }),
    postPayment: vi.fn(),
    cancelPayment: vi.fn(),
    quotePromo: vi.fn(),
    postTariffChange: vi.fn(),
    postTariffChangePayment: vi.fn(),
    planPaymentBody: vi.fn((plan, method, options) => ({ plan, method, options })),
    topupPaymentBody: vi.fn((plan, method, tariffKey) => ({ plan, method, tariffKey })),
    deviceTopupPaymentBody: vi.fn((plan, method, tariffKey) => ({ plan, method, tariffKey })),
    changePaymentBody: vi.fn((action, target, method) => ({ action, target, method })),
    fetchPaymentStatus: vi.fn(),
    ...billingOverrides,
  };
  const deps = {
    billing,
    loadData: vi.fn(),
    t: (key: string) => key,
    termUnitLabel: (value: number, unit: string) => (value === 1 ? unit : `${unit}s`),
    showToast: vi.fn(),
    openExternalLink: vi.fn(),
    ...depOverrides,
  };
  return {
    store: createBillingStore(deps as unknown as Parameters<typeof createBillingStore>[0]),
    deps,
    billing,
  };
}
