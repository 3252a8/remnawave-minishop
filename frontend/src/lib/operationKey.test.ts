import { describe, expect, it } from "vitest";

import { createOperationKey } from "./operationKey.js";

function counterKey() {
  let next = 0;
  return () => `key-${++next}`;
}

describe("operation idempotency key", () => {
  it("keeps the key when the same values are retried after a failure", () => {
    const operation = createOperationKey(counterKey());
    const first = operation.forValues({ amount: 100, reason: "refund" });
    expect(operation.forValues({ amount: 100, reason: "refund" })).toBe(first);
  });

  it("issues a new key when the values change", () => {
    const operation = createOperationKey(counterKey());
    const first = operation.forValues({ amount: 100 });
    const changed = operation.forValues({ amount: 150 });
    expect(changed).not.toBe(first);
    expect(operation.forValues({ amount: 100 })).not.toBe(first);
  });

  it("issues a new key for a deliberate repeat after a confirmed success", () => {
    const operation = createOperationKey(counterKey());
    const first = operation.forValues({ amount: 100 });
    operation.reset();
    expect(operation.forValues({ amount: 100 })).not.toBe(first);
  });
});
