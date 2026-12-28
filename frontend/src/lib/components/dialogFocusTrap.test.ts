import { describe, expect, it, vi } from "vitest";

import { dialogControls, handleDialogFocusTrap } from "./dialogFocusTrap.js";

type Control = {
  name: string;
  tabIndex: number;
  focus: () => void;
  getClientRects: () => object[];
};

function dialog(...tabs: number[]) {
  const controls: Control[] = tabs.map((tabIndex, index) => ({
    name: `c${index}`,
    tabIndex,
    focus: vi.fn(),
    getClientRects: () => [{}],
  }));
  const node = {
    querySelectorAll: () => controls,
    querySelector: () => null,
    contains: (other: unknown) => controls.includes(other as Control),
  } as unknown as HTMLElement;
  return { node, controls };
}

describe("the controls of a dialog", () => {
  it("leave out the buttons of a radio group that are not chosen", () => {
    const { node, controls } = dialog(-1, -1, 0, -1, 0);
    expect(dialogControls(node)).toEqual([controls[2], controls[4]]);
  });

  it("are all of them in an ordinary dialog, and when none is a stop of Tab", () => {
    const plain = dialog(0, 0, 0);
    expect(dialogControls(plain.node)).toEqual(plain.controls);
    const none = dialog(-1, -1);
    expect(dialogControls(none.node)).toEqual(none.controls);
    expect(dialogControls(null)).toEqual([]);
  });

  it("go round from the last one to the first chosen", () => {
    const { node, controls } = dialog(-1, 0, 0);
    vi.stubGlobal("document", { activeElement: controls[2] });
    const event = { key: "Tab", shiftKey: false, preventDefault: vi.fn() };
    handleDialogFocusTrap(event as unknown as KeyboardEvent, node, () => {});
    vi.unstubAllGlobals();
    expect(event.preventDefault).toHaveBeenCalled();
    expect(controls[1].focus).toHaveBeenCalled();
    expect(controls[0].focus).not.toHaveBeenCalled();
  });
});
