import { expect, it } from "vitest";
import { sameViewContext, temporaryRuntimeFailure } from "./extensionRuntime";
it("preserves views on transient failures only", () => {
  for (const error of [
    new TypeError("fetch failed"),
    new DOMException("timeout", "AbortError"),
    { status: 503 },
    { status: 429 },
  ])
    expect(temporaryRuntimeFailure(error)).toBe(true);
  for (const error of [{ status: 403 }, { status: 401 }, { ok: false }, new Error("access_denied")])
    expect(temporaryRuntimeFailure(error)).toBe(false);
});

it("keeps unchanged snapshots but propagates new callbacks and data", () => {
  const callback = () => true;
  const current = { subscription: { active: true }, callback };
  expect(sameViewContext(current, { subscription: { active: true }, callback })).toBe(true);
  expect(sameViewContext(current, { ...current, callback: () => true })).toBe(false);
  expect(sameViewContext(current, { subscription: { active: false }, callback })).toBe(false);
});
