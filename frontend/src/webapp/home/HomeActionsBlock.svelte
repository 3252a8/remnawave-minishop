<script lang="ts">
  import { Button } from "$components/ui/index.js";
  import { CreditCard, Database, Download, LifeBuoy, Repeat2 } from "$components/ui/icons.js";
  import { composedButtons, type ButtonsArrangement } from "$lib/theme/composition";
  import { HOME_REGISTRY, type HomeButton } from "$lib/theme/homeComposition";
  import type { HomeView } from "$lib/webapp/homeView.svelte";
  import { previewExamples } from "$lib/webapp/builderPreview.svelte";
  import PreviewExample from "../PreviewExample.svelte";
  import { cabinetNav } from "$lib/webapp/navContext";
  import type { Translate, VoidAction } from "$lib/webapp/types.js";

  // The group of buttons under the cards: connect, pay or renew, top up the traffic and,
  // when a theme lists them, change the tariff and support. The main one follows the
  // state (the traffic used up: top up; a subscription: connect; none: pay) and takes
  // the fill; a theme orders them, hides some and lays them out (`buttons` of
  // layout.home: a column, pairs, the main one over a pair, icons in a row, tiles).
  let {
    home,
    trafficMode,
    regularTrafficTopupUnlocked,
    premiumTrafficTopupUnlocked,
    canChangeTariff = false,
    openConnectLink,
    openPaymentModal,
    openRegularTopupModal,
    openPremiumTopupModal,
    openTariffChangeModal = () => {},
    primaryPayActionLabel,
    buttons = null,
    calm = false,
    t,
  }: {
    home: HomeView;
    trafficMode: boolean;
    regularTrafficTopupUnlocked: boolean;
    premiumTrafficTopupUnlocked: boolean;
    canChangeTariff?: boolean;
    openConnectLink: VoidAction;
    openPaymentModal: VoidAction;
    openRegularTopupModal: VoidAction;
    openPremiumTopupModal: VoidAction;
    openTariffChangeModal?: VoidAction;
    primaryPayActionLabel: () => string;
    /** A theme's group; null keeps the core's. */
    buttons?: ButtonsArrangement<HomeButton> | null;
    /** The card of the subscription has the main action now: no button here takes the fill. */
    calm?: boolean;
    t: Translate;
  } = $props();
  const subscription = $derived(home.subscription);
  const nav = cabinetNav();
  const support = $derived(nav?.entries.find((entry) => entry.id === "support"));
  const layout = $derived(buttons?.layout || "");
  /** Icons and tiles draw every button with its icon. */
  const iconsAlways = $derived(layout === "icons" || layout === "tiles");

  /** Which buttons the state offers now. */
  const stateOffers = $derived<Record<HomeButton, boolean>>({
    install: Boolean(subscription.active),
    pay: true,
    change_tariff: Boolean(subscription.active && canChangeTariff),
    topup:
      home.depletedTopupFirst ||
      (regularTrafficTopupUnlocked && home.regularTrafficLimitVisible(subscription)),
    topup_premium:
      premiumTrafficTopupUnlocked &&
      home.premiumTrafficAvailable(subscription) &&
      home.premiumTrafficLimitVisible(subscription),
    support: Boolean(support),
  });
  /** The editor's «Buttons» shows them all, those the state does not offer as examples. */
  const offered = $derived<Record<HomeButton, boolean>>(
    previewExamples.on
      ? {
          install: true,
          pay: true,
          change_tariff: true,
          topup: true,
          topup_premium: true,
          support: true,
        }
      : stateOffers
  );
  const example = (type: HomeButton) => previewExamples.on && !stateOffers[type];
  const main = $derived<HomeButton | null>(
    home.depletedTopupFirst
      ? "topup"
      : subscription.active
        ? "install"
        : home.trialCardHasPrimary
          ? null
          : "pay"
  );
  /**
   * The theme's order stands as the editor lists it; the main button only takes the fill.
   * It comes first in «main and two», where it is the large one, and in the core's own
   * group (no order of a theme), as the core has always put it. A theme may hide «pay»
   * beside a subscription; without one it is the only way to buy, and it stays.
   */
  const shown = $derived.by(() => {
    const order = composedButtons(
      buttons ?? { layout: "", order: [], hidden: [] },
      HOME_REGISTRY
    ).filter((type) => offered[type]);
    if (main === "pay" && !order.includes(main)) order.unshift(main);
    const mainFirst = !buttons?.order.length || layout === "main_pair";
    return mainFirst && main && order.includes(main)
      ? [main, ...order.filter((type) => type !== main)]
      : order;
  });
  const variantOf = (type: HomeButton) => (type === main && !calm ? "default" : "secondary");
</script>

<div class="action-stack" data-part="home.actions" data-layout={layout || undefined}>
  {#each shown as type (type)}
    {#if type === "install"}
      <Button class="wide" variant={variantOf(type)} onclick={openConnectLink}>
        <Download size={18} />
        {t("wa_install_and_configure")}
        {#if example(type)}<PreviewExample {t} />{/if}
      </Button>
    {:else if type === "pay"}
      <Button
        data-webapp-action="open-payment"
        class="wide"
        variant={variantOf(type)}
        onclick={openPaymentModal}
      >
        {#if subscription.active || (iconsAlways && !trafficMode)}
          <CreditCard size={18} />
        {:else if trafficMode}
          <Database size={18} />
        {/if}
        {primaryPayActionLabel()}
        {#if example(type)}<PreviewExample {t} />{/if}
      </Button>
    {:else if type === "topup"}
      <Button
        data-webapp-action="open-regular-topup"
        class="wide"
        variant={variantOf(type)}
        onclick={openRegularTopupModal}
      >
        <Database size={18} />
        {t("wa_add_traffic")}
        {#if example(type)}<PreviewExample {t} />{/if}
      </Button>
    {:else if type === "topup_premium"}
      <Button
        data-webapp-action="open-premium-topup"
        class="wide"
        variant={variantOf(type)}
        onclick={openPremiumTopupModal}
      >
        <Database size={18} />
        {t("wa_add_traffic_premium", { target: home.premiumTitle(subscription) })}
        {#if example(type)}<PreviewExample {t} />{/if}
      </Button>
    {:else if type === "change_tariff"}
      <Button
        data-webapp-action="open-tariff-change"
        class="wide"
        variant={variantOf(type)}
        onclick={openTariffChangeModal}
      >
        <Repeat2 size={18} />
        {t("wa_change_tariff")}
        {#if example(type)}<PreviewExample {t} />{/if}
      </Button>
    {:else if type === "support" && support}
      <Button class="wide" variant={variantOf(type)} onclick={support.select}>
        <LifeBuoy size={18} />
        {support.label}
        {#if example(type)}<PreviewExample {t} />{/if}
      </Button>
    {/if}
  {/each}
</div>
