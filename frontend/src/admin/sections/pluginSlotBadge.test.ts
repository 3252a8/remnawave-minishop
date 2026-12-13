import { describe, expect, it, vi } from "vitest";
import { adminToast, setAdminToast } from "../adminToast";
import { loadSlotBadge } from "./pluginSlotBadge";

const moduleUrl = (source: string) =>
  `data:text/javascript;charset=utf-8,${encodeURIComponent(source)}`;

describe("loadSlotBadge", () => {
  it("returns the plugin's badge for its view", async () => {
    const entry = moduleUrl(
      "export function slotBadge(view, props) { return view === 'ticket' && props.context.match ? 'danger' : null; }"
    );
    await expect(loadSlotBadge(entry, "ticket", { context: { match: true } })).resolves.toBe(
      "danger"
    );
    await expect(loadSlotBadge(entry, "ticket", { context: { match: false } })).resolves.toBe(null);
  });

  it("accepts a promise and ignores unknown values", async () => {
    const warning = moduleUrl("export const slotBadge = async () => 'warning';");
    const odd = moduleUrl("export const slotBadge = () => 'loud';");
    await expect(loadSlotBadge(warning, "x", {})).resolves.toBe("warning");
    await expect(loadSlotBadge(odd, "x", {})).resolves.toBe(null);
  });

  it("never fails the entry point", async () => {
    const none = moduleUrl("export const mountView = () => null;");
    const throwing = moduleUrl("export function slotBadge() { throw new Error('boom'); }");
    await expect(loadSlotBadge(none, "x", {})).resolves.toBe(null);
    await expect(loadSlotBadge(throwing, "x", {})).resolves.toBe(null);
    await expect(loadSlotBadge("data:text/javascript,syntax error(", "x", {})).resolves.toBe(null);
  });
});

describe("adminToast", () => {
  it("reaches the registered handler until it is released", () => {
    const handler = vi.fn();
    const release = setAdminToast(handler);
    adminToast("  Lists refreshed. ");
    adminToast("   ");
    expect(handler).toHaveBeenCalledTimes(1);
    expect(handler).toHaveBeenCalledWith("Lists refreshed.");
    release();
    adminToast("after release");
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("keeps a newer handler when an older one is released", () => {
    const first = vi.fn();
    const second = vi.fn();
    const releaseFirst = setAdminToast(first);
    const releaseSecond = setAdminToast(second);
    releaseFirst();
    adminToast("hello");
    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledWith("hello");
    releaseSecond();
  });
});
