/**
 * The theme on the page around the shell: its style sheets (`ShellThemeSheets.svelte`), the
 * tokens and attributes of `<html>`, its fonts, the bars of Telegram and the purchase windows.
 */
import { setCheckoutWindowTheme } from "$lib/checkout/windowTheme.svelte";
import { LOOK_PENDING_ATTRIBUTE, LOOK_SHEET_WAIT_MS, themeStyleChoice } from "$lib/theme/looks";
import { applyThemeDocumentEffects, applyThemeRootTokens } from "$lib/webapp/shellEffects";
import { syncTelegramChrome } from "$lib/webapp/telegramChrome";
import { syncThemeFontFiles, syncThemeGoogleFonts } from "$lib/webapp/themeStyle";
import type { ThemeView } from "$lib/webapp/themeView";
import { isSheetView, loadHomeView } from "./home/homeViews";

/** The view of the home screen's subscription a look sheet draws, if it is of one. */
function viewOfSheet(look: string) {
  const view = look.startsWith("home-") ? look.slice("home-".length) : "";
  return isSheetView(view) ? view : null;
}

/** Called while the shell is created; `apply()` after the shell's own first effects. */
export function createShellTheme({
  view,
  telegram,
}: {
  view: () => ThemeView;
  telegram: () => Parameters<typeof syncTelegramChrome>[0];
}) {
  const style = $derived(view().shellStyle);
  const themeClass = $derived(view().shellThemeClass);
  const attributes = $derived(view().shellLookAttributes);
  const sheets = $derived(view().shellLookStyleSheets);
  const entry = $derived(view().effectiveThemeEntry);
  let stylesheetRevision = $state(0);
  // A look sheet the shell needs and has not loaded yet hides the shell, so the
  // core's own look never shows in between; the first frame of the server links
  // them in <head>, where they load before anything is drawn.
  let loadedSheets = $state<string[]>([]);
  // A view of the home screen's subscription has code of its own too: it comes
  // with its sheet, so the home screen shows it at once.
  let loadedViewCode = $state<string[]>([]);
  const pending = $derived(
    sheets.some(
      (look) =>
        !loadedSheets.includes(look) || (viewOfSheet(look) && !loadedViewCode.includes(look))
    )
  );
  function sheetSettled(look: string) {
    if (!loadedSheets.includes(look)) loadedSheets = [...loadedSheets, look];
  }
  function viewCodeSettled(look: string) {
    if (!loadedViewCode.includes(look)) loadedViewCode = [...loadedViewCode, look];
  }
  $effect(() => {
    for (const look of sheets) {
      const home = viewOfSheet(look);
      // A failed load is settled too: the view says nothing then, the shop shows.
      const settle = () => viewCodeSettled(look);
      if (home) void loadHomeView(home).then(settle, settle);
    }
  });

  function apply(): void {
    $effect(() => {
      // Re-run after a file theme's stylesheet finishes loading so its root CSS
      // variables are available to body/portal surfaces and Telegram chrome.
      stylesheetRevision;
      applyThemeRootTokens(style, themeClass, attributes);
      document.documentElement.toggleAttribute(LOOK_PENDING_ATTRIBUTE, pending);
      applyThemeDocumentEffects(entry);
      syncThemeGoogleFonts(entry);
      syncThemeFontFiles(entry);
      // The server's first frame also sets icon masks on .app-shell and :root.
      // Retire it once the live theme owns the tokens and fonts, including empty slots.
      if (entry) document.getElementById("webapp-initial-theme")?.remove();
      syncTelegramChrome(telegram(), entry?.tokens as Record<string, unknown> | null);
    });

    // The purchase windows look like the theme where their template has no style of its own.
    $effect(() => {
      setCheckoutWindowTheme(themeStyleChoice(entry));
    });

    // A sheet that never answers must not hide the shop: show it after a while.
    $effect(() => {
      if (!pending) return;
      const waiting = [...sheets];
      const timer = setTimeout(() => {
        waiting.forEach(sheetSettled);
        waiting.forEach(viewCodeSettled);
      }, LOOK_SHEET_WAIT_MS);
      return () => clearTimeout(timer);
    });
  }

  return {
    apply,
    sheetSettled,
    stylesheetLoaded: () => {
      stylesheetRevision += 1;
    },
  };
}

export type ShellTheme = ReturnType<typeof createShellTheme>;
