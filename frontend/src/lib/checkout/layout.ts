/**
 * Checkout layout templates (the "purchase appearance" builder).
 *
 * A template only changes how the purchase windows look: window kind, flow,
 * block order and the view of each block. Prices, periods, promo checks,
 * tariff change rules and payment methods stay with the server, exactly as
 * before. `null` (no template, or the built-in "classic") keeps the existing
 * markup untouched.
 *
 * The backend validates the same shape (`backend/bot/services/checkout_layouts.py`)
 * and injects the active, fully resolved template into the Mini App config,
 * so the first frame already has it. Anything unknown here falls back to the
 * default of that field: a template can never break a payment.
 */

export const CHECKOUT_LAYOUT_SCHEMA_VERSION = 1;

/** The window kinds a phone can show; a desktop has one more. */
export const CHECKOUT_WINDOWS = ["sheet", "center", "page"] as const;
/**
 * `wide`: a big window with the choices on the left and the payment on the right.
 * `split`: what is bought over its picture on the left, everything else on the right.
 */
export const CHECKOUT_DESKTOP_WINDOWS = ["sheet", "center", "page", "wide", "split"] as const;
/**
 * Behind the window: nothing, light in the colour of the selected tariff, a
 * picture, or a lit stage with an object on it (`picture` says which one).
 */
export const CHECKOUT_BACKDROPS = ["none", "tariff", "picture", "object"] as const;
/**
 * The pictures every template can use, drawn by `scripts/checkout-art`. A template
 * keeps one as `builtin:<name>`. A tariff without a picture takes them in this
 * order, so that neighbours differ.
 */
export const CHECKOUT_PICTURES = [
  "sphere",
  "wave",
  "ribbon",
  "horizon",
  "eclipse",
  "sun",
  "swirl",
  "petals",
  "smoke",
  "fold",
  "orbits",
  "blocks",
] as const;
/**
 * The glass figures every template can use, drawn by `scripts/checkout-glass` and
 * kept as `builtin:<name>` too. On a stage a tariff without a picture takes them in
 * this order, so that neighbours differ in shape and colour.
 */
export const CHECKOUT_FIGURES = [
  "crystal",
  "spark",
  "globe",
  "cube",
  "crown",
  "shield",
  "planet",
  "rocket",
  "cloud",
  "heart",
  "star",
  "atom",
  "leaf",
  "prism",
  "bolt",
  "infinity",
  "lock",
  "flame",
  "gamepad",
  "cup",
  "server",
  "play",
  "key",
  "tunnel",
  "check",
  "people",
  "home",
  "hourglass",
  "nodes",
  "pin",
  "plane",
  "mask",
  "power",
  "music",
  "eye",
  "hex",
  "arrows",
  "router",
  "chip",
  "signal1",
  "signal2",
  "signal3",
  "signal",
  "bars1",
  "bars2",
  "bars3",
  "bars4",
  "bars",
] as const;
/** The glass objects of whole screens; no tariff takes one by itself. */
export const CHECKOUT_OBJECTS = ["ring", "phones", "coin", "gift"] as const;
/** Corners of the window's parts: as the theme rounds them, or square. */
export const CHECKOUT_CORNERS = ["theme", "square"] as const;
/** What holds the rows together: filled cards, or thin lines between them. */
export const CHECKOUT_EDGES = ["cards", "lines"] as const;
/**
 * Colours: the theme's own, ink on paper (light on black in a dark theme), or a
 * photo studio (a violet night in a dark theme).
 */
export const CHECKOUT_PALETTES = ["theme", "paper", "studio"] as const;
/** The name and the numbers over a picture: printed right on it, or on a plate of their own. */
export const CHECKOUT_LEADS = ["print", "plate"] as const;
/** Cells of a strip: joined by thin lines, or glass tiles with a rainbow rim round the chosen one. */
export const CHECKOUT_TILES = ["plain", "glass"] as const;
/**
 * An own picture on a stage stands still or sways and floats a little. The glass
 * objects have a motion of their own.
 */
export const CHECKOUT_OBJECT_MOTIONS = ["still", "float"] as const;
/**
 * How a tariff is chosen on a plate: by the figures and names on both sides of it, or
 * by the names themselves, which turn in one row. Missing: a strip with all the names.
 */
export const CHECKOUT_SWITCHERS = ["neighbours", "names"] as const;
/** `serif` is the print of names and sums, `grotesque` of the whole window. */
export const CHECKOUT_TITLE_FONTS = ["theme", "serif", "grotesque"] as const;
export const CHECKOUT_FLOWS = ["single", "steps"] as const;
export const CHECKOUT_MOTIONS = ["smooth", "subtle", "none"] as const;
export const CHECKOUT_DENSITIES = ["compact", "regular", "relaxed"] as const;
/** Telegram haptic feedback: none, then a firmer tap on choices and pay with each level. */
export const CHECKOUT_HAPTICS = ["off", "light", "medium", "heavy"] as const;
export const CHECKOUT_PRESELECTS = ["last_paid", "shortest", "best_per_month", "longest"] as const;
export const CHECKOUT_TEXT_SIZES = ["s", "m", "l", "xl"] as const;
export const CHECKOUT_ALIGNS = ["start", "center"] as const;
export const CHECKOUT_SCENARIOS = [
  "first_purchase",
  "renewal",
  "tariff_change",
  "addon",
  "balance_topup",
  "gift",
] as const;

export type CheckoutWindow = (typeof CHECKOUT_WINDOWS)[number];
export type CheckoutDesktopWindow = (typeof CHECKOUT_DESKTOP_WINDOWS)[number];
export type CheckoutBackdrop = (typeof CHECKOUT_BACKDROPS)[number];
export type CheckoutPictureName = (typeof CHECKOUT_PICTURES)[number];
export type CheckoutFigureName = (typeof CHECKOUT_FIGURES)[number];
export type CheckoutObjectName = (typeof CHECKOUT_OBJECTS)[number];
export type CheckoutCorners = (typeof CHECKOUT_CORNERS)[number];
export type CheckoutEdges = (typeof CHECKOUT_EDGES)[number];
export type CheckoutPalette = (typeof CHECKOUT_PALETTES)[number];
export type CheckoutLead = (typeof CHECKOUT_LEADS)[number];
export type CheckoutTiles = (typeof CHECKOUT_TILES)[number];
export type CheckoutObjectMotion = (typeof CHECKOUT_OBJECT_MOTIONS)[number];
export type CheckoutSwitcher = (typeof CHECKOUT_SWITCHERS)[number];
export type CheckoutTitleFont = (typeof CHECKOUT_TITLE_FONTS)[number];
export type CheckoutFlow = (typeof CHECKOUT_FLOWS)[number];
export type CheckoutMotion = (typeof CHECKOUT_MOTIONS)[number];
export type CheckoutDensity = (typeof CHECKOUT_DENSITIES)[number];
export type CheckoutHaptics = (typeof CHECKOUT_HAPTICS)[number];
export type CheckoutPreselect = (typeof CHECKOUT_PRESELECTS)[number];
export type CheckoutTextSize = (typeof CHECKOUT_TEXT_SIZES)[number];
export type CheckoutAlign = (typeof CHECKOUT_ALIGNS)[number];
export type CheckoutScenario = (typeof CHECKOUT_SCENARIOS)[number];

/** Each block type and the views it supports; the first view is the default. */
export const CHECKOUT_BLOCK_VIEWS = {
  header: ["bar", "hero", "center", "caption"],
  /** The store's own subscription description: a template only places it. */
  description: ["plain", "card"],
  text: ["plain", "card"],
  tariffs: ["carousel", "grid", "list", "tabs", "pair", "poster"],
  limits: ["list", "inline", "hidden"],
  periods: ["tiles", "list", "switch", "cards", "row", "featured", "strip"],
  compare: ["table", "inline", "changes"],
  strategy: ["cards", "list", "tiles", "strip"],
  addons: ["sliders", "stepper", "cards", "strip"],
  /** The sum of a balance top-up, with what the balance holds now. */
  amount: ["field", "hero", "strip"],
  /** How a gift reaches its receiver: a link, or an e-mail too. */
  delivery: ["row", "tiles", "strip"],
  promo: ["field", "row", "hidden"],
  balance: ["checkbox", "switch"],
  methods: ["select", "row", "list", "grid", "tiles", "strip"],
  summary: ["inline", "sticky", "bar"],
  divider: ["line", "space"],
} as const;

export type CheckoutBlockType = keyof typeof CHECKOUT_BLOCK_VIEWS;
export type CheckoutBlockView<T extends CheckoutBlockType = CheckoutBlockType> =
  (typeof CHECKOUT_BLOCK_VIEWS)[T][number];

/**
 * Views that only work on the listed screens: two tariff cards compare "now" and
 * "next", package cards and their strip sell one package. Elsewhere the server rejects them and
 * the Mini App draws the block's default view.
 */
export const CHECKOUT_SCREEN_ONLY_VIEWS: Partial<
  Record<CheckoutBlockType, Readonly<Record<string, readonly CheckoutScenario[]>>>
> = {
  tariffs: { pair: ["tariff_change"] },
  addons: { cards: ["addon"], strip: ["addon"] },
};

/**
 * The blocks each screen can show, in their default order. The editor offers
 * exactly these for a screen, and a screen's window draws nothing else, so the
 * order an owner sets is the order the customer sees.
 */
export const CHECKOUT_SCENARIO_BLOCKS: Record<CheckoutScenario, readonly CheckoutBlockType[]> = {
  first_purchase: [
    "header",
    "description",
    "text",
    "tariffs",
    "limits",
    "periods",
    "addons",
    "promo",
    "balance",
    "methods",
    "summary",
    "divider",
  ],
  // A renewal keeps the current tariff, but a subscription on a tariff that is
  // no longer sold chooses a new one here: the tariff block is required.
  renewal: [
    "header",
    "description",
    "text",
    "tariffs",
    "limits",
    "periods",
    "addons",
    "promo",
    "balance",
    "methods",
    "summary",
    "divider",
  ],
  tariff_change: [
    "header",
    "text",
    "tariffs",
    "compare",
    "strategy",
    "methods",
    "summary",
    "divider",
  ],
  addon: ["header", "text", "addons", "promo", "balance", "methods", "summary", "divider"],
  balance_topup: ["header", "amount", "text", "methods", "summary", "divider"],
  // A gift carries the add-ons chosen for it, as the classic gift window does.
  gift: [
    "header",
    "text",
    "tariffs",
    "limits",
    "periods",
    "delivery",
    "addons",
    "promo",
    "balance",
    "methods",
    "summary",
    "divider",
  ],
};

/**
 * Blocks only one screen draws, the last of them required there. A list without
 * that one (the screen follows purchase, or the template was saved before the block
 * existed) gets the missing ones, in their default views, before the first of the
 * `before` blocks.
 */
export const CHECKOUT_SCREEN_OWN_BLOCKS: Partial<
  Record<
    CheckoutScenario,
    { blocks: readonly CheckoutBlockType[]; before: readonly CheckoutBlockType[] }
  >
> = {
  tariff_change: { blocks: ["compare", "strategy"], before: ["methods", "summary"] },
  // Right after the header, above everything else the screen shows.
  balance_topup: { blocks: ["amount"], before: ["text", "methods", "summary", "divider"] },
  // Above the add-ons: their rows share one card with the promo code and the balance.
  gift: {
    blocks: ["delivery"],
    before: ["addons", "promo", "balance", "methods", "summary"],
  },
};

/**
 * The flows each screen can use; the first is the default. Steps need
 * something to choose before paying (a tariff, a period or an add-on): a
 * balance top-up has only its amount and the payment, so it is one screen.
 * The editor offers no flow choice for a screen with a single flow.
 */
export const CHECKOUT_SCENARIO_FLOWS: Record<CheckoutScenario, readonly CheckoutFlow[]> = {
  first_purchase: ["single", "steps"],
  renewal: ["single", "steps"],
  tariff_change: ["single", "steps"],
  addon: ["single", "steps"],
  balance_topup: ["single"],
  gift: ["single", "steps"],
};

/** Blocks that cannot be removed: without them a payment cannot be made. */
export const REQUIRED_CHECKOUT_BLOCKS: readonly CheckoutBlockType[] = [
  "header",
  "tariffs", // shown only when the customer can choose between tariffs
  "periods", // shown only when the tariff has more than one period
  "strategy", // tariff change only
  "amount", // balance top-up only
  "delivery", // gift only
  "methods",
  "summary",
];

export type LocalizedText = Partial<Record<string, string>>;

/**
 * Which facts a tariff card shows. `locations` is kept for templates saved with
 * it: Core has no such data, so nothing draws it and the editor does not offer it.
 */
export const TARIFF_CARD_FACTS = [
  "image",
  "description",
  "traffic",
  "devices",
  "locations",
  "premium",
  "from_price",
  "label",
  "corner",
] as const;
export type TariffCardFact = (typeof TARIFF_CARD_FACTS)[number];

/** How a renewal shows the customer's own tariff: not at all, a line, a card or a poster. */
export const CHECKOUT_CURRENT_TARIFFS = ["none", "row", "card", "poster"] as const;
export type CheckoutCurrentTariff = (typeof CHECKOUT_CURRENT_TARIFFS)[number];

/**
 * A block with its options. A screen that follows purchase takes purchase's options
 * too, so an option may sit in a block of another screen: it acts only on its own.
 */
export type CheckoutBlock = {
  type: CheckoutBlockType;
  view?: string;
  /** text: Markdown-free plain text per language, up to 500 characters. */
  text?: LocalizedText;
  /** Optional caption above the block, per language; empty = the default translation. */
  label?: LocalizedText;
  /** periods: "auto" = lowest price per month, "none", or a fixed period in months. */
  badge?: "auto" | "none" | number;
  /** periods: show the price per month under each period. */
  per_month?: boolean;
  /** tariffs: facts shown on each tariff card. */
  show?: TariffCardFact[];
  /** tariffs (carousel/grid): the picture may rise above the card's top edge. */
  image_overflow?: boolean;
  /** tariffs (carousel/grid/poster): traffic and devices as two big numbers instead of rows. */
  figures?: boolean;
  /** tariffs (renewal): the customer's tariff with its limits and dates; missing = "none". */
  current?: CheckoutCurrentTariff;
  /** tariffs (gift): a ribbon with a bow on the cards. */
  ribbon?: boolean;
  /** tariffs (poster on a plate): how another one is chosen; missing = a strip of names. */
  switcher?: CheckoutSwitcher;
  /** tariffs (poster) and addons (with `result`): bars compare the tariffs, or count the devices. */
  scale?: boolean;
  /** addons (sliders): open the amounts right away; closed they are one line with an edit button. */
  expanded?: boolean;
  /** addons (add-on purchase): what the limit becomes, above the packages. */
  result?: boolean;
};

export type CheckoutTariffAppearance = {
  /** Uploaded asset URL (`/api/checkout-layouts/assets/<sha>.<ext>`) or `builtin:<name>`. */
  image?: string;
  /** #rrggbb accent for the card border, price and selected states. */
  accent?: string;
  /** Short caption on the card, e.g. "Popular". */
  label?: LocalizedText;
  /** One or two characters shown in the card corners, like a playing card. */
  corner?: string;
};

export type CheckoutTypography = {
  title: CheckoutTextSize;
  price: CheckoutTextSize;
  card_align: CheckoutAlign;
  /** Names of tariffs and big sums; missing in older templates: "theme". */
  title_font: CheckoutTitleFont;
};

/** What the parts of a window are made of; the first value of each is how they always looked. */
export type CheckoutSurface = {
  corners: CheckoutCorners;
  edges: CheckoutEdges;
  palette: CheckoutPalette;
  lead: CheckoutLead;
  tiles: CheckoutTiles;
  /** An own picture on a stage; missing in older templates: "still". */
  object_motion: CheckoutObjectMotion;
};

/**
 * One screen's own settings. Every field is optional: a missing field takes
 * the template's value (the first purchase screen), so a screen differs only
 * where its owner chose so.
 */
export type CheckoutScenarioOverride = {
  /** Replaces the base block list for this scenario (its own order and views). */
  blocks?: CheckoutBlock[];
  /** Hides blocks of the base list (required blocks are kept). */
  hide?: CheckoutBlockType[];
  window?: { phone?: CheckoutWindow; desktop?: CheckoutDesktopWindow };
  backdrop?: CheckoutBackdrop;
  picture?: string;
  surface?: Partial<CheckoutSurface>;
  flow?: CheckoutFlow;
  skip_single_choice?: boolean;
  preselect?: CheckoutPreselect;
  motion?: CheckoutMotion;
  animate_values?: boolean;
  density?: CheckoutDensity;
  haptics?: CheckoutHaptics;
  typography?: Partial<CheckoutTypography>;
};

export type CheckoutLayout = {
  schema_version: number;
  key: string;
  name: LocalizedText;
  based_on?: string | null;
  window: { phone: CheckoutWindow; desktop: CheckoutDesktopWindow };
  /** Missing in templates saved before it existed: "none", as they looked. */
  backdrop: CheckoutBackdrop;
  /**
   * What the `picture` and `object` backdrops show: "tariff" (the selected tariff's own picture,
   * as templates without this field do), `builtin:<name>` or an uploaded asset URL.
   */
  picture: string;
  surface: CheckoutSurface;
  flow: CheckoutFlow;
  /** Skip a step (or hide a block) where there is nothing to choose. */
  skip_single_choice: boolean;
  preselect: CheckoutPreselect;
  motion: CheckoutMotion;
  /** Prices and limits roll to a new value; `motion: "none"` switches it off too. */
  animate_values: boolean;
  density: CheckoutDensity;
  /** Missing in templates saved before it existed: "off", as they behaved. */
  haptics: CheckoutHaptics;
  typography: CheckoutTypography;
  /** Keyed by tariff key. Shared by every screen. */
  tariffs: Record<string, CheckoutTariffAppearance>;
  blocks: CheckoutBlock[];
  scenarios: Partial<Record<CheckoutScenario, CheckoutScenarioOverride>>;
};

/** Block order of the built-in templates; the backend owns the full built-ins. */
export const DEFAULT_CHECKOUT_BLOCKS: CheckoutBlock[] = [
  { type: "header", view: "bar" },
  { type: "description", view: "plain" },
  { type: "tariffs", view: "list", show: ["description", "traffic", "devices", "from_price"] },
  { type: "limits", view: "list" },
  { type: "periods", view: "tiles", badge: "none", per_month: true },
  { type: "addons", view: "sliders" },
  { type: "methods", view: "select" },
  { type: "promo", view: "field" },
  { type: "balance", view: "checkbox" },
  { type: "summary", view: "inline" },
];

export function defaultCheckoutLayout(): CheckoutLayout {
  return {
    schema_version: CHECKOUT_LAYOUT_SCHEMA_VERSION,
    key: "custom",
    name: {},
    based_on: null,
    window: { phone: "center", desktop: "center" },
    backdrop: "none",
    picture: "tariff",
    surface: {
      corners: "theme",
      edges: "cards",
      palette: "theme",
      lead: "print",
      tiles: "plain",
      object_motion: "still",
    },
    flow: "single",
    skip_single_choice: true,
    preselect: "last_paid",
    motion: "smooth",
    animate_values: true,
    density: "regular",
    haptics: "light",
    typography: { title: "m", price: "m", card_align: "start", title_font: "theme" },
    tariffs: {},
    blocks: DEFAULT_CHECKOUT_BLOCKS.map((block) => ({ ...block })),
    scenarios: {},
  };
}
