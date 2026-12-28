import { settingAnchor } from "$lib/admin/settingsSearchTarget";

/**
 * Scrolls only the editor's middle column to a control: `scrollIntoView` would also scroll
 * the admin page behind the dialog and shift the whole dialog up with it.
 */
export function revealInColumn(column: HTMLElement | null, target: HTMLElement | null): void {
  if (!target || !column) return;
  const tabs = column.querySelector<HTMLElement>(".cb-tabs-list, .cb-return")?.offsetHeight ?? 0;
  const top = target.getBoundingClientRect().top - column.getBoundingClientRect().top;
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  column.scrollTo({
    top: Math.max(0, column.scrollTop + top - tabs - 12),
    behavior: still ? "auto" : "smooth",
  });
}

/**
 * An attachment of an editor's middle column: the row of the setting the settings search
 * leads to gets the focus and stands in the middle of the column, once the editor mounts.
 * `instead`: the row of a setting whose own row is not drawn now.
 */
export function revealSetting(key: string, instead = "") {
  if (!key) return;
  return (column: HTMLElement) => {
    const frame = requestAnimationFrame(() => {
      const row = settingAnchor(key, column) ?? (instead ? settingAnchor(instead, column) : null);
      if (!row) return;
      row.tabIndex = -1;
      row.focus({ preventScroll: true });
      const offset = row.getBoundingClientRect().top - column.getBoundingClientRect().top;
      column.scrollTop += offset - Math.max(12, (column.clientHeight - row.offsetHeight) / 2);
    });
    return () => cancelAnimationFrame(frame);
  };
}
