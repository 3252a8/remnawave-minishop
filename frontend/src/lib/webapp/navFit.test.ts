import { afterEach, describe, expect, it, vi } from "vitest";
import { fitNav, navFit } from "./navFit";

// A menu 300 px wide with 10 px of padding and names whose width a step gives; the
// layout itself is measured in the browser (e2e/theme-nav-fit.spec.ts).
type Step = { items: number; names: number };

function menu(steps: Step[], { fit = steps.length - 1, shown = true } = {}) {
  const attributes = new Map<string, string>();
  const step = () => steps[Number(attributes.get("data-fit") || 0)];
  const rect = (left: number, width: number) => ({
    left,
    width,
    right: left + width,
    top: 0,
    bottom: 40,
  });
  const label = { hidden: !shown, getBoundingClientRect: () => rect(20, 50) };
  const item = {
    getBoundingClientRect: () => rect(10, step().items),
    querySelector: () => label,
  };
  const nav = {
    parentElement: null,
    closest: () => null,
    getBoundingClientRect: () => rect(0, 300),
    querySelectorAll: () => [item],
    removeAttribute: (name: string) => attributes.delete(name),
    setAttribute: (name: string, value: string) => attributes.set(name, value),
  };
  vi.stubGlobal("getComputedStyle", (node: unknown) =>
    node === label
      ? { display: shown ? "block" : "none" }
      : { paddingLeft: "10px", paddingRight: "10px", getPropertyValue: () => (fit ? `${fit}` : "") }
  );
  vi.stubGlobal("document", {
    documentElement: {},
    createRange: () => ({
      selectNodeContents: () => {},
      getBoundingClientRect: () => rect(20, step().names),
    }),
  });
  return { nav: nav as unknown as HTMLElement, fit: () => attributes.get("data-fit") };
}

afterEach(() => vi.unstubAllGlobals());

describe("the names of the menu", () => {
  const wide = { items: 320, names: 50 };
  const cut = { items: 100, names: 60 };
  const whole = { items: 100, names: 50 };

  it("stay as they are where everything fits", () => {
    const at = menu([whole, whole]);
    fitNav(at.nav);
    expect(at.fit()).toBeUndefined();
  });

  it("take the first step with every item inside and every name whole", () => {
    const at = menu([wide, cut, whole, whole]);
    fitNav(at.nav);
    expect(at.fit()).toBe("2");
  });

  it("stop at the last step", () => {
    const at = menu([wide, cut, cut]);
    fitNav(at.nav);
    expect(at.fit()).toBe("2");
  });

  it("do not count where they are not drawn", () => {
    const at = menu([cut, whole], { shown: false });
    fitNav(at.nav);
    expect(at.fit()).toBeUndefined();
  });

  it("are left alone in a menu without steps", () => {
    const at = menu([wide, whole], { fit: 0 });
    fitNav(at.nav);
    expect(at.fit()).toBeUndefined();
  });

  it("fit again when the width, the settings or the items change, until the menu is gone", () => {
    const at = menu([whole, whole]);
    const observers: { run: () => void; on: boolean }[] = [];
    class Observer {
      private at: { run: () => void; on: boolean };
      constructor(run: () => void) {
        this.at = { run, on: true };
        observers.push(this.at);
      }
      observe() {}
      disconnect() {
        this.at.on = false;
      }
    }
    vi.stubGlobal("ResizeObserver", Observer);
    vi.stubGlobal("MutationObserver", Observer);
    const stop = navFit(at.nav);
    at.nav.setAttribute("data-fit", "1");
    for (const observer of observers) observer.run();
    expect(at.fit()).toBeUndefined();
    stop();
    expect(observers.map((observer) => observer.on)).toEqual([false, false, false]);
  });
});
