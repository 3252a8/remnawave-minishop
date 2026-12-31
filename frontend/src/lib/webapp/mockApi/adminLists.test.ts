import { describe, expect, it } from "vitest";

import { paymentStatusLabel } from "$lib/admin/format.js";
import { demoPaymentsList } from "./adminLists.js";

const LABELS: Record<string, string[]> = {
  paid: ["payment_status_succeeded", "payment_status_succeeded_pending_finalization"],
  pending: ["payment_status_pending"],
  canceled: ["payment_status_canceled", "payment_status_expired"],
  failed: ["payment_status_failed"],
};
const rowsOf = (query: string) =>
  demoPaymentsList(new URLSearchParams(query)) as {
    total: number;
    payments: { status: string }[];
  };

describe("demo payments list", () => {
  it.each(Object.keys(LABELS))("lists only the payments labelled as %s", (status) => {
    const { payments } = rowsOf(`status=${status}&page_size=100`);
    expect(payments.length).toBeGreaterThan(0);
    const labels = new Set(payments.map((row) => paymentStatusLabel(row.status, (key) => key)));
    expect([...labels].filter((label) => !LABELS[status].includes(label))).toEqual([]);
  });

  it("puts every payment into exactly one group", () => {
    const total = rowsOf("").total;
    const grouped = [...Object.keys(LABELS), "refunded"].map(
      (status) => rowsOf(`status=${status}`).total
    );
    expect(grouped.reduce((sum, count) => sum + count, 0)).toBe(total);
  });
});
