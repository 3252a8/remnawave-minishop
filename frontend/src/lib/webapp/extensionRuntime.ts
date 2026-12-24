import { isInvalidSession } from "./bootBudget";

// The list is authoritative on success. A temporary transport failure is
// not an empty list, and an access denial must always invalidate it.
export function temporaryRuntimeFailure(error: unknown): boolean {
  if (isInvalidSession(error)) return false;
  if (error && typeof error === "object" && "status" in error) {
    return (
      error.status === 429 ||
      error.status === 408 ||
      (typeof error.status === "number" && error.status >= 500)
    );
  }
  return (
    error instanceof TypeError ||
    (error instanceof Error && (error.name === "AbortError" || error.name === "TimeoutError"))
  );
}

// A profile refresh can recreate identical JSON snapshots. Keep callback identity
// significant, so a new binding still reaches a view that lacks updateView.
export function sameViewContext(a: unknown, b: unknown): boolean {
  if (Object.is(a, b)) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
  const proto = Object.getPrototypeOf(a);
  if (proto !== Object.getPrototypeOf(b) || (proto !== Object.prototype && !Array.isArray(a)))
    return false;
  const keys = Object.keys(a);
  return (
    keys.length === Object.keys(b).length &&
    keys.every(
      (key) => Object.hasOwn(b, key) && sameViewContext(Reflect.get(a, key), Reflect.get(b, key))
    )
  );
}
