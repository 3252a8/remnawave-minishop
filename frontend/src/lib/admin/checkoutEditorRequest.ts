import { settingAnchor } from "./settingsSearchTarget";

/**
 * A one-time request to open the active template's editor: payment settings
 * lead to the checkout settings that moved into it. Read once by the template
 * library when the Appearance section opens.
 */
let requested = false;

export function requestCheckoutEditor(): void {
  requested = true;
}

export function takeCheckoutEditorRequest(): boolean {
  const open = requested;
  requested = false;
  return open;
}

/** Once the lazy dialog mounts, scroll only its settings column, never the page behind it. */
export function revealCheckoutSetting(key: string) {
  if (!key) return;
  return (column: HTMLElement) => {
    const frame = requestAnimationFrame(() => {
      const row = settingAnchor(key, column);
      if (!row) return;
      row.tabIndex = -1;
      row.focus({ preventScroll: true });
      const offset = row.getBoundingClientRect().top - column.getBoundingClientRect().top;
      column.scrollTop += offset - Math.max(12, (column.clientHeight - row.offsetHeight) / 2);
    });
    return () => cancelAnimationFrame(frame);
  };
}
