import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createBlockRoom } from "./blockRoom.svelte";

describe("the room of a block for its wide view", () => {
  let resized: () => void = () => {};
  const disconnect = vi.fn();
  const block = { offsetWidth: 0 };
  const node = block as unknown as HTMLElement;

  beforeEach(() => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback: () => void) {
          resized = callback;
        }
        observe() {}
        disconnect = disconnect;
      }
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  const at = (width: number) => {
    block.offsetWidth = width;
    resized();
  };

  it("is measured at once and follows the block", () => {
    const room = createBlockRoom(640);
    expect(room.enough).toBeNull();
    block.offsetWidth = 500;
    const stop = room.measure(node);
    expect(room.enough).toBe(false);
    at(639);
    expect(room.enough).toBe(false);
    at(640);
    expect(room.enough).toBe(true);
    // A scrollbar that came with the wide view does not take it back.
    at(625);
    expect(room.enough).toBe(true);
    at(610);
    expect(room.enough).toBe(false);
    // A hidden block has no width and says nothing.
    at(0);
    expect(room.enough).toBe(false);
    stop();
    expect(disconnect).toHaveBeenCalled();
    room.forget();
    expect(room.enough).toBeNull();
  });
});
