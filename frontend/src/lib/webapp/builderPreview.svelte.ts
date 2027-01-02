/**
 * The Mini App as the theme editor's live preview (`?preview=builder`).
 *
 * The editor puts the real Mini App in an iframe of the same origin and sends the
 * draft by `postMessage`: the catalogue with the edited theme, its own CSS, the
 * scheme and the screen to show. The app draws the draft as `?theme_preview` draws
 * a stored one (`themeView.ts`), so nothing is saved and nothing reloads. Messages of
 * another origin or of another window than the parent are ignored.
 *
 * The settings show a customer's screens the same way: the cabinet with the shop's own menu
 * buttons, and the sign-in screen (`?preview=login`), where nobody is signed in and nothing is
 * loaded. Nothing can be pressed in either.
 */
import { ROLES_RULE } from "../theme/roles";
import { untrack } from "svelte";
import type { CheckoutLayout, CheckoutScenario } from "$lib/checkout/layout";
import type { CheckoutPreviewTariffs } from "$lib/checkout/previewTariffs";
import { shellState } from "./shellState.svelte";
import { PREVIEW_CUSTOMER_STATES, type PreviewCustomerState } from "./previewCustomer";
import { ownLogo, shopLogo } from "./shopLogo.svelte";
import { THEME_PREFERENCE_DEFAULT } from "./themePreference";
import type { MenuButtonView } from "./types";

export const BUILDER_PREVIEW_MESSAGE = "minishop:builder-preview";
export const BUILDER_PREVIEW_READY = "minishop:builder-preview-ready";
const STYLE_ID = "builder-preview-css";
const BASE_STYLE_ID = "builder-preview-base-css";
const SCREENS = new Set(["home", "devices", "invite", "support", "settings"]);

export type BuilderPreviewScreen = "home" | "devices" | "invite" | "support" | "settings";
/**
 * A purchase window over the app: the template editor's draft drawn in a theme of the
 * library («Show in a theme»). The window takes the theme as in the shop.
 */
export type BuilderPreviewCheckout = {
  layout: CheckoutLayout;
  scenario: CheckoutScenario;
  device: "phone" | "desktop";
  tariffs?: CheckoutPreviewTariffs | null;
  description?: string;
  language?: string;
};
/**
 * What the settings beside the preview say of the sign-in screen, in the words of the page's
 * config: the frame has the one it was opened with.
 */
export type BuilderPreviewLogin = {
  title: string;
  authProviders: string[];
  emailAuthEnabled: boolean;
  compactLoginEnabled: boolean;
  wideAuthProviders: string[];
  registrationInviteOnlyEnabled: boolean;
  maintenanceModeEnabled: boolean;
  /** The shop closes itself when the panel of Remnawave does not answer. */
  maintenanceAutoEnabled: boolean;
  primaryColor: string;
  telegramOAuthClientId: number;
};
export type BuilderPreviewMessage = {
  type: typeof BUILDER_PREVIEW_MESSAGE;
  key: string;
  catalog: { default_theme: string; themes: Record<string, unknown>[] };
  css: string;
  /** The sheet a theme of the older format brought (`migrated.css`), in core.base. */
  base_css?: string;
  /** "" — as the shop's theme opens for a customer who has chosen nothing. */
  variant: "dark" | "light" | "";
  screen: BuilderPreviewScreen;
  checkout?: BuilderPreviewCheckout | null;
  /** The sheet or the round button's fan shown open («Open the menu» of the editor). */
  nav_open?: boolean;
  /** A sample window of the cabinet over the app («Windows and notices» of the editor). */
  dialog_sample?: boolean;
  /** A sample notice: every new number shows it once more, 0 takes it away. */
  toast_sample?: number;
  /**
   * Examples: what the demo's customer would not have now drawn too, each marked
   * «example» (`previewExamples`) — every button of the home's group on «Buttons».
   */
  examples?: boolean;
  /** The block whose row is open in «Order», and the names of the rows: `previewFocus`. */
  block?: { type: string; names: Record<string, string> } | null;
  /**
   * The customer to draw instead of the data's own: the subscription ending, over, a
   * trial or the traffic spent (`previewCustomer.ts`); none or "" for the data as they are.
   */
  customer?: PreviewCustomerState | null;
  /** The shop's logo now: the frame was opened with the one before. */
  logo?: string;
  /** The sign-in screen of `?preview=login`. */
  login?: BuilderPreviewLogin | null;
  /** The shop's own buttons as they are being edited: `previewMenu`. */
  menu_buttons?: MenuButtonView[] | null;
};

/**
 * The customer the editor asks the preview to draw, and when it was asked: the data are
 * rewritten from that moment (an end «in 22 hours» counts down from it).
 */
export const previewCustomer = $state<{ state: PreviewCustomerState; at: number }>({
  state: "",
  at: 0,
});

function customerOf(value: unknown): PreviewCustomerState {
  return (PREVIEW_CUSTOMER_STATES as readonly unknown[]).includes(value)
    ? (value as PreviewCustomerState)
    : "";
}

/**
 * What the editor asks of the menu: the sheet or the fan open. The menu
 * (`webapp/nav/NavMenu.svelte`) follows it whenever it changes.
 */
export const previewNav = $state({ open: false });

/** What the editor asks of the windows: a sample one open (`PreviewSampleDialog.svelte`). */
export const previewDialog = $state({ open: false });
/** What the editor asks of the notices: the number of the sample to show (`PreviewSampleToast.svelte`). */
export const previewToast = $state({ count: 0 });
/**
 * What the editor asks of the screens: examples of what the demo's customer would not
 * have now, so a setting shows whatever the demo's state (every button of the home's
 * group on «Buttons», and so more devices or bonuses for a screen that takes it). Each
 * example is marked «example» (webapp/PreviewExample.svelte), so the demo does not
 * deceive.
 */
export const previewExamples = $state({ on: false });

/**
 * The block whose row is open in the editor's «Order»: brought into sight, and drawn by an
 * example when the customer has nothing for it now (`previewSamples.ts`).
 */
export const previewFocus = $state<{ block: string; names: Record<string, string> }>({
  block: "",
  names: {},
});

/** The shop's own buttons the cabinet draws instead of the saved ones; null for those. */
export const previewMenu = $state<{ buttons: MenuButtonView[] | null }>({ buttons: null });

/** The cabinet is the editor's preview: a block of data the shop has none of is an example. */
export const previewing = $state({ on: false });

/** What the preview says back when the sample window was closed in it. */
export const BUILDER_PREVIEW_DIALOG_CLOSED = "minishop:builder-preview-dialog-closed";
export function closePreviewDialog(): void {
  previewDialog.open = false;
  if (previewing.on)
    window.parent.postMessage({ type: BUILDER_PREVIEW_DIALOG_CLOSED }, window.location.origin);
}

/**
 * What the preview says back of the screen: the blocks drawn now with their heights, px, and
 * whether they fill the screen whole, so there is no free place for «Position» to give.
 */
export const BUILDER_PREVIEW_BLOCKS = "minishop:builder-preview-blocks";
export function reportBlocks(blocks: Record<string, number>, full: boolean): void {
  if (previewing.on)
    window.parent.postMessage(
      { type: BUILDER_PREVIEW_BLOCKS, blocks, full },
      window.location.origin
    );
}

function isMessage(value: unknown): value is BuilderPreviewMessage {
  if (!value || typeof value !== "object") return false;
  const message = value as Partial<BuilderPreviewMessage>;
  return (
    message.type === BUILDER_PREVIEW_MESSAGE &&
    typeof message.key === "string" &&
    Boolean(message.catalog && Array.isArray(message.catalog.themes)) &&
    typeof message.css === "string"
  );
}

/**
 * The theme's own CSS, in its layer as the server serves it for contract 2; the sheet a
 * theme of the older format brought goes under the parameters, in core.base.
 */
function applyCss(css: string, id = STYLE_ID, layer = "theme.custom"): void {
  let style = document.getElementById(id);
  if (!css.trim()) {
    style?.remove();
    return;
  }
  if (!style) {
    style = document.createElement("style");
    style.id = id;
    document.head.appendChild(style);
  }
  const roles = layer === "theme.custom" ? ROLES_RULE : "";
  style.textContent = `@layer ${layer} {\n${roles}\n${css}\n}`;
}

const PHONE_SCROLL_RULE =
  "@media (max-width: 1023.98px) { * { scrollbar-width: none; } *::-webkit-scrollbar { display: none; } }";

/** What the address asks for: the cabinet, the sign-in screen or no preview at all. */
export function builderPreviewKind(asked: string | null): "builder" | "login" | "" {
  const framed = typeof window !== "undefined" && window.parent !== window;
  return framed && (asked === "builder" || asked === "login") ? asked : "";
}

type LoginConfig = {
  maintenanceModeEnabled?: unknown;
  primaryColor?: unknown;
  themesCatalog?: unknown;
};

/**
 * The catalogue as the server gives it with another main colour of the shop: it goes to the
 * themes that have no accent of their own.
 */
function recolored(catalog: unknown, from: unknown, to: string): unknown {
  const themes = (catalog as { themes?: Record<string, unknown>[] } | null)?.themes;
  const old = String(from || "#00fe7a").toLowerCase();
  if (!to || old === to.toLowerCase() || !Array.isArray(themes)) return catalog;
  return {
    ...(catalog as object),
    themes: themes.map((theme) => {
      const tokens = theme.tokens as Record<string, unknown> | undefined;
      return theme.use_primary_accent !== false &&
        String(tokens?.accent || "").toLowerCase() === old
        ? { ...theme, tokens: { ...tokens, accent: to } }
        : theme;
    }),
  };
}

/** The page's config with the sign-in screen of the settings in it. */
export function withPreviewLogin<T extends LoginConfig>(
  config: T,
  login: BuilderPreviewLogin | null
): T {
  if (!login) return config;
  const { maintenanceAutoEnabled, primaryColor, ...shown } = login;
  return {
    ...config,
    ...shown,
    primaryColor: primaryColor || config.primaryColor,
    themesCatalog: recolored(config.themesCatalog, config.primaryColor, primaryColor),
    // The shop may have closed itself: the page's config knows, the settings do not.
    maintenanceModeEnabled:
      login.maintenanceModeEnabled ||
      (maintenanceAutoEnabled && config.maintenanceModeEnabled === true),
    devMode: false,
  };
}

/** The frame only shows: no press, no typing and no focus, the page scrolls all the same. */
function onlyShow(on: boolean): void {
  document.body.inert = on;
}
/** A click moves the focus into the frame: Escape still closes the window around it. */
function passEscape(event: KeyboardEvent): void {
  const frame = window.frameElement;
  if (event.key !== "Escape" || !document.body.inert || !frame) return;
  frame.dispatchEvent(
    new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true })
  );
}

export function createBuilderPreview(kind: "builder" | "login" | "") {
  let current = $state.raw<BuilderPreviewMessage | null>(null);
  /**
   * The editor's screen last shown. The editor's section shows its screen when it opens
   * and when the data first come; after that the menu of the preview is the owner's: a
   * reload of the data or an edit in the same section does not take it back.
   */
  let shownScreen = "";
  /** The screen the editor shows: the menu marks it as the open tab. */
  function showScreen(screen: string) {
    if (!SCREENS.has(screen) || shellState.screen === screen) return;
    shellState.screen = screen;
    shellState.activeTab = screen;
  }
  /** «Support» opens at its start, not at the article or the form left open in the frame. */
  function leaveSupportView() {
    const { pathname, search, hash } = window.location;
    const start = pathname.replace(/\/support\/.+$/, "/support");
    if (start !== pathname) window.history.replaceState(null, "", `${start}${search}${hash}`);
  }
  /** The editor's screen, once per section of the editor and once the data are there. */
  function followEditor(screen: string | undefined) {
    if (!screen || !shellState.data || screen === shownScreen) return;
    shownScreen = screen;
    if (screen === "support") leaveSupportView();
    showScreen(screen);
  }
  if (kind) {
    // A click into the frame gives its window focus. For the cabinet a focus is a return
    // to the app: the account data, the gifts, the tickets are loaded anew
    // (resumeLifecycle.ts, GiftFeature.svelte, ...), the screens redrawn as they come.
    // The preview draws the admin's own data and nobody returns to it: the frame keeps
    // the focus of its window to itself, before any listener of the app hears it.
    window.addEventListener("focus", (event) => event.stopImmediatePropagation(), {
      capture: true,
    });
    previewing.on = true;
    onlyShow(kind === "login");
    window.addEventListener("keydown", passEscape);
    // A phone draws its scrollbar over the page and only while it moves; a computer's takes
    // 15 px of the drawn phone's width and stands out of its round corner.
    const bars = document.createElement("style");
    bars.textContent = PHONE_SCROLL_RULE;
    document.head.appendChild(bars);
    // The app's first load sends it to its route (home): the editor's screen is shown
    // once the data are there.
    $effect.root(() => {
      $effect(() => {
        const ready = Boolean(shellState.data);
        const screen = current?.screen;
        if (ready) untrack(() => followEditor(screen));
      });
    });
    window.addEventListener("message", (event: MessageEvent) => {
      if (event.origin !== window.location.origin || event.source !== window.parent) return;
      if (!isMessage(event.data)) return;
      current = event.data;
      applyCss(event.data.css);
      applyCss(event.data.base_css || "", BASE_STYLE_ID, "core.base");
      shellState.themePreference =
        event.data.variant === "" || kind === "login"
          ? THEME_PREFERENCE_DEFAULT
          : event.data.variant === "light"
            ? "light"
            : "dark";
      if (kind === "login") shellState.mode = shellState.screen = "login";
      followEditor(event.data.screen);
      shopLogo.url = ownLogo(event.data.logo);
      previewNav.open = event.data.nav_open === true;
      previewDialog.open = event.data.dialog_sample === true;
      previewToast.count = Number(event.data.toast_sample) || 0;
      previewExamples.on = event.data.examples === true;
      previewFocus.block = String(event.data.block?.type ?? "");
      previewFocus.names = event.data.block?.names ?? {};
      previewMenu.buttons = Array.isArray(event.data.menu_buttons) ? event.data.menu_buttons : null;
      // The cabinet beside the settings is the admin's own: «Sign out» there would be real.
      onlyShow(kind === "login" || previewMenu.buttons !== null);
      const customer = customerOf(event.data.customer);
      if (customer !== previewCustomer.state) {
        previewCustomer.state = customer;
        previewCustomer.at = Date.now();
      }
    });
    window.parent.postMessage({ type: BUILDER_PREVIEW_READY }, window.location.origin);
  }
  return {
    get key(): string {
      return current?.key || "";
    },
    /** The scheme being edited: the preview draws the theme in it. */
    get variant(): "dark" | "light" | "" {
      return current?.variant || "";
    },
    /** The sign-in screen's part of the config: `withPreviewLogin`. */
    get login(): BuilderPreviewLogin | null {
      return (kind === "login" && current?.login) || null;
    },
    /** The purchase window to draw over the app, if the editor sends one. */
    get checkout(): BuilderPreviewCheckout | null {
      return current?.checkout || null;
    },
    /** As `readThemePreviewDraft` gives a stored draft. */
    get draft(): { catalog: BuilderPreviewMessage["catalog"] } | null {
      return current ? { catalog: current.catalog } : null;
    },
  };
}
