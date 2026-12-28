/**
 * Attributes and classes of the theme contract below the shell: the cells of a composed
 * screen, what a block's card carries for its outline, picture and status, the layers of
 * the falling shapes. They are in `theme-contract.json` (`block_attributes`, `classes`), so
 * `check` names a mistyped value. The values come from the registries that draw them.
 */
import { CHECKOUT_BLOCK_VIEWS, CHECKOUT_DESKTOP_WINDOWS } from "../checkout/layout";
import { BLOCK_WIDTHS, BUTTONS_LAYOUTS, SCREEN_ALIGNS } from "./composition";
import { STATUS_FORMS } from "./devicesParams";
import { FALL_AMOUNTS, FALL_LAYERS, FALL_SHAPES } from "./effects";
import { HOME_CARE_ACTIONS, HOME_CARE_STATES, HOME_REGISTRY } from "./homeComposition";
import { PHONE_WIDTHS } from "./phoneWidths";
import { SCREEN_REGISTRIES } from "./screensComposition";
import { DEVICE_FRESHNESS } from "../webapp/devicesViews";

export type BlockAttributeSpec = {
  attribute: string;
  summary: string;
  /** Classes it stands on: elsewhere the same name may mean something of another's. */
  on: readonly string[];
  /** A closed list; none for a number. An attribute that is only there has the value "". */
  values: readonly string[];
};

const CELLS = ["home-cell", "screen-cell"] as const;
const GRIDS = ["home-bottom", "screen-grid"] as const;
const registries = [HOME_REGISTRY, ...Object.values(SCREEN_REGISTRIES)];
const each = (values: readonly string[]) => [...new Set(values)].sort();
const PRESENT = [""] as const;

export const THEME_BLOCK_ATTRIBUTES: readonly BlockAttributeSpec[] = [
  {
    attribute: "data-block",
    summary: "The block of a cell; a plugin's is plugin.<plugin>.<view>. Also in the purchase.",
    on: CELLS,
    values: each([
      ...registries.flatMap((registry) => [...registry.blocks]),
      ...Object.keys(CHECKOUT_BLOCK_VIEWS),
    ]),
  },
  {
    attribute: "data-width",
    summary: "The columns of six a cell takes.",
    on: CELLS,
    values: BLOCK_WIDTHS.map(String).sort(),
  },
  {
    attribute: "data-phone-width",
    summary: "The same on a phone, under 1024 px.",
    on: CELLS,
    values: PHONE_WIDTHS.map(String).sort(),
  },
  {
    attribute: "data-phone-fill",
    summary: "The cell shares the place of an empty neighbour of its row on a phone.",
    on: CELLS,
    values: PRESENT,
  },
  {
    attribute: "data-variant",
    summary: "The variant of the block in a cell.",
    on: CELLS,
    values: each(registries.flatMap((registry) => Object.values(registry.variants).flat())),
  },
  {
    attribute: "data-fill",
    summary: "The cell shares the place of an empty neighbour of its row.",
    on: CELLS,
    values: PRESENT,
  },
  {
    attribute: "data-align",
    summary: "Where the blocks of a composed screen stand.",
    on: GRIDS,
    values: SCREEN_ALIGNS,
  },
  {
    attribute: "data-screen",
    summary: "The composed screen, by the name the editor gives it.",
    on: ["screen-grid"],
    values: Object.keys(SCREEN_REGISTRIES),
  },
  {
    attribute: "data-layout",
    summary: "The layout of the group of buttons.",
    on: ["action-stack"],
    values: BUTTONS_LAYOUTS,
  },
  {
    attribute: "data-outline",
    summary: "The cell's card has an outline of the theme.",
    on: [],
    values: PRESENT,
  },
  {
    attribute: "data-outline-tint",
    summary: "The outline tints the card.",
    on: [],
    values: PRESENT,
  },
  {
    attribute: "data-block-picture",
    summary: "The card has a picture: a glass figure or a flat one.",
    on: [],
    values: ["figure", "flat"],
  },
  {
    attribute: "data-care",
    summary: "What the customer's subscription is now, on a view of the home screen.",
    on: ["home-sub-view"],
    values: HOME_CARE_STATES,
  },
  {
    attribute: "data-home-action",
    summary: "The action such a view offers: the quiet change of tariff, or what has to be done.",
    on: ["home-act"],
    values: HOME_CARE_ACTIONS,
  },
  {
    attribute: "data-status-form",
    summary: "The form of the status of the places on «Devices».",
    on: [],
    values: STATUS_FORMS,
  },
  {
    attribute: "data-fresh",
    summary: "How long ago a drawn device fetched the subscription; `ghost`: a free place.",
    on: ["device-drawing"],
    values: [...DEVICE_FRESHNESS, "ghost"],
  },
  {
    attribute: "data-window",
    summary: "The kind of the purchase window.",
    on: ["checkout"],
    values: CHECKOUT_DESKTOP_WINDOWS,
  },
  {
    attribute: "data-fall",
    summary: "The shape a layer of falling shapes draws.",
    on: ["effect-fall-layer"],
    values: FALL_SHAPES,
  },
  {
    attribute: "data-fall-amount",
    summary: "How many shapes fall.",
    on: [],
    values: FALL_AMOUNTS,
  },
  {
    attribute: "data-fall-layer",
    summary: "Whether they fall behind or over the content.",
    on: [],
    values: FALL_LAYERS,
  },
  {
    attribute: "data-fall-index",
    summary: "The number of the layer, from 0.",
    on: [],
    values: [],
  },
  {
    attribute: "data-effect-fall",
    summary: "The shape of the first effect, on the shell.",
    on: [],
    values: FALL_SHAPES,
  },
  {
    attribute: "data-effect-fall-amount",
    summary: "Its amount.",
    on: [],
    values: FALL_AMOUNTS,
  },
  {
    attribute: "data-effect-fall-layer",
    summary: "Its layer.",
    on: [],
    values: FALL_LAYERS,
  },
  {
    attribute: "data-look-pending",
    summary: "On <html> while the sheets of the theme's looks load.",
    on: [],
    values: PRESENT,
  },
];

/** Classes the contract keeps besides the synonyms of parts. */
export const THEME_CONTRACT_CLASSES: readonly { name: string; summary: string }[] = [
  { name: "app-shell", summary: "The shell: the place for a theme's variables." },
  { name: "home-cell", summary: "A cell of the home screen arranged by a theme." },
  { name: "fact-list", summary: "Facts of different kinds, each with its icon." },
  { name: "home-sub-card", summary: "The card of a view of the subscription but the core's own." },
  { name: "screen-grid", summary: "The blocks of another screen arranged by a theme." },
  { name: "screen-cell", summary: "A cell of such a screen." },
  { name: "effect-fall-layer", summary: "A layer of falling shapes." },
  { name: "bg-figures", summary: "The glass figures behind the screens." },
];
