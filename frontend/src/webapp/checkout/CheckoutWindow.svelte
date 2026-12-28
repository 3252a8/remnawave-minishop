<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import { cubicOut } from "svelte/easing";
  import { prefersReducedMotion } from "svelte/motion";
  import { MediaQuery } from "svelte/reactivity";
  import { fly } from "svelte/transition";
  import { ArrowRight, X } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import {
    checkoutWindowSteps,
    isPinnedSummary,
    localizedText,
    rollsValues,
    type CheckoutDevice,
    type CheckoutStepId,
    type ResolvedCheckout,
    type ResolvedCheckoutBlock,
  } from "$lib/checkout/resolve.js";
  import type { TariffCardFact } from "$lib/checkout/layout.js";
  import {
    isBuiltinPicture,
    pictureAccent,
    pictureView,
    type CheckoutTone,
  } from "$lib/appearance/art/pictures.js";
  import { createCheckoutHaptics, provideCheckoutHaptics } from "$lib/appearance/haptics.js";
  import type { TariffLimitFact } from "$lib/webapp/tariffs.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { termRingLevel, type CheckoutTerm } from "$lib/checkout/endDate.js";
  import { unitPluralBucket } from "$lib/webapp/plurals.js";
  import {
    accentInk,
    accentTone,
    tariffFactLine,
    visibleAccent,
    withChosenLimits,
    type CheckoutTariffOption,
  } from "./checkoutTariffs.js";
  import { colouredTariffs, paletteAccent, shownOnCards } from "./checkoutAccent.js";
  import { checkoutCardAttributes } from "./checkoutCard.js";
  import { checkoutColumns, PAYMENT_BLOCKS, splitColumns } from "./checkoutColumns.js";
  import { checkoutFocus, focusedBlock } from "./checkoutFocus.js";
  import { picturedTariffs, tariffPicture, twoDigits } from "./checkoutPictures.js";
  import { glideBlocks } from "./blockGlide.js";
  import { createCheckoutTone } from "../parts/checkoutTone.svelte.js";
  import { measurePictureRoom } from "./pictureRoom.js";
  import { hintOnce } from "./hintOnce.js";
  import { moreBelow } from "./moreBelow.js";
  import { orderAir } from "./orderAir.js";
  import { measureTextZoom } from "./textZoom.js";
  import { createPosterPager } from "../parts/posterPager.svelte.js";
  import { provideCheckoutFrame, type CheckoutFrame } from "../parts/checkoutFrame.js";
  import CheckoutBackdrop from "./blocks/CheckoutBackdrop.svelte";
  import CheckoutCurrentTariff from "./blocks/CheckoutCurrentTariff.svelte";
  import CheckoutHeaderBlock from "./blocks/CheckoutHeaderBlock.svelte";
  import CheckoutLead from "../parts/CheckoutLead.svelte";
  import CheckoutLimitsBlock from "./blocks/CheckoutLimitsBlock.svelte";
  import CheckoutScene from "../parts/CheckoutScene.svelte";
  import CheckoutStage from "../parts/CheckoutStage.svelte";
  import CheckoutTariffPoster from "./blocks/CheckoutTariffPoster.svelte";
  import CheckoutTariffChoice from "./blocks/CheckoutTariffChoice.svelte";
  import CheckoutTextBlock from "./blocks/CheckoutTextBlock.svelte";

  type BlockSnippet = Snippet<[ResolvedCheckoutBlock]>;

  let {
    resolved,
    device,
    open = false,
    contained = false,
    onclose,
    t,
    lang = "ru",
    title,
    subtitle = "",
    note = "",
    notice = "",
    tariffs = [],
    tariffOrder = [],
    previousTariff = null,
    posterNote = "",
    tariffChoice = false,
    selectedTariffKey = "",
    onSelectTariff = () => {},
    limitFacts = [],
    limitsTitle = "",
    periodCount = 0,
    packages = false,
    hasAddons = false,
    periods,
    periodsExtra,
    addons,
    aboveAddons,
    aboveAmount,
    payment,
    tariffPair,
    top,
    recap = null,
    barTitle = "",
    barDetail = "",
    barPrice = false,
    blockTypes = null,
    tariffName = "",
    validUntil = "",
    currentUntil = "",
    currentTerm,
    about = "",
    currency = "",
    class: className = "",
  }: {
    resolved: ResolvedCheckout;
    device: CheckoutDevice;
    open?: boolean;
    contained?: boolean;
    onclose: () => void;
    t: Translate;
    lang?: string;
    title: string;
    subtitle?: string;
    /** The store's subscription description, where the template has a block for it. */
    note?: string;
    /** A message to this customer (their partner code is used up); every template shows it. */
    notice?: string;
    tariffs?: CheckoutTariffOption[];
    /** Keys of the store's tariffs in its order: a tariff keeps its picture on every screen. */
    tariffOrder?: readonly string[];
    /** A tariff change: the tariff that is being left. */
    previousTariff?: CheckoutTariffOption | null;
    /** Posters: the line under every name instead of the tariff's description. */
    posterNote?: string;
    /** The customer may pick another tariff here (more than one, and not a renewal). */
    tariffChoice?: boolean;
    selectedTariffKey?: string;
    onSelectTariff?: (key: string) => void;
    limitFacts?: TariffLimitFact[];
    limitsTitle?: string;
    periodCount?: number;
    /** The "periods" are gigabyte packages of a traffic tariff. */
    packages?: boolean;
    hasAddons?: boolean;
    periods?: BlockSnippet;
    /**
     * A paid choice that belongs to the period (renewing extra devices). It is
     * drawn with the periods on whichever step they end up.
     */
    periodsExtra?: Snippet;
    addons?: BlockSnippet;
    /** Drawn above the add-ons, outside the card they may share with other rows. */
    aboveAddons?: Snippet;
    /** The sum of a top-up in poster print, over the block that chooses it. */
    aboveAmount?: Snippet;
    /** The blocks of the host window: payment parts, compare, strategy, amount and delivery. */
    payment?: Snippet<[ResolvedCheckoutBlock, CheckoutFrame]>;
    /** A tariff change draws its two cards itself (the `pair` view of the tariffs). */
    tariffPair?: Snippet<[ResolvedCheckoutBlock, CheckoutTone]>;
    /**
     * A piece of a screen that is not a block keeps a fixed place above every
     * block (on every step), so the owner's block order is the order of
     * everything else: a pending payment of a purchase, or what an add-on
     * purchase and a tariff change say instead of their blocks while the options
     * load or when there are none.
     */
    top?: Snippet;
    /** Steps: what is being paid for, shown on the payment step. */
    recap?: { title: string; detail: string; price: string } | null;
    /**
     * What is bought, as the `bar` summary says it left of the button and a wide
     * window above the payment, whatever its summary; by default as `recap` does.
     */
    barTitle?: string;
    barDetail?: string;
    /** The pay button has no price yet (the e-mail is not confirmed): the bar names it. */
    barPrice?: boolean;
    /** Block types this window can draw; others are left out (no empty gaps). */
    blockTypes?: readonly string[] | null;
    /** Subtitle parts: the selected tariff, the end of the chosen period, the current end. */
    tariffName?: string;
    validUntil?: string;
    currentUntil?: string;
    /**
     * A renewal of the customer's own tariff: its term now and after paying, or
     * null when it has no dates. Missing when that tariff is no longer sold.
     */
    currentTerm?: CheckoutTerm | null;
    /** What an add-on purchase sells: the object on a stage stands for it. */
    about?: "devices" | "traffic" | "";
    /** The currency of a top-up, for the sign on a coin. */
    currency?: string;
    class?: string;
  } = $props();

  // Every setting comes from this screen's own resolved settings:
  // `resolved.layout` holds the first purchase screen, and another screen may
  // differ in any.
  // The server appends its notice to the description; here each has its own
  // place, and the notice shows even in a template without the description.
  const description = $derived(
    (notice && note.endsWith(notice) ? note.slice(0, -notice.length) : note).trim()
  );
  // Two columns need a wide screen: a smaller one gets the centred window, also
  // while the browser is being resized. A preview emulates its own screen.
  const roomForColumns = new MediaQuery("min-width: 1024px", false);
  const hasColumns = $derived(contained || roomForColumns.current);
  // Over a picture a computer always has the split window: one half is the
  // picture's, the order keeps the other, and no words are lost in the colours.
  // Two columns are drawn that way, and a full screen fills itself with it.
  const stage = $derived(resolved.backdrop === "object");
  const pictured = $derived(stage || resolved.backdrop === "picture");
  const splitScreen = $derived(
    pictured && device === "desktop" && resolved.window.desktop === "page" && hasColumns
  );
  const windowKind = $derived.by(() => {
    const kind = resolved.window[device];
    if (splitScreen) return "split";
    if (kind !== "wide" && kind !== "split") return kind;
    if (!hasColumns) return "center";
    return pictured ? "split" : kind;
  });
  const split = $derived(windowKind === "split");
  // Both have a column for the order: its total and button are the same there.
  const wide = $derived(windowKind === "wide" || split);
  // Both fill the screen, so they have a way back instead of a cross.
  const fullScreen = $derived(windowKind === "wide" || windowKind === "page");
  const frame: CheckoutFrame = {
    inWindow: true,
    get wide() {
      return wide;
    },
    get density() {
      return resolved.density;
    },
    get pictured() {
      return pictured;
    },
    get priceApart() {
      return resolved.surface.edges === "lines";
    },
    get totalUntil() {
      return split ? validUntil : "";
    },
    get plate() {
      return resolved.surface.lead === "plate";
    },
    get glass() {
      return resolved.surface.tiles === "glass";
    },
  };
  provideCheckoutFrame(frame);
  const motion = $derived(resolved.motion);
  const header = $derived(resolved.blocks.find((block) => block.type === "header"));
  const order = $derived(tariffOrder.length ? tariffOrder : tariffs.map((tariff) => tariff.key));
  const tone = createCheckoutTone();
  // With add-ons chosen, the card of the selected tariff shows its new limits.
  const cards = $derived(
    withChosenLimits(
      picturedTariffs(tariffs, order, resolved).map((tariff) => ({
        ...tariff,
        accent: visibleAccent(tariff.accent, tone.value),
      })),
      selectedTariffKey,
      limitFacts
    )
  );
  const activeTariff = $derived(cards.find((tariff) => tariff.key === selectedTariffKey));
  /** The same in the colours of this window: posters keep their own for the objects. */
  const coloured = $derived(colouredTariffs(cards, resolved, tone.value));
  const activeColoured = $derived(coloured.find((tariff) => tariff.key === selectedTariffKey));
  /** A renewal shows the customer's tariff itself, unless another one must be chosen. */
  const currentView = $derived.by(() => {
    if (resolved.scenario !== "renewal" || currentTerm === undefined || tariffChoice) return null;
    if (!activeTariff) return null;
    const view = resolved.blocks.find((block) => block.type === "tariffs")?.current;
    return view && view !== "none" ? view : null;
  });
  const body = $derived(
    resolved.blocks.filter(
      (block) =>
        block.type !== "header" &&
        (!blockTypes || blockTypes.includes(block.type)) &&
        !(block.type === "description" && !description) &&
        !(block.type === "text" && !localizedText(block.text, lang)) &&
        !(block.type === "periods" && !periods) &&
        !(block.type === "addons" && !addons) &&
        !(
          block.type === "limits" &&
          (block.view === "hidden" || !limitFacts.length || Boolean(currentView))
        )
    )
  );
  // Posters name the tariff even when there is nothing to choose: the picture needs words.
  const tariffsView = $derived(resolved.blocks.find((block) => block.type === "tariffs")?.view);
  const posters = $derived(tariffsView === "poster" && !currentView && cards.length > 0);
  const posterCards = $derived(
    tariffChoice ? cards : activeTariff ? [activeTariff] : cards.slice(0, 1)
  );
  const tariffsBlock = $derived(resolved.blocks.find((block) => block.type === "tariffs"));
  const switcher = $derived(
    posters && frame.plate && posterCards.length > 1 ? tariffsBlock?.switcher : undefined
  );
  /**
   * The tariffs have their pictures on the cards themselves. Then the one behind the
   * window would be the same once more, and only its light is left. A single tariff
   * has nothing to choose from: its picture stays behind, and the card goes without.
   */
  const onCards = $derived.by(() => {
    if (!pictured || resolved.picture !== "tariff" || !tariffsBlock) return false;
    if (!tariffShow(tariffsBlock).includes("image")) return false;
    if (currentView) return currentView !== "poster";
    if (tariffsBlock.view === "pair") return Boolean(tariffPair && activeTariff);
    return ["carousel", "grid", "list"].includes(tariffsBlock.view) && cards.length > 1;
  });
  /** One picture for the whole screen, or one for every poster. */
  const pictures = $derived.by(() => {
    if (resolved.picture !== "tariff") return [{ key: "screen", picture: resolved.picture }];
    // Which tariff a change leads to is known with its options: until then, and
    // when there are none, a picture would be of some other tariff.
    if (!activeTariff && resolved.scenario === "tariff_change") return [];
    const shown = posters ? posterCards : [activeTariff || null];
    return shown.map((tariff) => ({
      key: tariff?.key || "screen",
      picture: tariffPicture(tariff, order, stage),
      accent: tariff?.accent,
    }));
  });
  const posterIndex = $derived(
    Math.max(
      0,
      posterCards.findIndex((tariff) => tariff.key === selectedTariffKey)
    )
  );
  const front = $derived(pictures[pictures.length > 1 ? posterIndex : 0]?.picture);
  const frontPicture = $derived(pictureView(front, tone.value));
  // The chosen tariff leads. A thing that stands for the whole screen keeps its own
  // colour: a gold coin in gold light.
  const lead = $derived.by(() => {
    const own = pictured ? pictureAccent(front, tone.value) : "";
    const chosen = activeColoured?.accent || "";
    const found = stage && resolved.picture !== "tariff" ? own || chosen : chosen || own;
    return found || paletteAccent(resolved);
  });
  /** The days a renewal adds, inside the ring they fill. */
  const gain = $derived(
    currentTerm?.days
      ? {
          days: currentTerm.days,
          unit: t(`wa_co_days_word_${unitPluralBucket(currentTerm.days, lang)}`),
        }
      : null
  );
  const pager = createPosterPager({
    count: () => (posters ? posterCards.length : 1),
    index: () => posterIndex,
    select: (index) => selectTariff(posterCards[index]?.key || ""),
    motion: () => motion,
    step: () => (stage && switcher === "neighbours" && pictures.length > 1 ? 0.5 : 1),
  });
  const posterCount = $derived(
    posters && posterCards.length > 1
      ? { index: twoDigits(posterIndex + 1), total: twoDigits(posterCards.length) }
      : null
  );
  /** The tariff's place in the store, the same on every screen. */
  const tariffNumber = $derived.by(() => {
    const place = posterCount ? order.indexOf(posterCards[posterIndex]?.key || "") : -1;
    return place < 0 ? "" : twoDigits(place + 1);
  });
  const tariffCount = $derived(tariffChoice ? tariffs.length : Math.min(tariffs.length, 1));
  // A wide window has room for everything at once.
  const steps = $derived.by(() => {
    if (resolved.flow !== "steps" || wide) return null;
    const own = currentView ? body.find((block) => block.type === "tariffs") : null;
    const choices = { tariffs: tariffCount, periods: periodCount, addons: hasAddons };
    return checkoutWindowSteps(body, own, choices, resolved.skip_single_choice);
  });

  let stepId = $state<CheckoutStepId>("tariff");
  let direction = $state(1);
  const stepIndex = $derived(
    steps
      ? Math.max(
          0,
          steps.findIndex((step) => step.id === stepId)
        )
      : -1
  );
  const currentId = $derived<CheckoutStepId>(steps?.[stepIndex]?.id || "payment");
  const currentBlocks = $derived(steps ? steps[stepIndex]?.blocks || [] : body);
  const lastStep = $derived(!steps || stepIndex >= steps.length - 1);
  const pinned = $derived(body.find(isPinnedSummary));
  const sticky = $derived(lastStep ? pinned : undefined);
  const bar = $derived(pinned?.view === "bar");
  // The bar names the purchase on every step: the payment step needs no recap of its own.
  const recapShown = $derived(
    Boolean(steps && currentId === "payment" && stepIndex > 0 && recap && !bar)
  );
  // A skipped period is named by the recap of the payment step, not twice.
  const periodNamed = $derived(recapShown && periodCount < 2);
  const inline = $derived(
    currentBlocks.filter(
      (block) => block !== sticky && !(block.type === "periods" && periodNamed && !periodsExtra)
    )
  );
  // The subtitle never repeats what a block already shows: with tariff limits
  // on screen a purchase names the tariff; otherwise it says how long the
  // chosen period lasts. A renewal names the tariff and its current end. The bar
  // and the order of a wide window name the tariff, the period and the end date.
  const limitsVisible = $derived(body.some((block) => block.type === "limits"));
  const named = $derived(bar || wide);
  const untilInHeader = $derived(
    resolved.scenario === "first_purchase" && !named && !limitsVisible && Boolean(validUntil)
  );
  const currentEnd = $derived(currentUntil.replace(/\s+\d{1,2}:\d{2}.*$/, ""));
  const caption = $derived(
    resolved.blocks.find((block) => block.type === "header")?.view === "caption"
  );
  const heading = $derived(
    caption && posterCount && resolved.scenario === "first_purchase"
      ? t("wa_co_poster_title")
      : title
  );
  // Large print needs the ground of the window behind it, and the bar of the steps
  // would cross an object: then the picture starts under the header.
  const sceneBelow = $derived(pictured && (!caption || (stage && (steps?.length || 0) > 1)));
  /** The small print of a header stands on the picture's own light; any other is over it. */
  const lightTop = $derived(pictured && !stage && caption ? frontPicture?.edge || "" : "");
  const headerSubtitle = $derived.by(() => {
    // Small print over a poster: the counter says more than a sentence would.
    if (caption && posters && resolved.scenario !== "tariff_change") return "";
    if (currentView || (named && resolved.scenario === "gift")) return "";
    if (resolved.scenario === "renewal" && tariffName) {
      return [tariffName, currentEnd ? t("wa_co_active_until", { date: currentEnd }) : ""]
        .filter(Boolean)
        .join(" · ");
    }
    if (resolved.scenario === "first_purchase") {
      if (named && tariffName) return "";
      if (untilInHeader) return t("wa_co_valid_until_long", { date: validUntil });
      if (limitsVisible && tariffName) return tariffName;
    }
    return subtitle;
  });

  // Row-like blocks next to each other share one card, separated by thin lines.
  const ROW_VIEWS: Record<string, string> = { addons: "stepper", promo: "row", balance: "switch" };
  type BlockRun = { id: string; grouped: boolean; items: ResolvedCheckoutBlock[] };
  function runsOf(blocks: readonly ResolvedCheckoutBlock[]): BlockRun[] {
    const out: BlockRun[] = [];
    for (const item of blocks) {
      const grouped = ROW_VIEWS[item.type] === item.view;
      const last = out[out.length - 1];
      if (grouped && last?.grouped) last.items.push(item);
      else out.push({ id: item.id, grouped, items: [item] });
    }
    return out;
  }
  const runs = $derived(runsOf(inline));
  const columns = $derived(
    split
      ? splitColumns(inline, sticky, {
          glass: frame.glass,
          empty: !pictured && !aboveAmount && !aboveAddons,
        })
      : wide
        ? checkoutColumns(inline, sticky)
        : null
  );
  // The picture keeps its place over the words: the more of them, the less is left of it.
  const leading = $derived(
    inline.some(
      ({ type }) => type === "tariffs" || type === "amount" || (type === "addons" && aboveAddons)
    )
  );
  // The picture goes on behind the words of a poster that stands right under it. Under
  // anything else it ends, and a poster further down has the ground behind it.
  function overPicture(first: ResolvedCheckoutBlock | undefined): boolean {
    if (first?.type === "tariffs")
      return currentView ? currentView === "poster" : posters || first.view === "poster";
    return Boolean(
      first?.type === "amount" ? aboveAmount : first?.type === "addons" && aboveAddons
    );
  }
  const bare = $derived(
    onCards &&
      inline.some((block) => block.type === "tariffs") &&
      (Boolean(currentView) || tariffChoice || !resolved.skip_single_choice)
  );
  const scenes = $derived(bare ? [] : pictures);
  // Neighbours at both edges say where from and where to: the tariff that is left
  // would be one more figure among them. Behind a picture of the whole screen no tariff
  // is seen, and the one that is left would be a stain at its side.
  const before = $derived(
    previousTariff &&
      !bare &&
      resolved.picture === "tariff" &&
      !(switcher === "neighbours" && stage)
      ? tariffPicture(previousTariff, order, stage)
      : ""
  );
  // While the choices load, and when there are none, `top` stands in for the
  // blocks: under the picture, where they will be.
  const waiting = $derived(Boolean(top) && !inline.length);
  // Haptics of this screen for the window and the blocks drawn in it; the
  // editor preview (contained) stays silent.
  const haptics = createCheckoutHaptics(() => (contained ? "off" : resolved.haptics));
  provideCheckoutHaptics(haptics);

  function selectTariff(key: string) {
    if (!key) return;
    if (key !== selectedTariffKey) haptics.selection();
    onSelectTariff(key);
  }

  function next() {
    haptics.impact();
    goTo(stepIndex + 1);
  }

  const boughtDetail = $derived(barDetail || recap?.detail || "");
  // What the bar says: the purchase with its price on the button, and on the
  // steps before payment what is chosen so far.
  const barCopy = $derived.by(() => {
    if (!lastStep && currentId === "tariff" && activeTariff) {
      const from = [activeTariff.fromPrice, activeTariff.fromSuffix].filter(Boolean).join(" ");
      return { title: activeTariff.title, detail: from };
    }
    const price = !lastStep || barPrice ? recap?.price : "";
    return {
      title: barTitle || recap?.title || title,
      detail: [price, boughtDetail].filter(Boolean).join(" · "),
    };
  });
  // A wide window has room to say what is inside.
  // A store without tariffs has only the limits of the plan itself.
  const orderFacts = $derived(
    (limitFacts.length && activeTariff ? activeTariff.facts : limitFacts)
      .filter((fact) => fact.known && !fact.unavailable)
      .map((fact) => tariffFactLine(fact, t, lang))
      .join(" · ")
  );
  const orderDetail = $derived(
    validUntil ? t("wa_co_valid_until", { date: validUntil }) : boughtDetail
  );

  // Every opening starts at the first step that has something to choose.
  // A window whose choices arrive later (tariff change options) restarts too
  // when its first step changes.
  let wasOpen = false;
  let firstStep = "";
  $effect(() => {
    const first = steps?.[0]?.id || "";
    if (open && steps?.length && (!wasOpen || first !== firstStep)) stepId = steps[0].id;
    wasOpen = open;
    firstStep = first;
  });

  function goTo(index: number) {
    if (!steps) return;
    const next = steps[Math.max(0, Math.min(steps.length - 1, index))];
    direction = index >= stepIndex ? 1 : -1;
    stepId = next.id;
  }

  // The editor's preview points at a block: its step opens. The owner can still
  // walk on from there, so only a new focus moves the steps.
  const focus = checkoutFocus();
  const focused = $derived.by(() => {
    if (!focus()) return undefined;
    if (steps) {
      return focusedBlock(
        steps.flatMap((step) => step.blocks),
        focus()
      );
    }
    if (!columns) return focusedBlock(body, focus());
    const { choices, order, after } = columns;
    return focusedBlock([...choices, ...order, ...(sticky ? [sticky] : []), ...after], focus());
  });
  $effect(() => {
    void focus()?.stamp;
    untrack(() => {
      const index = steps?.findIndex((step) => focused && step.blocks.includes(focused)) ?? -1;
      if (index >= 0 && index !== stepIndex) goTo(index);
    });
  });

  const stepNames: Record<CheckoutStepId, string> = {
    tariff: "wa_co_step_tariff",
    period: "wa_co_step_period",
    payment: "wa_co_step_payment",
  };
  // An add-on purchase has no period: its middle step chooses the add-ons.
  const stepName = $derived.by(() => {
    if (currentId !== "period") return stepNames[currentId];
    if (resolved.scenario === "addon") return "wa_co_step_addons";
    return packages ? "wa_co_package_label" : stepNames.period;
  });
  // The notice stands right before the first payment block, or the button when it is the only one.
  function firstPayment(list: readonly BlockRun[]): string {
    return list.find((run) => run.items.some((item) => PAYMENT_BLOCKS.has(item.type)))?.id || "";
  }

  function stepIn(node: Element) {
    if (motion === "none" || !steps) return fly(node, { duration: 0 });
    if (prefersReducedMotion.current) return fly(node, { duration: 160, x: 0 });
    return fly(node, {
      duration: motion === "subtle" ? 160 : 240,
      x: (motion === "subtle" ? 10 : 28) * direction,
      easing: cubicOut,
    });
  }

  // Blocks with a label of their own put the owner's caption in its place.
  function hasOwnCaption(item: ResolvedCheckoutBlock): boolean {
    if (item.type === "methods") return item.view !== "grid";
    if (item.type === "addons") return resolved.scenario === "addon";
    if (item.type === "periods") {
      return item.view === "row" || (resolved.skip_single_choice && periodCount === 1);
    }
    return item.type === "strategy" || item.type === "delivery";
  }

  const addonsHeading = $derived(
    t(resolved.scenario === "gift" ? "wa_co_addons_for_gift" : "wa_co_addons_for_tariff")
  );

  function tariffShow(block: ResolvedCheckoutBlock): readonly TariffCardFact[] {
    return shownOnCards(block);
  }

  const back = $derived(
    steps && stepIndex > 0
      ? () => goTo(stepIndex - 1)
      : fullScreen && header?.view !== "caption"
        ? onclose
        : undefined
  );
</script>

{#snippet headerContent()}
  {#if resolved.backdrop === "tariff" || (bare && sceneBelow && !stage)}
    <!-- Cards with the pictures leave only their light, and a header in large print has none. -->
    <CheckoutBackdrop accent={lead} />
  {:else if stage}
    <CheckoutStage
      pictures={scenes}
      {pager}
      {before}
      beside={switcher === "neighbours"}
      floats={resolved.surface.object_motion === "float"}
      tone={tone.value}
      {motion}
      level={termRingLevel(currentTerm || null)}
      {gain}
      {about}
      {currency}
      {lang}
    />
  {:else if pictured}
    <CheckoutScene pictures={scenes} light={bare ? front : ""} {pager} {before} tone={tone.value} />
  {/if}
  <CheckoutHeaderBlock
    view={header?.view || "bar"}
    title={heading}
    subtitle={headerSubtitle}
    {back}
    onclose={fullScreen && !split ? onclose : undefined}
    count={posterCount}
    number={frame.plate ? tariffNumber : ""}
    wideCaption={frame.plate}
    total={posterCount?.index === tariffNumber ? posterCount.total : ""}
    stepIndex={steps ? stepIndex : -1}
    stepCount={steps?.length || 0}
    stepName={steps ? t(stepName) : ""}
    {t}
  />
{/snippet}

{#snippet block(item: ResolvedCheckoutBlock, heading = "")}
  {const caption = $derived(hasOwnCaption(item) ? "" : localizedText(item.label, lang) || heading)}
  <div
    class="checkout-block"
    data-block={item.type}
    data-view={item.view}
    data-focused={focused === item ? "" : undefined}
  >
    {#if caption}<span class="checkout-block-caption">{caption}</span>
    {:else if item.type === "methods" && item.view === "grid"}
      <!-- The button grid has no caption of its own, unlike the other views. -->
      <span class="checkout-block-caption">{t("wa_payment_method")}</span>
    {/if}
    {#if item.type === "tariffs"}
      {#if item.view === "pair" && tariffPair}
        {@render tariffPair(item, tone.value)}
      {:else if posters}
        <CheckoutTariffPoster
          tariffs={posterCards}
          pictures={posterCards.map((tariff) => tariffPicture(tariff, order, stage))}
          selectedKey={selectedTariffKey}
          show={tariffShow(item)}
          {pager}
          figures={Boolean(item.figures)}
          switcher={item.switcher}
          scale={Boolean(item.scale)}
          note={posterNote}
          animateValues={rollsValues(resolved)}
          {lang}
          {t}
          onSelect={selectTariff}
        />
      {:else if item.view === "poster" && !currentView}
        <!-- A store without tariffs sells the plan itself. -->
        <CheckoutLead title={limitsTitle || recap?.title || title} />
      {:else if currentView && activeColoured}
        <CheckoutCurrentTariff
          view={currentView}
          tariff={activeColoured}
          show={tariffShow(item)}
          term={currentTerm || null}
          animateValues={rollsValues(resolved)}
          {lang}
          {t}
        />
      {:else if tariffChoice || !resolved.skip_single_choice}
        <CheckoutTariffChoice
          view={item.view}
          tariffs={coloured}
          selectedKey={selectedTariffKey}
          show={pictured && resolved.picture === "tariff" && cards.length === 1
            ? tariffShow(item).filter((fact) => fact !== "image")
            : tariffShow(item)}
          overflow={Boolean(item.image_overflow)}
          figures={Boolean(item.figures)}
          ribbon={Boolean(item.ribbon) && resolved.scenario === "gift"}
          animateValues={rollsValues(resolved)}
          {motion}
          {lang}
          {t}
          onSelect={selectTariff}
        />
      {/if}
    {:else if item.type === "limits"}
      <CheckoutLimitsBlock
        view={item.view}
        title={limitsTitle}
        facts={limitFacts}
        animateValues={rollsValues(resolved)}
        {t}
      />
    {:else if item.type === "periods"}
      {@render periodsExtra?.()}
      {#if !periodNamed}{@render periods?.(item)}{/if}
    {:else if item.type === "addons"}
      {@render addons?.(item)}
    {:else if item.type === "description"}
      <CheckoutTextBlock type="text" view={item.view} text={description} />
    {:else if item.type === "text" || item.type === "divider"}
      <CheckoutTextBlock type={item.type} view={item.view} text={localizedText(item.text, lang)} />
    {:else}
      {#if item === sticky && bar && !wide}{@render barText()}{/if}
      {@render payment?.(item, frame)}
    {/if}
  </div>
{/snippet}

{#snippet noticeCard()}
  <CheckoutTextBlock type="text" view="card" text={notice} />
{/snippet}

{#snippet blockRuns(list: BlockRun[])}
  {const paymentRun = $derived(firstPayment(list))}
  {#each list as run (run.id)}
    {#if !split && run.items.some((item) => item.type === "addons")}{@render aboveAddons?.()}{/if}
    {#if !split && run.items.some((item) => item.type === "amount")}{@render aboveAmount?.()}{/if}
    {#if notice && run.id === paymentRun}{@render noticeCard()}{/if}
    {#if run.grouped && run.items.length === 1 && run.items[0].type === "addons"}
      <!-- A card of its own needs a name; rows that share a card explain each other. -->
      {@render block(run.items[0], addonsHeading)}
    {:else if run.grouped}
      <div class="co-row-group">
        {#each run.items as item (item.id)}{@render block(item)}{/each}
      </div>
    {:else}
      {@render block(run.items[0])}
    {/if}
  {/each}
{/snippet}

<!-- For a finger only: the buttons under the stage say where they lead. -->
{#snippet besideTaps()}
  {#if stage && switcher === "neighbours" && pictures.length > 1}
    {#if posterIndex > 0}<span class="co-beside-tap" data-turn="-1"></span>{/if}
    {#if posterIndex < posterCards.length - 1}
      <span class="co-beside-tap is-after" data-turn="1"></span>
    {/if}
  {/if}
{/snippet}

{#snippet nextButton()}
  <Button class="wide bottom-action payment-submit-button" onclick={next}>
    {t("wa_next")}
    <ArrowRight size={17} />
  </Button>
{/snippet}

{#snippet barText()}
  <span class="co-bar-copy">
    <!-- "1 month" stays in one piece when the line breaks. -->
    <b>{barCopy.title.replace(/(\d) (?=\p{L})/gu, "$1\u00a0")}</b>
    {#if barCopy.detail}<span>{barCopy.detail}</span>{/if}
  </span>
{/snippet}

{#snippet footer()}
  {#if !lastStep && bar}
    <div class="checkout-block" data-block="summary" data-view="bar">
      {@render barText()}
      {@render nextButton()}
    </div>
  {:else if !lastStep}
    {@render nextButton()}
  {:else if sticky}
    {@render block(sticky)}
  {/if}
{/snippet}

<Dialog
  {open}
  {title}
  closeLabel={t("wa_close")}
  {onclose}
  variant={windowKind === "wide" || splitScreen
    ? "page"
    : windowKind === "split"
      ? "center"
      : windowKind}
  {motion}
  {contained}
  focusOnOpen={!contained}
  animateHeight
  showCloseButton={!fullScreen && !split}
  class={`payment-dialog-card webapp-payment-dialog checkout co-window ${className}`}
  cardAttributes={{
    ...checkoutCardAttributes(resolved, device),
    "data-window": windowKind,
    "data-screen": splitScreen ? "" : undefined,
    "data-flow": wide ? "single" : resolved.flow,
    "data-bar": bar && !wide ? "" : undefined,
    "data-accent": lead ? "tariff" : undefined,
    "data-tone": accentTone(lead),
    "data-pictured": pictured ? "" : undefined,
    "data-scene": sceneBelow ? "below" : undefined,
    "data-bare": bare ? "" : undefined,
    "data-picture-light": lightTop ? "" : undefined,
    "data-picture":
      !pictured || !pictures.length ? undefined : isBuiltinPicture(front) ? "set" : "own",
    "data-header-until": untilInHeader ? "" : undefined,
    style:
      [
        lead && `--co-accent: ${lead}; --co-accent-contrast: ${accentInk(lead) || "inherit"}`,
        lightTop && `--co-picture-light: ${lightTop}`,
      ]
        .filter(Boolean)
        .join("; ") || undefined,
  }}
  {headerContent}
  footer={!wide && (!lastStep || sticky) ? footer : undefined}
>
  <div
    class="co-body payment-dialog-body"
    {@attach tone.follow}
    {@attach switcher === "names" && !contained && pager.motion === "slide"
      ? hintOnce(pager.peek)
      : undefined}
    {@attach measureTextZoom}
    {@attach pictured ? measurePictureRoom(() => motion) : undefined}
    {@attach glideBlocks(() => motion)}
  >
    {#if split && columns}
      <div class="co-choices">
        {#if !bare}
          <div
            class={[
              "co-picture-room",
              { "is-apart": Boolean(columns.choices.length) && !overPicture(columns.choices[0]) },
            ]}
            {@attach pager.swipe}
          >
            {@render besideTaps()}
          </div>
        {/if}
        {@render blockRuns(runsOf(columns.choices))}
        {@render aboveAddons?.()}
        {@render aboveAmount?.()}
      </div>
      <section
        class="co-order"
        aria-label={t("wa_co_your_order")}
        {@attach orderAir}
        {@attach moreBelow}
      >
        <div class="co-order-title">
          <span>{t("wa_co_your_order")}</span>
          <button
            type="button"
            class="co-icon-button co-close"
            aria-label={t("wa_close")}
            onclick={onclose}><X size={18} /></button
          >
        </div>
        {@render top?.()}
        {@render blockRuns(runsOf(columns.order))}
        {#if notice && !firstPayment(runsOf(columns.order))}{@render noticeCard()}{/if}
        {#if sticky}<div class="co-order-pay">{@render block(sticky)}</div>{/if}
      </section>
    {:else if columns}
      <div class="co-choices">
        {@render top?.()}
        {@render blockRuns(runsOf(columns.choices))}
      </div>
      <section class="co-order" aria-label={t("wa_co_order")}>
        <div class="co-order-head">
          <b>{barCopy.title}</b>
          {#if orderFacts}<span>{orderFacts}</span>{/if}
          {#if orderDetail}<span>{orderDetail}</span>{/if}
        </div>
        {@render blockRuns(runsOf(columns.order))}
        {#if notice && !firstPayment(runsOf(columns.order))}{@render noticeCard()}{/if}
        {#if sticky}<div class="co-order-pay">{@render block(sticky)}</div>{/if}
        {@render blockRuns(runsOf(columns.after))}
      </section>
    {:else}
      {#if !(pictured && waiting)}{@render top?.()}{/if}
      {#key currentId}
        <div class="co-step" data-step={steps ? currentId : undefined} in:stepIn>
          {#if pictured && !bare}
            <div
              class={[
                "co-picture-room",
                {
                  "is-small": !leading && !waiting,
                  "is-apart": !waiting && (recapShown || !overPicture(inline[0])),
                },
              ]}
              {@attach pager.swipe}
            >
              {@render besideTaps()}
            </div>
            {#if waiting}{@render top?.()}{/if}
          {/if}
          {#if recapShown && recap}
            <div class="co-recap">
              <span class="co-option-main">
                <b>{recap.title}</b>
                {#if recap.detail}<span class="co-option-sub">{recap.detail}</span>{/if}
              </span>
              <b class="co-option-price">{recap.price}</b>
            </div>
          {/if}
          {@render blockRuns(runs)}
          {#if lastStep && notice && !firstPayment(runs)}{@render noticeCard()}{/if}
        </div>
      {/key}
    {/if}
  </div>
</Dialog>
