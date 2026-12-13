/**
 * The idempotency key of one intended money operation.
 *
 * A request whose response was lost may already be committed on the server. Retrying the
 * same values must therefore send the same key, so the server replays the stored result
 * instead of crediting or reserving twice. Changed values are a new operation and get a new
 * key; after a confirmed success call `reset()` so a deliberate repeat is not swallowed.
 */
export type OperationKey = {
  forValues(values: unknown): string;
  reset(): void;
};

export function createOperationKey(makeKey: () => string): OperationKey {
  let fingerprint: string | null = null;
  let key = "";
  return {
    forValues(values) {
      const next = JSON.stringify(values) ?? "";
      if (!key || next !== fingerprint) {
        fingerprint = next;
        key = makeKey();
      }
      return key;
    },
    reset() {
      fingerprint = null;
      key = "";
    },
  };
}
