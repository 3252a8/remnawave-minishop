<script lang="ts">
  import { familyState } from "$lib/webapp/family.svelte";
  import { isTrialSubscription } from "$lib/webapp/subscriptionSources";
  import FamilyWaiting from "../family/FamilyWaiting.svelte";
  import SharedAccessLine from "../family/SharedAccessLine.svelte";
  import type { ApiClient } from "$lib/webapp/publicApi";
  import { createHomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import type { LoginMethodLink, LoginMethodReward } from "$lib/webapp/rewardPresentation";
  import { onMount, untrack } from "svelte";
  import HomeLogoEditor from "../HomeLogoEditor.svelte";
  import { currentLogoSession } from "$lib/webapp/logoEditor";
  import { watchOverflow } from "$lib/webapp/overflowWatch";
  import BrandMark from "$lib/webapp/BrandMark.svelte";
  import ThemeEffectSurface from "../ThemeEffectSurface.svelte";
  import {
    DEFAULT_HOME_ELEMENT_VISIBILITY,
    type HomeElementVisibility,
  } from "$lib/webapp/themeStyle.js";
  import { HomeView } from "$lib/webapp/homeView.svelte";
  import {
    homeCells,
    homeSpacingStyle,
    type HomeBlock,
    type ThemeHomeLayout,
  } from "$lib/webapp/homeLayout";
  import type { ComposedCell } from "$lib/theme/composition";
  import type { HomeSubscriptionView } from "$lib/theme/looks";
  import { innerWidth } from "svelte/reactivity/window";
  import HomeBannersBlock from "../home/HomeBannersBlock.svelte";
  import HomeOffersBlock from "../home/HomeOffersBlock.svelte";
  import HomeSubscriptionBlock from "../home/HomeSubscriptionBlock.svelte";
  import HomeTrafficBlock from "../home/HomeTrafficBlock.svelte";
  import { isSheetView } from "../home/homeViews.js";
  import HomeTrialBlock from "../home/HomeTrialBlock.svelte";
  import HomeServerStatusBlock from "../home/HomeServerStatusBlock.svelte";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";
  import HomeActionsBlock from "../home/HomeActionsBlock.svelte";
  import HomeSectionsBlock from "../home/HomeSectionsBlock.svelte";
  import HomeHeroBlock from "../home/HomeHeroBlock.svelte";
  import HomeDevicesBlock from "../home/HomeDevicesBlock.svelte";
  import HomeBalanceBlock from "../home/HomeBalanceBlock.svelte";
  import ScreenComposition from "../ScreenComposition.svelte";
  import { previewFocus } from "$lib/webapp/builderPreview.svelte";
  import { cabinetNav } from "$lib/webapp/navContext";
  import { homeCare } from "$lib/webapp/homeCare";
  import type {
    AppSettings,
    BalanceView,
    BooleanAction,
    BrandConfig,
    ReferralState,
    SubscriptionView,
    TermUnitLabel,
    Translate,
    OpenLinkAction,
    VoidAction,
  } from "$lib/webapp/types.js";
  import type { ServerStatusStore } from "$lib/webapp/stores/serverStatusStore.svelte";

  // The home screen: the logo on top and the blocks of `webapp/home/` below it, in
  // the order of `homeLayout.ts`. What the blocks derive from the data is `HomeView`.
  /** «Change the bounds on the home screen» of the theme editor, opened in this tab. */
  const logoEditor = currentLogoSession();
  let logoSlot = $state<HTMLElement>();
  let crowded = $state(false);
  const isolatedSurface = "position:relative;isolation:isolate";

  let {
    api,
    account = "",
    language = "ru",
    surveyApi,
    onSurveyClosed = () => {},
    loginMethodRewards,
    loginMethodLink,
    routePrefix = "",
    appSettings = {},
    balance = {} as BalanceView,
    brand = {},
    brandTitle = "",
    canChangeTariff = false,
    premiumTrafficTopupBarClickable = false,
    premiumTrafficTopupUnlocked = false,
    regularTrafficTopupBarClickable = false,
    regularTrafficTopupUnlocked = false,
    referral = {},
    currentTariffName = "",
    hasActiveTariffSubscription = false,
    hasMultipleTariffs = false,
    subscription = {},
    autoRenewBusy = false,
    linkTelegramBusy = false,
    telegramNotificationsNeedPrompt = false,
    telegramNotificationsStartLink = "",
    telegramNotificationsStatus = "unknown",
    trafficMode = false,
    trialBusy = false,
    termUnitLabel = () => "",
    activateTrial = () => {},
    toggleAutoRenew = () => {},
    linkTelegramAndActivateTrial = () => {},
    linkTelegramAndClaimReferralWelcome = () => {},
    openConnectLink = () => {},
    openPaymentModal = () => {},
    openCheckoutPromo,
    openBalanceTopup = () => {},
    openTelegramNotificationsBot = () => {},
    openRegularTopupModal = () => {},
    openPremiumTopupModal = () => {},
    openTariffChangeModal = () => {},
    goSecurity = () => {},
    goFamily = () => {},
    goStatus = () => {},
    openExternalLink = () => {},
    serverStatusShowOnHome = false,
    homeElementVisibility = DEFAULT_HOME_ELEMENT_VISIBILITY,
    homeLayout = null,
    homeSubscriptionView = "",
    tariffOrder = [],
    statusStore,
    devicesData = null,
    loadDevices = () => {},
    primaryPayActionLabel = () => "",
    t = (key) => key,
  }: {
    api?: ApiClient["api"];
    /** The signed-in account: home keeps its banners and surveys per account. */
    account?: string;
    language?: string;
    appSettings?: AppSettings;
    balance?: BalanceView;
    brand?: BrandConfig;
    surveyApi?: ApiClient["api"];
    onSurveyClosed?: VoidAction;
    loginMethodRewards?: LoginMethodReward[];
    loginMethodLink: LoginMethodLink;
    routePrefix?: string;
    brandTitle?: string;
    canChangeTariff?: boolean;
    premiumTrafficTopupBarClickable?: boolean;
    premiumTrafficTopupUnlocked?: boolean;
    regularTrafficTopupBarClickable?: boolean;
    regularTrafficTopupUnlocked?: boolean;
    referral?: ReferralState;
    currentTariffName?: string;
    hasActiveTariffSubscription?: boolean;
    hasMultipleTariffs?: boolean;
    subscription?: SubscriptionView;
    autoRenewBusy?: boolean;
    linkTelegramBusy?: boolean;
    telegramNotificationsNeedPrompt?: boolean;
    telegramNotificationsStartLink?: string;
    telegramNotificationsStatus?: string;
    trafficMode?: boolean;
    trialBusy?: boolean;
    termUnitLabel?: TermUnitLabel;
    activateTrial?: VoidAction;
    toggleAutoRenew?: BooleanAction;
    linkTelegramAndActivateTrial?: VoidAction;
    linkTelegramAndClaimReferralWelcome?: VoidAction;
    openConnectLink?: VoidAction;
    openPaymentModal?: VoidAction;
    /** A home banner's button: checkout with its code, on its plan when it names one. */
    openCheckoutPromo?: (code: string, planId: string | null) => void;
    openBalanceTopup?: VoidAction;
    openTelegramNotificationsBot?: VoidAction;
    openRegularTopupModal?: VoidAction;
    openPremiumTopupModal?: VoidAction;
    openTariffChangeModal?: VoidAction;
    goSecurity?: VoidAction;
    goFamily?: VoidAction;
    goStatus?: VoidAction;
    openExternalLink?: OpenLinkAction;
    serverStatusShowOnHome?: boolean;
    homeElementVisibility?: HomeElementVisibility;
    /** The home screen of a theme built from settings; `null` for the core's own. */
    homeLayout?: ThemeHomeLayout | null;
    /** The theme's view of the subscription; "" leaves it to the shop's «Compact home». */
    homeSubscriptionView?: HomeSubscriptionView | "";
    /** The keys of the store's tariffs, in its order: a tariff's place gives its picture. */
    tariffOrder?: readonly string[];
    statusStore: ServerStatusStore;
    /** The customer's devices, for the block of a theme that lists it. */
    devicesData?: Record<string, unknown> | null;
    loadDevices?: () => void;
    primaryPayActionLabel?: () => string;
    t?: Translate;
  } = $props();

  const home = new HomeView(() => ({
    appSettings,
    balance,
    canChangeTariff,
    currentTariffName,
    hasActiveTariffSubscription,
    hasMultipleTariffs,
    homeElementVisibility: partVisibility,
    premiumTrafficTopupUnlocked,
    referral,
    regularTrafficTopupBarClickable,
    regularTrafficTopupUnlocked,
    subscription,
    termUnitLabel,
    t,
  }));
  $effect(() => home.tick());

  const dismissals = createHomeBannerDismissals(
    () => surveyApi ?? api,
    untrack(() => account)
  );

  onMount(() => home.watchVisibility());

  // A computer has the menu as a rail beside the content (webapp.css, 1024 px).
  const wide = $derived((innerWidth.current ?? 0) >= 1024);
  // The blocks with their width and variant (lib/theme/composition.ts). A logo standing
  // first keeps the core's place on top, over the free space; anywhere else it is a block.
  const nav = cabinetNav();
  const cells = $derived(homeCells(homeLayout, { crowded, wide, launcher: nav?.launcher }));
  /** One balance on the screen: the theme's block of it stands for the subscription's part,
      unless the theme asks for that part too. */
  const partVisibility = $derived.by(() => {
    const visibility = homeElementVisibility ?? DEFAULT_HOME_ELEMENT_VISIBILITY;
    const apart = visibility.balance === "auto" && cells.some((cell) => cell.type === "balance");
    return apart ? { ...visibility, balance: "hidden" as const } : visibility;
  });
  /** The letters of the name's longest word: where the name is large or its place narrow, the
      word is drawn whole (theme-composition.css). */
  const longestWord = $derived(Math.max(1, ...brandTitle.split(/\s+/).map((word) => word.length)));
  const logoOnTop = $derived(cells[0]?.type === "logo" ? cells[0] : null);
  const gridCells = $derived(logoOnTop ? cells.slice(1) : cells);
  /** A theme's arrangement lays the blocks out on the grid of six columns. */
  const composed = $derived(Boolean(homeLayout));
  /** The theme lists the blocks: its view was chosen in the editor. */
  const chosen = $derived(Boolean(homeLayout?.order.length));
  // The theme's view wins; without one the shop's «Compact home» decides. That one stays the
  // core's own summary until the theme arranges the blocks.
  const compact = $derived(homeSubscriptionView === "compact" && !chosen);
  /** A view of the theme with a style sheet of its own. */
  const sheetView = $derived(
    isSheetView(homeSubscriptionView) && !compact ? homeSubscriptionView : null
  );
  /** What stands on the screen with the subscription. */
  const beside = $derived(new Set<string>(cells.map((cell) => cell.type)));
  const care = $derived(homeCare(home));
  /** The view's card asks to pay or to add traffic: the buttons below stay calm. */
  const cardActs = $derived(
    Boolean(sheetView) &&
      care.main &&
      beside.has("subscription") &&
      (Boolean(subscription.active) || (!home.trialCardHasPrimary && !subscription.grace_until))
  );
  const joined = $derived(homeLayout?.spacing.gap === 0);
  const twoColumns = $derived(wide && homeLayout?.desktop?.columns === 2);
</script>

{#if logoEditor}<HomeLogoEditor session={logoEditor} mark={logoSlot} {t} />{/if}
{#snippet logo(variant: string)}
  <div
    class="login-brand home-brand"
    data-part="home.logo"
    data-logo={variant === "center" ? undefined : variant}
    style="{isolatedSurface};--brand-word:{longestWord}"
  >
    <ThemeEffectSurface name="home.header.surface" />
    <div class="home-logo-slot" bind:this={logoSlot}>
      <BrandMark {brand} size="xl" />
    </div>
    <h1>{brandTitle}</h1>
  </div>
{/snippet}
<main
  class="home-layout"
  data-align={homeLayout?.align || undefined}
  data-home-wide={twoColumns ? "" : undefined}
  style={homeSpacingStyle(homeLayout?.spacing)}
  {@attach watchOverflow((value) => (crowded = value))}
>
  {#if logoOnTop}{@render logo(logoOnTop.variant)}{/if}

  <ScreenComposition
    cells={gridCells}
    {composed}
    {block}
    {sample}
    always
    class={compact ? "home-bottom compact-home" : "home-bottom"}
    cellClass="home-cell"
    {joined}
  />
</main>

<!-- The theme editor's preview: a block this customer has nothing for (ScreenComposition). -->
{#snippet sample(cell: ComposedCell<HomeBlock>)}
  {#await import("../preview/HomeSample.svelte") then { default: Sample }}
    <Sample
      type={cell.type}
      variant={cell.variant}
      name={previewFocus.names[cell.type] ?? ""}
      {home}
      {language}
      {t}
    />
  {/await}
{/snippet}
{#snippet block(cell: ComposedCell<HomeBlock>)}
  {const block = $derived(cell.type)}
  {#if block === "logo"}
    {@render logo(cell.variant)}
  {:else if block === "sections"}
    <HomeSectionsBlock {t} />
  {:else if block === "hero"}
    {#if homeLayout?.hero}
      <HomeHeroBlock hero={homeLayout.hero} {home} {tariffOrder} {language} />
    {/if}
  {:else if block === "devices"}
    <HomeDevicesBlock {home} {devicesData} {loadDevices} variant={cell.variant} {t} />
  {:else if block === "balance"}
    {#if home.showHomeBalance}
      <HomeBalanceBlock {balance} {openBalanceTopup} {t} />
    {:else}
      <!-- What plugins put at the balance of the subscription comes with it. -->
      <UserExtensionPoint target="user.home.balance">
        <HomeBalanceBlock {balance} {openBalanceTopup} {t} />
      </UserExtensionPoint>
    {/if}
  {:else if block === "banners"}
    <HomeBannersBlock
      {api}
      {account}
      {language}
      {dismissals}
      {subscription}
      {telegramNotificationsNeedPrompt}
      {telegramNotificationsStartLink}
      {telegramNotificationsStatus}
      {openTelegramNotificationsBot}
      {openCheckoutPromo}
      {serverStatusShowOnHome}
      {statusStore}
      {t}
    />
  {:else if block === "offers"}
    <HomeOffersBlock
      {home}
      {account}
      {language}
      {dismissals}
      {loginMethodRewards}
      {loginMethodLink}
      {referral}
      {linkTelegramBusy}
      {linkTelegramAndClaimReferralWelcome}
      {surveyApi}
      {routePrefix}
      {onSurveyClosed}
      {t}
    />
  {:else if block === "subscription"}
    {#if familyState.shared}
      <SharedAccessLine access={familyState.shared} onopen={goFamily} {t} />
    {:else if familyState.token && (!subscription?.active || isTrialSubscription(subscription))}
      <!-- Whoever has paid cannot take another subscription: for them it is not news. -->
      <FamilyWaiting {t} />
    {/if}
    <HomeSubscriptionBlock
      {home}
      {compact}
      view={sheetView}
      {care}
      {beside}
      {joined}
      {devicesData}
      term={Boolean(homeLayout?.term)}
      {tariffOrder}
      {language}
      {balance}
      {trafficMode}
      {currentTariffName}
      {hasActiveTariffSubscription}
      {autoRenewBusy}
      {regularTrafficTopupBarClickable}
      {premiumTrafficTopupBarClickable}
      {openBalanceTopup}
      {openRegularTopupModal}
      {openPremiumTopupModal}
      {openTariffChangeModal}
      {openPaymentModal}
      {toggleAutoRenew}
      {t}
    />
  {:else if block === "traffic"}
    <HomeTrafficBlock
      part={composed ? "regular" : "both"}
      {home}
      {compact}
      figures={chosen}
      {language}
      variant={cell.variant}
      {regularTrafficTopupBarClickable}
      {premiumTrafficTopupBarClickable}
      {openRegularTopupModal}
      {openPremiumTopupModal}
      {t}
    />
  {:else if block === "premium_traffic"}
    {#if composed}
      <HomeTrafficBlock
        {home}
        {compact}
        figures={chosen}
        {language}
        part="premium"
        variant={cell.variant}
        {regularTrafficTopupBarClickable}
        {premiumTrafficTopupBarClickable}
        {openRegularTopupModal}
        {openPremiumTopupModal}
        {t}
      />
    {/if}
  {:else if block === "trial"}
    <HomeTrialBlock
      {home}
      {trialBusy}
      {linkTelegramBusy}
      {activateTrial}
      {linkTelegramAndActivateTrial}
      {goSecurity}
      {t}
    />
  {:else if block === "server_status"}
    <HomeServerStatusBlock
      {serverStatusShowOnHome}
      {statusStore}
      {goStatus}
      {openExternalLink}
      {t}
    />
  {:else if block === "actions"}
    <HomeActionsBlock
      buttons={homeLayout?.buttons ?? null}
      calm={cardActs}
      {canChangeTariff}
      {openTariffChangeModal}
      {home}
      {trafficMode}
      {regularTrafficTopupUnlocked}
      {premiumTrafficTopupUnlocked}
      {openConnectLink}
      {openPaymentModal}
      {openRegularTopupModal}
      {openPremiumTopupModal}
      {primaryPayActionLabel}
      {t}
    />
  {/if}
{/snippet}
