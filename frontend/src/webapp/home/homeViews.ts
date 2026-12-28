/**
 * The views of the home screen's subscription that have a style sheet of their own
 * (theme setting `home_view`): all but the core's card. Their code is a chunk of its own,
 * loaded only by the shops whose theme chose the view, like the sheet. «Compact» is one of
 * them for a theme that arranges the blocks; the shop's «Compact home» keeps the core's.
 */
import type { Component, Snippet } from "svelte";
import type { HomeCare } from "$lib/webapp/homeCare";
import type { HomeView } from "$lib/webapp/homeView.svelte";
import type { BalanceView, VoidAction } from "$lib/webapp/types.js";
import { HOME_VIEW_STYLE_SHEETS } from "$lib/theme/looks.js";

export type HomeSheetView = (typeof HOME_VIEW_STYLE_SHEETS)[number];

/** What the screen knows and a view says (`views/homeSays.ts`). */
export type HomeViewData = {
  home: HomeView;
  care: HomeCare;
  balance: BalanceView;
  currentTariffName: string;
  devicesData: Record<string, unknown> | null | undefined;
  /** The blocks on the screen with the subscription: what they say is not said twice. */
  beside: ReadonlySet<string>;
  /** The keys of the store's tariffs: a tariff's place gives its picture. */
  tariffOrder: readonly string[];
  language: string;
};

export type HomeViewProps = HomeViewData & {
  /** The one action of the card; `slim`: in a narrow card its icon alone. */
  action: Snippet<[slim?: boolean]>;
  /** The switch of auto-renewal, a line of the card; draws nothing where there is none. */
  renew: Snippet;
  /** The blocks touch each other: nothing may stand out of the card. */
  joined: boolean;
  openBalanceTopup: VoidAction;
};

type Loaded = Promise<{ default: Component<HomeViewProps> }>;
const LOADERS: Record<HomeSheetView, () => Loaded> = {
  line: () => import("./views/HomeLineView.svelte"),
  ticket: () => import("./views/HomeTicketView.svelte"),
  ring: () => import("./views/HomeRingView.svelte"),
  plate: () => import("./views/HomePlateView.svelte"),
  stage: () => import("./views/HomeStageView.svelte"),
  poster: () => import("./views/HomePosterView.svelte"),
  scale: () => import("./views/HomeScaleView.svelte"),
  compact: () => import("./views/HomeCompactView.svelte"),
};
const loading = new Map<HomeSheetView, Promise<Component<HomeViewProps>>>();

export function isSheetView(view: string): view is HomeSheetView {
  return (HOME_VIEW_STYLE_SHEETS as readonly string[]).includes(view);
}

/** The view's component; asked for early (with the first frame), it is there by the home screen. */
export function loadHomeView(view: HomeSheetView): Promise<Component<HomeViewProps>> {
  let found = loading.get(view);
  if (!found) {
    found = LOADERS[view]().then((module) => module.default);
    // A failed load is asked for again next time.
    found.catch(() => loading.delete(view));
    loading.set(view, found);
  }
  return found;
}
