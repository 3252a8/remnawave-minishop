import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ThemeBuilder } from "$lib/theme/builder";
import type { AdminApi } from "./checkoutLayoutsApi";
import { createDraftKeeper } from "./themeDraftKeeper.svelte";

const parts = (name: string) => ({
  builder: { schema_version: 1, theme_api: 2, name } as ThemeBuilder,
  css: "",
  migrated: "",
});

/** A server of drafts: what it was asked for, and an answer that may fail or wait. */
function server() {
  const log: string[] = [];
  let answer: () => Promise<unknown> = async () => ({ ok: true });
  const api = (async (_path: string, init: { method: string; body?: string }) => {
    log.push(init.method === "PUT" ? JSON.parse(String(init.body)).builder.name : "drop");
    return answer();
  }) as unknown as AdminApi;
  return { api, log, answers: (next: typeof answer) => (answer = next) };
}

describe("the draft of the theme editor", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  it("is written a moment after the last change", async () => {
    const { api, log } = server();
    const drafts = createDraftKeeper(api);
    drafts.opened("night", false);
    drafts.changed(parts("a"));
    drafts.changed(parts("b"));
    await vi.advanceTimersByTimeAsync(1300);
    expect(log).toEqual(["b"]);
  });

  it("goes when the change is undone, and is not asked for when there was none", async () => {
    const { api, log } = server();
    const drafts = createDraftKeeper(api);
    drafts.opened("night", false);
    drafts.changed(null);
    await vi.advanceTimersByTimeAsync(1300);
    expect(log).toEqual([]);
    drafts.changed(parts("a"));
    await vi.advanceTimersByTimeAsync(1300);
    drafts.changed(null);
    await vi.advanceTimersByTimeAsync(1300);
    expect(log).toEqual(["a", "drop"]);
  });

  it("has the last change even when the editor is left right after it", async () => {
    const { api, log } = server();
    const drafts = createDraftKeeper(api);
    drafts.opened("night", false);
    drafts.changed(parts("a"));
    drafts.close();
    await vi.advanceTimersByTimeAsync(0);
    expect(log).toEqual(["a"]);
  });

  it("says that it could not be written, and tries again when the connection is lost", async () => {
    const { api, log, answers } = server();
    const drafts = createDraftKeeper(api);
    drafts.opened("night", false);
    answers(() => Promise.reject(new TypeError("Failed to fetch")));
    drafts.changed(parts("a"));
    await vi.advanceTimersByTimeAsync(1300);
    expect(drafts.failed).toBe(true);
    answers(async () => ({ ok: true }));
    await vi.advanceTimersByTimeAsync(10_000);
    expect(log).toEqual(["a", "a"]);
    expect(drafts.failed).toBe(false);
  });

  it("never comes after the save of the theme", async () => {
    const { api, log, answers } = server();
    const drafts = createDraftKeeper(api);
    drafts.opened("night", false);
    let arrive = (_: unknown) => {};
    answers(() => new Promise((resolve) => (arrive = resolve)));
    drafts.changed(parts("a"));
    await vi.advanceTimersByTimeAsync(1300);
    drafts.changed(parts("b"));
    let held = false;
    void drafts.hold().then(() => (held = true));
    await vi.advanceTimersByTimeAsync(5000);
    // The request on its way is waited for; the one that waits is not sent any more.
    expect([held, log]).toEqual([false, ["a"]]);
    arrive({ ok: true });
    await vi.advanceTimersByTimeAsync(20_000);
    expect([held, log]).toEqual([true, ["a"]]);
  });
});
