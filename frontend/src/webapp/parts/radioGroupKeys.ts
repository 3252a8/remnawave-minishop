/**
 * Keyboard support for the checkout's button radio groups (tariffs, periods,
 * strategies, methods), as in a native radio group: one Tab stop on the
 * chosen option, arrows and Home/End move the choice and the focus.
 * Use as an attachment on the `role="radiogroup"` element. One with `data-ends`
 * stops at its first and last option instead of going round.
 */
const NEXT = new Set(["ArrowRight", "ArrowDown"]);
const PREVIOUS = new Set(["ArrowLeft", "ArrowUp"]);

function radiosOf(group: HTMLElement): HTMLElement[] {
  return Array.from(group.querySelectorAll<HTMLElement>('[role="radio"]')).filter(
    (radio) =>
      radio.closest('[role="radiogroup"]') === group &&
      !radio.hasAttribute("disabled") &&
      radio.getAttribute("aria-disabled") !== "true"
  );
}

/** The option a keyboard press moves to, or -1 when the key is not handled. */
export function radioKeyTarget(key: string, index: number, count: number, ends = false): number {
  if (count < 1) return -1;
  if (NEXT.has(key)) return ends ? Math.min(count - 1, index + 1) : (index + 1) % count;
  if (PREVIOUS.has(key)) return ends ? Math.max(0, index - 1) : (index - 1 + count) % count;
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return -1;
}

export function radioGroupKeys(group: HTMLElement): () => void {
  const sync = () => {
    const radios = radiosOf(group);
    const checked = radios.find((radio) => radio.getAttribute("aria-checked") === "true");
    const stop = checked || radios[0];
    for (const radio of radios) radio.tabIndex = radio === stop ? 0 : -1;
  };
  const onKeydown = (event: KeyboardEvent) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const radios = radiosOf(group);
    const current = radios.findIndex((radio) => radio === document.activeElement);
    if (current < 0) return;
    const next = radioKeyTarget(event.key, current, radios.length, "ends" in group.dataset);
    if (next < 0) return;
    // At an end the key still belongs to the group: the window does not scroll instead.
    event.preventDefault();
    if (next === current) return;
    radios[next].focus();
    radios[next].click();
  };
  sync();
  const observer = new MutationObserver(sync);
  observer.observe(group, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ["aria-checked", "disabled"],
  });
  group.addEventListener("keydown", onKeydown);
  return () => {
    observer.disconnect();
    group.removeEventListener("keydown", onKeydown);
  };
}
