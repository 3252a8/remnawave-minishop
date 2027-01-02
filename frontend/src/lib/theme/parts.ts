/**
 * The theme contract: named parts of the Mini App that a theme may style.
 *
 * An element that is a part carries `data-part="<name>"`; its state, when it has
 * one, is in `data-state`. Themes select parts by these attributes instead of
 * the internal class names of the screens, which change with the code.
 *
 * One element is one part. A screen block whose root is a shared primitive (a
 * `Card` that is the subscription block, say) carries the block's name: the
 * block is the more precise address, and the primitive's classes stay as they
 * were.
 *
 * Every primitive also carries `data-part-base` with its own name, whatever
 * `data-part` says: `[data-part-base="card"]` reaches every card, the blocks that
 * are cards included. The registry records that base for each block (`base`).
 *
 * Checkout parts are not marked with `data-part` yet: their documented `.co-*`
 * classes (docs/features/webapp-themes.md) are listed as synonyms, and a
 * primitive lists the checkout classes that mean the same thing.
 *
 * Rules for changes (docs/features/theme-contract.md): adding a part is free;
 * renaming one keeps the old name as a synonym for at least two minor
 * releases and is announced in CHANGELOG.md "For theme authors"; removing one
 * needs a new `theme_api`.
 *
 * `backend/config/theme_packages/contract/theme-contract.json` is generated from this file:
 * `npm --prefix frontend run generate:theme-contract`.
 */

/** Values of `data-state` that belong to the contract. */
export const THEME_PART_STATES = [
  "active",
  "current",
  "done",
  "locked",
  "disabled",
  "open",
] as const;
export type ThemePartState = (typeof THEME_PART_STATES)[number];

export const THEME_PART_GROUPS = [
  "shell",
  "nav",
  "screen",
  "home",
  "devices",
  "install",
  "invite",
  "support",
  "settings",
  "status",
  "payments",
  "primitive",
  "checkout",
] as const;
export type ThemePartGroup = (typeof THEME_PART_GROUPS)[number];

export type ThemePartSpec = {
  readonly group: ThemePartGroup;
  /** What the part is, for the generated contract and its documentation page. */
  readonly summary: string;
  /** Contract states the part can be in. */
  readonly states?: readonly ThemePartState[];
  /**
   * `data-state` values the element had before the contract. They stay for the
   * themes that use them and are not contract states.
   */
  readonly ownStates?: readonly string[];
  /** Documented class selectors that address the same part where `data-part` is not set. */
  readonly synonyms?: readonly string[];
  /**
   * The primitive the part is drawn with: its element carries this name in
   * `data-part-base`. Primitives are their own base and do not set it.
   */
  readonly base?: ThemePrimitive;
};

/** Parts that are primitives: the values of `data-part-base`. */
export const THEME_PRIMITIVES = [
  "card",
  "button",
  "chip",
  "field",
  "plate",
  "dialog",
  "sheet",
] as const;
export type ThemePrimitive = (typeof THEME_PRIMITIVES)[number];

export const THEME_PARTS = {
  // Shell
  shell: {
    group: "shell",
    summary: "The root of the Mini App; theme key and variant classes sit here.",
  },
  "shell.screen": {
    group: "shell",
    summary: "The frame of a cabinet screen, with the menu inside.",
  },
  "shell.header": {
    group: "shell",
    summary: "The brand row above inner screens (logo and shop name).",
  },

  // Menu
  nav: {
    group: "nav",
    summary:
      "The main menu in the theme's format: a bar, an island, tabs, a column, a sheet, a fan, a switch, a bar on top or tiles.",
  },
  "nav.item": {
    group: "nav",
    summary: "A menu entry; the open screen's entry is current.",
    states: ["current"],
  },
  "nav.toggle": {
    group: "nav",
    summary: "The button that opens the menu: the sheet's at the bottom, the round one.",
  },
  "nav.sheet": {
    group: "nav",
    summary: "The open menu over the screen: the sheet, the round button's fan.",
  },
  "nav.brand": {
    group: "nav",
    summary: "The logo and shop name inside the bar on top of a computer.",
  },
  "nav.tile": {
    group: "nav",
    summary: "A section as a tile on the home screen, when the theme has no menu.",
  },
  "nav.back": {
    group: "nav",
    summary: "The way back to the home screen's tiles, when the theme has no menu.",
  },

  // Screen headings
  "screen.header": {
    group: "screen",
    summary: "The heading of a cabinet screen: icon tile, title, subtitle and actions.",
  },
  "screen.back": {
    group: "screen",
    summary: "The way back from a sub-screen.",
    base: "button",
  },

  // Home
  "home.logo": { group: "home", summary: "The logo and shop name on the home screen." },
  "home.devices": {
    group: "home",
    summary: "The devices of the subscription: a bar of the places taken or the places themselves.",
    base: "card",
  },
  "home.hero": {
    group: "home",
    summary:
      "The hero under the sections: the tariff's glass figure, its picture or the theme's own.",
  },
  "home.banner": {
    group: "home",
    summary: "A banner: announcements, maintenance, grace period, surveys.",
  },
  "home.notifications": {
    group: "home",
    summary: "The offer to turn on notifications in Telegram.",
    base: "card",
  },
  "home.balance": { group: "home", summary: "The balance card.", base: "card" },
  "home.summary": {
    group: "home",
    summary: "The compact home: subscription, traffic and balance in one card.",
    base: "card",
  },
  "home.subscription": {
    group: "home",
    summary: "The active subscription: status, tariff, end date, change and auto-renewal.",
    base: "card",
  },
  "home.traffic": { group: "home", summary: "Used traffic of the subscription.", base: "card" },
  "home.premium-traffic": { group: "home", summary: "Used premium traffic.", base: "card" },
  "home.trial": { group: "home", summary: "The trial offer.", base: "card" },
  "home.reward": {
    group: "home",
    summary: "A reward for signing in or for an invitation.",
    base: "card",
  },
  "home.status": { group: "home", summary: "The server status card.", base: "card" },
  "home.actions": {
    group: "home",
    summary: "The main buttons under the cards: connect, pay, renew.",
  },

  // Devices
  "devices.summary": {
    group: "devices",
    summary: "Device limit and the way to add places.",
    base: "card",
  },
  "devices.card": { group: "devices", summary: "A connected device.", base: "card" },
  "devices.family": {
    group: "devices",
    summary: "The way to the people who share the subscription.",
    base: "card",
  },

  // Install guide
  "install.picker": { group: "install", summary: "The choice of platform and app.", base: "card" },
  "install.step": { group: "install", summary: "A step of the instruction.", base: "card" },
  "install.subscription": {
    group: "install",
    summary: "The subscription link with QR code and copy.",
    base: "card",
  },

  // Invitations
  "invite.bonus": { group: "invite", summary: "A card of the referral program.", base: "card" },
  "invite.letter": {
    group: "invite",
    summary: "The letter to a friend over the card of the referral program.",
    base: "card",
  },

  // Support
  "support.overview": {
    group: "support",
    summary: "The support card with new ticket.",
    base: "card",
  },
  "support.list": { group: "support", summary: "The list of the user's tickets.", base: "card" },
  "support.ticket": { group: "support", summary: "A ticket in the list." },
  "support.chat": {
    group: "support",
    summary: "The opened ticket as a block of the screen (a theme's arrangement).",
  },
  "support.help": {
    group: "support",
    summary: "The help: its search and topics, on a computer with the opened article beside.",
    base: "card",
  },
  "support.topic": {
    group: "support",
    summary: "A topic of the help as a tile; it follows the settings of tiles.",
    base: "button",
  },
  "support.article": {
    group: "support",
    summary: "An article of the help: its text, its button and the ways to answer.",
  },

  // Settings
  "settings.profile": { group: "settings", summary: "The profile card in settings.", base: "card" },
  "settings.group": {
    group: "settings",
    summary: "A group of rows in settings: one card with dividers.",
    base: "card",
  },

  // Server status
  "status.overview": {
    group: "status",
    summary: "The overall status of the servers.",
    base: "card",
  },
  "status.group": { group: "status", summary: "A group of servers.", base: "card" },
  "status.incident": {
    group: "status",
    summary: "An incident or maintenance notice.",
    base: "card",
  },

  // Payment history
  "payments.heading": {
    group: "payments",
    summary: "The heading card of the payment history.",
    base: "card",
  },

  // Primitives
  card: {
    group: "primitive",
    summary: "A card: a raised surface that holds a block.",
    states: ["active"],
  },
  button: {
    group: "primitive",
    summary: "A button or a link that looks like one.",
    states: ["disabled"],
  },
  tile: {
    group: "primitive",
    summary: "A selectable tile: payment method, period, package.",
    states: ["active", "locked", "disabled"],
    synonyms: [".co-tile"],
  },
  chip: {
    group: "primitive",
    summary: "A small label: status, reward, discount.",
    synonyms: [".co-pill"],
  },
  "strip.cell": {
    group: "primitive",
    summary: "A cell of a strip of choices: period, package, sum, method.",
    states: ["active"],
    synonyms: [".co-strip-cell"],
  },
  segmented: {
    group: "primitive",
    summary: "A switch of a few options or tabs.",
    synonyms: [".co-segmented"],
  },
  progress: {
    group: "primitive",
    summary: "A progress bar or a bar of steps.",
    ownStates: ["available", "reached", "unlimited", "pending"],
    synonyms: [".co-progress"],
  },
  plate: {
    group: "primitive",
    summary: "A floating hint with a notch: chart readouts and tour hints.",
  },
  dialog: { group: "primitive", summary: "A window in the middle or over the whole screen." },
  sheet: { group: "primitive", summary: "A window that slides up from the bottom." },
  field: {
    group: "primitive",
    summary: "A text or number field.",
    states: ["disabled"],
  },
  "list.row": {
    group: "primitive",
    summary: "A row of a list: a setting, an option, a link.",
    states: ["active"],
    synonyms: [".co-option", ".co-row-button"],
  },

  // Checkout windows: synonyms of the documented classes
  "checkout.window": {
    group: "checkout",
    summary: "A checkout window built from a template.",
    synonyms: [".checkout[data-window]"],
  },
  "checkout.backdrop": {
    group: "checkout",
    summary: "The light of the tariff behind the window.",
    synonyms: [".co-backdrop"],
  },
  "checkout.stage": {
    group: "checkout",
    summary: "The stage with the tariff's object.",
    synonyms: [".co-stage"],
  },
  "checkout.plate": {
    group: "checkout",
    summary: "The plate with the tariff name and large figures.",
    synonyms: [".co-plate"],
  },
  "checkout.plate-cell": {
    group: "checkout",
    summary: "A cell of the plate: caption and value.",
    synonyms: [".co-plate-cell"],
  },
  "checkout.poster": {
    group: "checkout",
    summary: "The poster of a tariff.",
    synonyms: [".co-poster"],
  },
  "checkout.period": {
    group: "checkout",
    summary: "A period card.",
    states: ["active"],
    synonyms: [".co-period-card"],
  },
  "checkout.tariff": {
    group: "checkout",
    summary: "A tariff card.",
    states: ["active"],
    synonyms: [".co-tariff-card"],
  },
  "checkout.picture": {
    group: "checkout",
    summary: "The picture of a tariff.",
    synonyms: [".co-picture"],
  },
  "checkout.figures": {
    group: "checkout",
    summary: "The limits of a tariff in large figures.",
    synonyms: [".co-figures"],
  },
  "checkout.current": {
    group: "checkout",
    summary: "The current tariff when renewing.",
    synonyms: [".co-current"],
  },
  "checkout.term-bar": {
    group: "checkout",
    summary: "The bar of the term under the dates.",
    synonyms: [".co-term-bar"],
  },
  "checkout.pair": {
    group: "checkout",
    summary: "The current and the new tariff when changing.",
    synonyms: [".co-pair-card"],
  },
  "checkout.compare": {
    group: "checkout",
    summary: "The comparison of tariffs when changing.",
    synonyms: [".co-compare-table"],
  },
  "checkout.place": {
    group: "checkout",
    summary: "A device place above the packages of extra devices.",
    synonyms: [".co-place"],
  },
  "checkout.sum": {
    group: "checkout",
    summary: "The large sum of a top-up.",
    synonyms: [".co-sum-field"],
  },
  "checkout.group": {
    group: "checkout",
    summary: "A group of rows.",
    synonyms: [".co-group"],
  },
  "checkout.disclosure": {
    group: "checkout",
    summary: "A row that opens.",
    synonyms: [".co-disclosure"],
  },
  "checkout.recap": {
    group: "checkout",
    summary: "The summary of the choice at the payment step.",
    synonyms: [".co-recap"],
  },
  "checkout.order": {
    group: "checkout",
    summary: "The order column of a wide window.",
    synonyms: [".co-order"],
  },
  "checkout.total": {
    group: "checkout",
    summary: "The total line.",
    synonyms: [".co-total"],
  },
} as const satisfies Record<string, ThemePartSpec>;

export type ThemePartName = keyof typeof THEME_PARTS;

export const THEME_PART_NAMES = Object.keys(THEME_PARTS) as ThemePartName[];

/** Lowercase words joined by dots; a word may contain hyphens. */
export const THEME_PART_NAME_PATTERN = /^[a-z][a-z0-9-]*(\.[a-z][a-z0-9-]*)*$/;

export function isThemePart(name: string): name is ThemePartName {
  return Object.hasOwn(THEME_PARTS, name);
}
