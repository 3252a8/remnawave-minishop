import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createCheckoutTemplate, type CheckoutWindows } from "./checkoutTemplate.svelte.js";

const POSTER = { key: "poster" };
const CONFIG = { checkoutLayout: POSTER };

function chunk(layout: unknown = POSTER) {
  return {
    checkoutLayoutFromConfig: vi.fn(() => layout),
    installCheckoutStyles: vi.fn(),
    preloadCheckoutImages: vi.fn(),
  };
}

function setup(load: () => Promise<unknown>) {
  let frame = () => {};
  const spy = vi.fn(load);
  const template = createCheckoutTemplate({
    load: spy as unknown as () => Promise<CheckoutWindows>,
    afterFirstFrame: (run) => (frame = run),
    retryDelayMs: 1000,
    patienceMs: 4000,
  });
  return { template, load: spy, drawFirstFrame: () => frame() };
}
const settle = () => vi.advanceTimersByTimeAsync(0);

describe("code of the templated checkout windows", () => {
  const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
  beforeEach(() => {
    vi.useFakeTimers();
    warn.mockClear();
  });
  afterEach(() => vi.useRealTimers());

  it("is never asked for by a shop without a template", async () => {
    for (const config of [
      undefined,
      {},
      { checkoutLayout: null },
      { checkoutLayout: { key: "classic" } },
      { checkoutLayout: { key: " classic " } },
      { checkoutLayout: "poster" },
      { checkoutLayout: [] },
    ]) {
      const { template, load, drawFirstFrame } = setup(() => Promise.resolve(chunk()));
      template.start(config);
      drawFirstFrame();
      template.want();
      await vi.runAllTimersAsync();
      expect(load).not.toHaveBeenCalled();
      expect(template.pending).toBe(false);
      expect(template.layout).toBeNull();
    }
  });

  it("loads after the first frame, once, with its styles and pictures", async () => {
    const loaded = chunk();
    const { template, load, drawFirstFrame } = setup(() => Promise.resolve(loaded));
    template.start(CONFIG);
    expect(load).not.toHaveBeenCalled();
    expect(template.pending).toBe(true);
    drawFirstFrame();
    template.want();
    await settle();
    expect(load).toHaveBeenCalledTimes(1);
    expect(template.pending).toBe(false);
    expect(template.layout).toBe(POSTER);
    expect(template.windows).toBe(loaded);
    expect(loaded.checkoutLayoutFromConfig).toHaveBeenCalledWith(CONFIG);
    expect(loaded.installCheckoutStyles).toHaveBeenCalledTimes(1);
    expect(loaded.preloadCheckoutImages).toHaveBeenCalledWith(POSTER);
  });

  it("starts at once for a purchase opened before the first frame", async () => {
    const { template, load } = setup(() => Promise.resolve(chunk()));
    template.start(CONFIG);
    template.want();
    expect(load).toHaveBeenCalledTimes(1);
    await settle();
    expect(template.layout).toBe(POSTER);
  });

  it("draws the template before it lets a waiting window open", async () => {
    let done: (value: unknown) => void = () => {};
    const { template } = setup(() => new Promise((resolve) => (done = resolve)));
    const seen: boolean[] = [];
    template.start(CONFIG);
    template.want();
    const loaded = chunk();
    loaded.preloadCheckoutImages.mockImplementation(() => {
      seen.push(template.pending, Boolean(template.windows), Boolean(template.layout));
    });
    done(loaded);
    await settle();
    expect(seen).toEqual([true, true, true]);
    expect(template.pending).toBe(false);
  });

  it("tries a second time after a pause", async () => {
    let attempt = 0;
    const { template, load, drawFirstFrame } = setup(() =>
      attempt++ ? Promise.resolve(chunk()) : Promise.reject(new TypeError("offline"))
    );
    template.start(CONFIG);
    drawFirstFrame();
    await vi.advanceTimersByTimeAsync(999);
    expect(load).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(load).toHaveBeenCalledTimes(2);
    expect(template.layout).toBe(POSTER);
    expect(template.pending).toBe(false);
    expect(warn).not.toHaveBeenCalled();
  });

  it("skips the pause for a waiting purchase", async () => {
    const { template, load, drawFirstFrame } = setup(() => Promise.reject(new TypeError("gone")));
    template.start(CONFIG);
    drawFirstFrame();
    await settle();
    expect(load).toHaveBeenCalledTimes(1);
    template.want();
    await settle();
    expect(load).toHaveBeenCalledTimes(2);
    expect(template.pending).toBe(false);
  });

  it("sells in the classic window when both attempts fail", async () => {
    const { template, load } = setup(() => Promise.reject(new TypeError("gone")));
    template.start(CONFIG);
    template.want();
    await settle();
    expect(load).toHaveBeenCalledTimes(2);
    expect(template.pending).toBe(false);
    expect(template.layout).toBeNull();
    expect(template.windows).toBeNull();
    template.want();
    await vi.runAllTimersAsync();
    expect(load).toHaveBeenCalledTimes(2);
  });

  it("does not keep a purchase waiting for a stuck download, nor changes it later", async () => {
    let done: (value: unknown) => void = () => {};
    const { template, drawFirstFrame } = setup(() => new Promise((resolve) => (done = resolve)));
    template.start(CONFIG);
    drawFirstFrame();
    // In the background it may take its time.
    await vi.advanceTimersByTimeAsync(60_000);
    expect(template.pending).toBe(true);
    template.want();
    await vi.advanceTimersByTimeAsync(3999);
    expect(template.pending).toBe(true);
    await vi.advanceTimersByTimeAsync(1);
    expect(template.pending).toBe(false);
    const late = chunk();
    done(late);
    await settle();
    expect(template.layout).toBeNull();
    expect(late.installCheckoutStyles).not.toHaveBeenCalled();
  });

  it("stays classic when the config holds no template after all", async () => {
    const loaded = chunk(null);
    const { template } = setup(() => Promise.resolve(loaded));
    template.start(CONFIG);
    template.want();
    await settle();
    expect(template.pending).toBe(false);
    expect(template.layout).toBeNull();
    expect(loaded.installCheckoutStyles).not.toHaveBeenCalled();
  });
});
