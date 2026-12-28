import { settingsFieldAnchorKey } from "./settingsSections";

export function settingsSearchTargetKey(): string {
  if (typeof window === "undefined") return "";
  const prefix = `#${settingsFieldAnchorKey("")}`;
  return window.location.hash.startsWith(prefix) ? window.location.hash.slice(prefix.length) : "";
}

export function clearSettingsSearchTarget(key: string): void {
  if (key && settingsSearchTargetKey() === key) {
    window.history.replaceState(
      window.history.state,
      "",
      window.location.pathname + window.location.search
    );
  }
}

export function settingAnchor(key: string, root: ParentNode = document): HTMLElement | null {
  return root.querySelector<HTMLElement>(
    `[data-settings-anchor="${CSS.escape(settingsFieldAnchorKey(key))}"]`
  );
}

/** Only explicit navigation needs to focus a section. Keep its gaps inert afterwards. */
export function focusSettingsBlock(row: HTMLElement): void {
  if (!row.matches("[tabindex], input, button, textarea, select, a[href]")) {
    row.tabIndex = -1;
    row.addEventListener("blur", () => row.removeAttribute("tabindex"), { once: true });
  }
  row.focus({ preventScroll: true });
}

export function focusSettingsSearchTarget(key: string): boolean {
  const row =
    settingAnchor(key) ??
    Array.from(document.querySelectorAll<HTMLElement>(".admin-setting")).find((element) =>
      Array.from(element.querySelectorAll("code")).some((code) => code.textContent === key)
    );
  if (!row) return false;
  row.classList.add("is-search-highlighted");
  focusSettingsBlock(row);
  // A block taller than the screen (the library of themes) is shown from its heading.
  row.scrollIntoView({ block: row.offsetHeight > window.innerHeight ? "start" : "center" });
  return true;
}
