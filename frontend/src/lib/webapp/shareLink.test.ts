import { afterEach, describe, expect, it, vi } from "vitest";
import { shareLink } from "./shareLink";

const URL = "https://shop.example/ref/A1";

describe("the share of a link", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("opens the window of the system and copies nothing", async () => {
    const [share, copy] = [vi.fn().mockResolvedValue(undefined), vi.fn()];
    vi.stubGlobal("navigator", { share });
    await shareLink(URL, copy);
    expect(share).toHaveBeenCalledWith({ url: URL });
    expect(copy).not.toHaveBeenCalled();
  });

  it("copies the link where there is no window or it does not open", async () => {
    const copy = vi.fn();
    vi.stubGlobal("navigator", {});
    await shareLink(URL, copy);
    vi.stubGlobal("navigator", { share: vi.fn().mockRejectedValue(new Error("not allowed")) });
    await shareLink(URL, copy);
    expect(copy.mock.calls).toEqual([[URL], [URL]]);
  });

  it("leaves the clipboard alone when the customer closed the window", async () => {
    const copy = vi.fn();
    const closed = Object.assign(new Error("closed"), { name: "AbortError" });
    vi.stubGlobal("navigator", { share: vi.fn().mockRejectedValue(closed) });
    await shareLink(URL, copy);
    await shareLink("", copy);
    expect(copy).not.toHaveBeenCalled();
  });
});
