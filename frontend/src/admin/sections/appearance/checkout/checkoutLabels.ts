/**
 * Every visible name of the checkout builder, read through literal `at(...)`
 * calls so the admin locale guard can check each key in both base locales.
 */
import type {
  CheckoutAlign,
  CheckoutBackdrop,
  CheckoutBlock,
  CheckoutBlockType,
  CheckoutBlockView,
  CheckoutCorners,
  CheckoutCurrentTariff,
  CheckoutDensity,
  CheckoutDesktopWindow,
  CheckoutEdges,
  CheckoutFlow,
  CheckoutHaptics,
  CheckoutLead,
  CheckoutMotion,
  CheckoutPalette,
  CheckoutPictureName,
  CheckoutPreselect,
  CheckoutScenario,
  CheckoutTextSize,
  CheckoutSwitcher,
  CheckoutTiles,
  CheckoutTitleFont,
  CheckoutWindow,
  LocalizedText,
} from "$lib/checkout/layout";
import type { GlassName } from "$lib/checkout/glass";
import { builtinGlassName, builtinPictureName } from "$lib/checkout/pictures";
import type { CheckoutPictureGroup } from "$lib/admin/checkoutPictureGroups";
import {
  blockView,
  showsCurrentTariff,
  type OfferedCardFact,
  type TariffPicture,
} from "$lib/admin/checkoutLayoutEditorBlocks";
import { localizedValue } from "$lib/admin/checkoutLayoutEditor";
import type { UnseenReason } from "$lib/admin/checkoutOrder";
import type { CheckoutEditorTab } from "$lib/admin/checkoutScreens";
import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
import type { CheckoutStepId } from "$lib/checkout/resolve";
import type { Translate } from "$lib/webapp/types";

export type Option<T extends string = string> = { value: T; label: string; hint?: string };
/** A tariff of the shop as the editor lists it. */
export type TariffRow = {
  key: string;
  /** Former keys: a look set before a rename is still stored under one of them. */
  legacyKeys: string[];
  name: string;
  meta: string;
  /** Hidden from the shop window and sold by its private link. */
  linkOnly: boolean;
};

/** Every view needs a name: one added to the format without it does not compile. */
type ViewLabels = {
  [Type in CheckoutBlockType]: Record<Exclude<CheckoutBlockView<Type>, "hidden">, string>;
};

export function checkoutLabels(at: Translate) {
  const windows: Record<CheckoutWindow, string> = {
    sheet: at("checkout_layout_window_sheet"),
    center: at("checkout_layout_window_center"),
    page: at("checkout_layout_window_page"),
  };
  const desktopWindows: Record<CheckoutDesktopWindow, string> = {
    sheet: at("checkout_layout_desktop_sheet"),
    center: at("checkout_layout_desktop_center"),
    page: at("checkout_layout_desktop_page"),
    wide: at("checkout_layout_window_wide"),
    split: at("checkout_layout_window_split"),
  };
  const backdrops: Record<CheckoutBackdrop, string> = {
    none: at("checkout_layout_backdrop_none"),
    tariff: at("checkout_layout_backdrop_light"),
    picture: at("checkout_layout_backdrop_picture"),
    object: at("checkout_layout_backdrop_object"),
  };
  // The pictures of the set are told by what is drawn on them.
  const setPictures: Record<CheckoutPictureName | GlassName, string> = {
    sphere: at("checkout_layout_set_sphere"),
    wave: at("checkout_layout_set_wave"),
    ribbon: at("checkout_layout_set_ribbon"),
    horizon: at("checkout_layout_set_horizon"),
    eclipse: at("checkout_layout_set_eclipse"),
    sun: at("checkout_layout_set_sun"),
    swirl: at("checkout_layout_set_swirl"),
    petals: at("checkout_layout_set_petals"),
    smoke: at("checkout_layout_set_smoke"),
    fold: at("checkout_layout_set_fold"),
    orbits: at("checkout_layout_set_orbits"),
    blocks: at("checkout_layout_set_blocks"),
    shield: at("checkout_layout_set_shield"),
    lock: at("checkout_layout_set_lock"),
    key: at("checkout_layout_set_key"),
    eye: at("checkout_layout_set_eye"),
    mask: at("checkout_layout_set_mask"),
    tunnel: at("checkout_layout_set_tunnel"),
    globe: at("checkout_layout_set_globe"),
    pin: at("checkout_layout_set_pin"),
    plane: at("checkout_layout_set_plane"),
    infinity: at("checkout_layout_set_infinity"),
    power: at("checkout_layout_set_power"),
    check: at("checkout_layout_set_check"),
    signal1: at("checkout_layout_set_signal1"),
    signal2: at("checkout_layout_set_signal2"),
    signal3: at("checkout_layout_set_signal3"),
    signal: at("checkout_layout_set_signal"),
    bars1: at("checkout_layout_set_bars1"),
    bars2: at("checkout_layout_set_bars2"),
    bars3: at("checkout_layout_set_bars3"),
    bars4: at("checkout_layout_set_bars4"),
    bars: at("checkout_layout_set_bars"),
    cloud: at("checkout_layout_set_cloud"),
    server: at("checkout_layout_set_server"),
    nodes: at("checkout_layout_set_nodes"),
    chip: at("checkout_layout_set_chip"),
    arrows: at("checkout_layout_set_arrows"),
    router: at("checkout_layout_set_router"),
    hex: at("checkout_layout_set_hex"),
    atom: at("checkout_layout_set_atom"),
    planet: at("checkout_layout_set_planet"),
    crystal: at("checkout_layout_set_crystal"),
    bolt: at("checkout_layout_set_bolt"),
    spark: at("checkout_layout_set_spark"),
    crown: at("checkout_layout_set_crown"),
    rocket: at("checkout_layout_set_rocket"),
    star: at("checkout_layout_set_star"),
    flame: at("checkout_layout_set_flame"),
    hourglass: at("checkout_layout_set_hourglass"),
    people: at("checkout_layout_set_people"),
    gamepad: at("checkout_layout_set_gamepad"),
    play: at("checkout_layout_set_play"),
    music: at("checkout_layout_set_music"),
    heart: at("checkout_layout_set_heart"),
    home: at("checkout_layout_set_home"),
    cup: at("checkout_layout_set_cup"),
    leaf: at("checkout_layout_set_leaf"),
    cube: at("checkout_layout_set_cube"),
    prism: at("checkout_layout_set_prism"),
    ring: at("checkout_layout_set_ring"),
    phones: at("checkout_layout_set_phones"),
    coin: at("checkout_layout_set_coin"),
    gift: at("checkout_layout_set_gift"),
  };
  const pictureGroups: Record<CheckoutPictureGroup, string> = {
    protection: at("checkout_layout_set_group_protection"),
    network: at("checkout_layout_set_group_network"),
    plan: at("checkout_layout_set_group_plan"),
    objects: at("checkout_layout_set_group_objects"),
    pictures: at("checkout_layout_set_group_pictures"),
  };
  const corners: Record<CheckoutCorners, string> = {
    theme: at("checkout_layout_corners_theme"),
    square: at("checkout_layout_corners_square"),
  };
  const edges: Record<CheckoutEdges, string> = {
    cards: at("checkout_layout_edges_cards"),
    lines: at("checkout_layout_edges_lines"),
  };
  const palettes: Record<CheckoutPalette, string> = {
    theme: at("checkout_layout_palette_theme"),
    paper: at("checkout_layout_palette_paper"),
    studio: at("checkout_layout_palette_studio"),
  };
  const leads: Record<CheckoutLead, string> = {
    print: at("checkout_layout_lead_print"),
    plate: at("checkout_layout_lead_plate"),
  };
  const switchers: Record<CheckoutSwitcher | "strip", string> = {
    strip: at("checkout_layout_switcher_strip"),
    neighbours: at("checkout_layout_switcher_neighbours"),
    names: at("checkout_layout_switcher_names"),
  };
  const tiles: Record<CheckoutTiles, string> = {
    plain: at("checkout_layout_tiles_plain"),
    glass: at("checkout_layout_tiles_glass"),
  };
  const titleFonts: Record<CheckoutTitleFont, string> = {
    theme: at("checkout_layout_title_font_theme"),
    serif: at("checkout_layout_title_font_serif"),
    grotesque: at("checkout_layout_title_font_grotesque"),
  };
  const flows: Record<CheckoutFlow, string> = {
    single: at("checkout_layout_flow_single"),
    steps: at("checkout_layout_flow_steps"),
  };
  const blocks: Record<CheckoutBlockType, string> = {
    header: at("checkout_layout_block_header"),
    description: at("checkout_layout_block_description"),
    text: at("checkout_layout_block_text"),
    tariffs: at("checkout_layout_block_tariffs"),
    limits: at("checkout_layout_block_limits"),
    periods: at("checkout_layout_block_periods"),
    compare: at("checkout_layout_block_compare"),
    strategy: at("checkout_layout_block_strategy"),
    addons: at("checkout_layout_block_addons"),
    amount: at("checkout_layout_block_amount"),
    delivery: at("checkout_layout_block_delivery"),
    promo: at("checkout_layout_block_promo"),
    balance: at("checkout_layout_block_balance"),
    methods: at("checkout_layout_block_methods"),
    summary: at("checkout_layout_block_summary"),
    divider: at("checkout_layout_block_divider"),
  };
  const tariffPictures = {
    auto: at("checkout_layout_picture_auto"),
    none: at("checkout_layout_picture_letter"),
    own: at("checkout_layout_picture_own"),
  };
  // View names per block; the same word can mean a different thing in two blocks.
  const views: ViewLabels = {
    header: {
      bar: at("checkout_layout_view_header_bar"),
      hero: at("checkout_layout_view_header_hero"),
      center: at("checkout_layout_view_header_center"),
      caption: at("checkout_layout_view_header_caption"),
    },
    description: {
      plain: at("checkout_layout_view_text_plain"),
      card: at("checkout_layout_view_text_card"),
    },
    text: {
      plain: at("checkout_layout_view_text_plain"),
      card: at("checkout_layout_view_text_card"),
    },
    tariffs: {
      carousel: at("checkout_layout_tariffs_carousel"),
      grid: at("checkout_layout_tariffs_grid"),
      list: at("checkout_layout_tariffs_list"),
      tabs: at("checkout_layout_tariffs_tabs"),
      pair: at("checkout_layout_tariffs_pair"),
      poster: at("checkout_layout_tariffs_poster"),
    },
    limits: {
      list: at("checkout_layout_view_limits_list"),
      inline: at("checkout_layout_view_limits_inline"),
    },
    periods: {
      tiles: at("checkout_layout_view_periods_tiles"),
      list: at("checkout_layout_view_periods_list"),
      switch: at("checkout_layout_view_periods_switch"),
      cards: at("checkout_layout_view_periods_cards"),
      row: at("checkout_layout_view_periods_row"),
      featured: at("checkout_layout_view_periods_featured"),
      strip: at("checkout_layout_view_strip"),
    },
    compare: {
      table: at("checkout_layout_view_compare_table"),
      inline: at("checkout_layout_view_compare_inline"),
      changes: at("checkout_layout_view_compare_changes"),
    },
    strategy: {
      cards: at("checkout_layout_view_strategy_cards"),
      list: at("checkout_layout_view_strategy_list"),
      tiles: at("checkout_layout_view_strategy_tiles"),
      strip: at("checkout_layout_view_strip"),
    },
    addons: {
      sliders: at("checkout_layout_view_addons_sliders"),
      stepper: at("checkout_layout_view_addons_stepper"),
      cards: at("checkout_layout_view_addons_cards"),
      strip: at("checkout_layout_view_strip"),
    },
    amount: {
      field: at("checkout_layout_view_amount_field"),
      hero: at("checkout_layout_view_amount_hero"),
      strip: at("checkout_layout_view_strip"),
    },
    delivery: {
      row: at("checkout_layout_view_delivery_row"),
      tiles: at("checkout_layout_view_delivery_tiles"),
      strip: at("checkout_layout_view_strip"),
    },
    promo: {
      field: at("checkout_layout_view_promo_field"),
      row: at("checkout_layout_view_promo_row"),
    },
    balance: {
      checkbox: at("checkout_layout_view_balance_checkbox"),
      switch: at("checkout_layout_view_balance_switch"),
    },
    methods: {
      select: at("checkout_layout_view_methods_select"),
      row: at("checkout_layout_view_methods_row"),
      list: at("checkout_layout_view_methods_list"),
      grid: at("checkout_layout_view_methods_grid"),
      tiles: at("checkout_layout_view_methods_tiles"),
      strip: at("checkout_layout_view_strip"),
    },
    summary: {
      inline: at("checkout_layout_view_summary_inline"),
      sticky: at("checkout_layout_view_summary_sticky"),
      bar: at("checkout_layout_view_summary_bar"),
    },
    divider: {
      line: at("checkout_layout_view_divider_line"),
      space: at("checkout_layout_view_divider_space"),
    },
  };
  // `label` heads the screen, `short` is its name in lists.
  const scenarios: Record<CheckoutScenario, { label: string; short: string }> = {
    first_purchase: {
      label: at("checkout_layout_scenario_first_purchase"),
      short: at("checkout_layout_scenario_first_purchase"),
    },
    renewal: {
      label: at("checkout_layout_scenario_renewal"),
      short: at("checkout_layout_scenario_renewal"),
    },
    tariff_change: {
      label: at("checkout_layout_scenario_tariff_change"),
      short: at("checkout_layout_scenario_tariff_change"),
    },
    addon: {
      label: at("checkout_layout_scenario_addon"),
      short: at("checkout_layout_scenario_addon_short"),
    },
    balance_topup: {
      label: at("checkout_layout_scenario_balance_topup"),
      short: at("checkout_layout_scenario_balance_topup_short"),
    },
    gift: {
      label: at("checkout_layout_scenario_gift"),
      short: at("checkout_layout_scenario_gift"),
    },
  };
  // Scales go from the least to the most: a slider draws them in this order.
  const motions: Record<CheckoutMotion, string> = {
    none: at("checkout_layout_motion_none"),
    subtle: at("checkout_layout_motion_subtle"),
    smooth: at("checkout_layout_motion_smooth"),
  };
  const densities: Record<CheckoutDensity, string> = {
    compact: at("checkout_layout_density_compact"),
    regular: at("checkout_layout_density_regular"),
    relaxed: at("checkout_layout_density_relaxed"),
  };
  const haptics: Record<CheckoutHaptics, string> = {
    off: at("checkout_layout_haptics_off"),
    light: at("checkout_layout_haptics_light"),
    medium: at("checkout_layout_haptics_medium"),
    heavy: at("checkout_layout_haptics_heavy"),
  };
  const tabs: Record<CheckoutEditorTab, string> = {
    window: at("checkout_layout_tab_window"),
    order: at("checkout_layout_tab_order"),
    look: at("checkout_layout_tab_look"),
    behave: at("checkout_layout_tab_behave"),
  };
  const steps: Record<CheckoutStepId, string> = {
    tariff: at("checkout_layout_step_tariff"),
    period: at("checkout_layout_step_period"),
    payment: at("checkout_layout_step_payment"),
  };
  const unseen: Record<UnseenReason, string> = {
    description: at("checkout_layout_unseen_description"),
    limits_in_current: at("checkout_layout_unseen_limits"),
    no_text: at("checkout_layout_unseen_text"),
    tariff_sold: at("checkout_layout_unseen_tariff_sold"),
    one_tariff: at("checkout_layout_unseen_one_tariff"),
  };
  const preselects: Record<CheckoutPreselect, string> = {
    last_paid: at("checkout_layout_preselect_last_paid"),
    shortest: at("checkout_layout_preselect_shortest"),
    best_per_month: at("checkout_layout_preselect_best_per_month"),
    longest: at("checkout_layout_preselect_longest"),
  };
  const textSizes: Record<CheckoutTextSize, string> = {
    s: at("checkout_layout_size_s"),
    m: at("checkout_layout_size_m"),
    l: at("checkout_layout_size_l"),
    xl: at("checkout_layout_size_xl"),
  };
  const aligns: Record<CheckoutAlign, string> = {
    start: at("checkout_layout_align_start"),
    center: at("checkout_layout_align_center"),
  };
  const pictures: Record<TariffPicture, string> = {
    none: at("checkout_layout_picture_none"),
    inside: at("checkout_layout_picture_inside"),
    over: at("checkout_layout_picture_over"),
  };
  const facts: Record<OfferedCardFact, string> = {
    image: at("checkout_layout_fact_image"),
    description: at("checkout_layout_fact_description"),
    traffic: at("checkout_layout_fact_traffic"),
    devices: at("checkout_layout_fact_devices"),
    premium: at("checkout_layout_fact_premium"),
    from_price: at("checkout_layout_fact_from_price"),
    label: at("checkout_layout_fact_label"),
    corner: at("checkout_layout_fact_corner"),
  };
  const currentTariffs: Record<CheckoutCurrentTariff, string> = {
    none: at("checkout_layout_current_tariff_none"),
    row: at("checkout_layout_current_tariff_row"),
    card: at("checkout_layout_current_tariff_card"),
    poster: at("checkout_layout_current_tariff_poster"),
  };
  const builtins: Record<string, { name: string; description: string }> = {
    classic: {
      name: at("checkout_layout_name_classic"),
      description: at("checkout_layout_desc_classic"),
    },
    steps: {
      name: at("checkout_layout_name_steps"),
      description: at("checkout_layout_desc_steps"),
    },
    compact: {
      name: at("checkout_layout_name_compact"),
      description: at("checkout_layout_desc_compact"),
    },
    showcase: {
      name: at("checkout_layout_name_showcase"),
      description: at("checkout_layout_desc_showcase"),
    },
    poster: {
      name: at("checkout_layout_name_poster"),
      description: at("checkout_layout_desc_poster"),
    },
    prism: {
      name: at("checkout_layout_name_prism"),
      description: at("checkout_layout_desc_prism"),
    },
  };
  return {
    windows,
    desktopWindows,
    backdrops,
    setPictures,
    pictureGroups,
    corners,
    edges,
    palettes,
    leads,
    switchers,
    tiles,
    titleFonts,
    flows,
    blocks,
    views,
    scenarios,
    motions,
    densities,
    haptics,
    tabs,
    steps,
    stepAddons: at("checkout_layout_step_addons"),
    unseen,
    preselects,
    textSizes,
    aligns,
    pictures,
    facts,
    currentTariffs,
    tariffPictures,
    uploadedPictures: at("checkout_layout_uploaded"),
    uploadedPicture: (number: number) => at("checkout_layout_uploaded_named", { number }),
    deleteUploaded: (name: string) => at("checkout_layout_delete_named", { name }),
    builtins,
    packageList: at("checkout_layout_view_addons_packages"),
  };
}

export type CheckoutLabels = ReturnType<typeof checkoutLabels>;

export function options<T extends string>(labels: Record<T, string>): Option<T>[] {
  return (Object.keys(labels) as T[]).map((value) => ({ value, label: labels[value] }));
}

/** A block view's name on a screen: an add-on purchase lists packages where others have sliders. */
export function blockViewLabel(
  labels: CheckoutLabels,
  type: CheckoutBlockType,
  view: string,
  screen: CheckoutScenario
): string {
  if (screen === "addon" && type === "addons" && view === "sliders") return labels.packageList;
  return (labels.views[type] as Record<string, string>)[view];
}

/** What a block looks like now, in a word or two: a renewal shows the customer's own tariff. */
export function blockSummary(
  labels: CheckoutLabels,
  block: CheckoutBlock,
  screen: CheckoutScenario,
  language: string
): string {
  // Several own texts are told apart by their words.
  if (block.type === "text") {
    const words = localizedValue(block.text, language) || Object.values(block.text || {})[0] || "";
    if (words.trim()) return `«${words.trim().replace(/\s+/g, " ").slice(0, 60)}»`;
  }
  if (showsCurrentTariff(block, screen)) return labels.currentTariffs[block.current || "none"];
  return blockViewLabel(labels, block.type, blockView(block, screen), screen);
}

/** A template's name in the admin's language: built-ins by key, copies by their own name. */
export function layoutName(
  labels: CheckoutLabels,
  key: string,
  name: LocalizedText | string | undefined,
  language: string
): string {
  if (labels.builtins[key]) return labels.builtins[key].name;
  if (typeof name === "string") return name || key;
  return name?.[language] || name?.en || name?.ru || Object.values(name || {})[0] || key;
}

/** Where the picture of a tariff comes from, in a word or two. */
export function tariffPictureLabel(labels: CheckoutLabels, look: TariffLook): string {
  if (!look.picture) return labels.tariffPictures.none;
  if (!look.chosen) return labels.tariffPictures.auto;
  const name = builtinPictureName(look.picture) || builtinGlassName(look.picture);
  return name ? labels.setPictures[name] : labels.tariffPictures.own;
}
