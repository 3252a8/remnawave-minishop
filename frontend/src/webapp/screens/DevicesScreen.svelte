<script lang="ts">
  import { onMount } from "svelte";
  import { ArrowRight, CircleX, Plus, Smartphone } from "$components/ui/icons.js";

  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import { rememberDevicesCount, rememberedDevicesCount } from "$lib/webapp/devicesCountMemory";
  import { EmptyCard, StatusMessage } from "$components/patterns/webapp/index.js";
  import {
    deviceLimitReached,
    devicesLimitLabel,
    devicesProgressState,
    hasFiniteDeviceLimit,
  } from "../../lib/webapp/devicesLabels.js";
  import {
    DEVICES_REGISTRY,
    devicesParams,
    screenCells,
    topupInSummary,
    screenSpacingStyle,
    type ThemeScreenLayout,
  } from "$lib/webapp/screenLayout";
  import type { DevicesBlock } from "$lib/theme/screensComposition";
  import type { ComposedCell } from "$lib/theme/composition";
  import { idleDevice } from "$lib/webapp/devicesViews";
  import { innerWidth } from "svelte/reactivity/window";
  import { previewFocus, previewing } from "$lib/webapp/builderPreview.svelte";
  import { sampledBlocks } from "$lib/webapp/previewSamples";
  import PreviewExample from "../PreviewExample.svelte";
  import ScreenComposition from "../ScreenComposition.svelte";
  import DeviceCards from "../devices/DeviceCards.svelte";
  import DevicesSummary from "../devices/DevicesSummary.svelte";
  import DevicesEmpty from "../devices/DevicesEmpty.svelte";
  import DevicesFocus from "../devices/DevicesFocus.svelte";
  import DevicesList from "../devices/DevicesList.svelte";
  import DevicesPlaces from "../devices/DevicesPlaces.svelte";
  import DevicesShelf from "../devices/DevicesShelf.svelte";
  import DeviceWindow from "../devices/DeviceWindow.svelte";
  import FamilyEntry from "../family/FamilyEntry.svelte";
  import { canGiveDevice, startInvitation } from "$lib/webapp/family.svelte";
  import { deviceName } from "$lib/webapp/deviceFields";
  import type {
    DeviceView,
    DevicesData,
    SubscriptionView,
    Translate,
    VoidAction,
  } from "$lib/webapp/types.js";

  type Props = {
    /** The signed-in account: the device count is remembered per account. */
    account?: string;
    devicesBusy?: boolean;
    devicesData?: DevicesData;
    devicesErrorCode?: string;
    devicesIsError?: boolean;
    devicesLoaded?: boolean;
    devicesStatus?: string;
    subscription?: SubscriptionView;
    /** The theme's arrangement of the screen (`layout.devices`); null for the core's. */
    devicesLayout?: ThemeScreenLayout["devices"];
    language?: string;
    loadDevices?: (force?: boolean) => void;
    /** Opens the guide or the link to connect a device; null when there is neither. */
    openConnect?: VoidAction | null;
    openDeviceDisconnectDialog?: (device: DeviceView) => void;
    openDeviceRenameDialog?: (device: DeviceView) => void;
    openDeviceTopupModal?: VoidAction;
    openPaymentModal?: VoidAction;
    goFamily?: VoidAction;
    t?: Translate;
  };

  let {
    account = "",
    devicesBusy = false,
    devicesData = {},
    devicesErrorCode = "",
    devicesIsError = false,
    devicesLoaded = false,
    devicesStatus = "",
    subscription = {},
    devicesLayout = null,
    language = "",
    loadDevices = () => {},
    openConnect = null,
    openDeviceDisconnectDialog = () => {},
    openDeviceRenameDialog = () => {},
    openDeviceTopupModal = () => {},
    openPaymentModal = () => {},
    goFamily = () => {},
    t = (key: string) => key,
  }: Props = $props();

  // A screen drawn before its data (the theme editor's preview shows it directly) asks for it.
  onMount(() => {
    if (!devicesLoaded && !devicesBusy) loadDevices();
  });
  const deviceList = $derived(Array.isArray(devicesData?.devices) ? devicesData.devices : []);
  // The first visit after a start draws as many placeholder cards as the list
  // had last time on this device, instead of a one-line card the list replaces.
  const placeholderCount = $derived(rememberedDevicesCount(account));
  $effect(() => {
    if (devicesLoaded && !devicesIsError && !devicesStatus)
      rememberDevicesCount(account, deviceList.length);
  });
  const hasDevices = $derived(deviceList.length > 0);
  const subscriptionNotActiveError = $derived(
    devicesErrorCode === "subscription_not_active" || devicesStatus === "Subscription is not active"
  );
  const hideDevicesSummary = $derived(!subscription?.active && !hasDevices);
  const showInactiveDevicesNotice = $derived(
    hideDevicesSummary &&
      !(devicesBusy && !devicesLoaded) &&
      (!devicesStatus || subscriptionNotActiveError)
  );
  const effectiveMaxDevices = $derived(devicesData?.max_devices ?? subscription?.max_devices);
  const hasFiniteDevices = $derived(hasFiniteDeviceLimit(devicesData, effectiveMaxDevices));
  const progressState = $derived(
    devicesProgressState(devicesData, devicesLoaded, effectiveMaxDevices)
  );
  const hasReachedDeviceLimit = $derived(
    devicesLoaded && deviceLimitReached(devicesData, effectiveMaxDevices)
  );
  const deviceTopupUnavailableReason = $derived.by(() => {
    const reason = subscription?.device_topup_unavailable_reason;
    return reason === "trial_subscription" || reason === "balance_recurring" ? reason : null;
  });
  const wide = $derived((innerWidth.current ?? 0) >= 1024);
  const listed = $derived(screenCells(devicesLayout, DEVICES_REGISTRY, wide));
  const offersTopup = $derived(
    Boolean(subscription?.active && hasFiniteDevices && subscription?.can_topup_devices)
  );
  /** The theme editor sets this button up: it is there whatever the customer. */
  const topupSetUp = $derived(sampledBlocks(listed, previewFocus.block, wide).has("topup"));
  const showDeviceTopupAction = $derived(offersTopup || topupSetUp);
  /** Not of the customer the preview draws (previewCustomer.ts). */
  const topupExample = $derived(
    showDeviceTopupAction && (!offersTopup || subscription?.device_topup_example === true)
  );
  const showTopupGuidance = $derived(
    Boolean(subscription?.active && hasReachedDeviceLimit && deviceTopupUnavailableReason) &&
      !showDeviceTopupAction
  );
  const showTrialTariffAction = $derived(
    showTopupGuidance && deviceTopupUnavailableReason === "trial_subscription"
  );

  let refreshing = $state(false);
  async function refreshDevices() {
    if (devicesBusy || refreshing) return;
    refreshing = true;
    try {
      await loadDevices(true);
    } finally {
      refreshing = false;
    }
  }

  /**
   * The button for more places stands in the card of the places, as in the core, while it
   * is the next block after it in a whole row; the theme takes it out by moving it or by
   * giving either a part of the row.
   */
  const topupInCard = $derived(topupInSummary(listed, !wide));
  const inCard = $derived(topupInCard && !(hideDevicesSummary && topupSetUp));
  const cells = $derived(inCard ? listed.filter((cell) => cell.type !== "topup") : listed);
  const params = $derived(devicesParams(devicesLayout, wide));
  const limit = $derived(hasFiniteDevices ? Number(effectiveMaxDevices) : null);
  /** The places taken, as the server counts them. */
  const usedPlaces = $derived(Number(devicesData?.current_devices ?? deviceList.length));
  const sellsPlaces = $derived(listed.some((cell) => cell.type === "topup"));
  /** On a computer the button of that card stands in its heading, as in the core. */
  const topupInHeading = $derived(inCard && wide && showDeviceTopupAction);
  /** The screen shows a way to more places. */
  const canGetPlaces = $derived((showDeviceTopupAction || showTrialTariffAction) && sellsPlaces);
  /** What the status says at the limit when there is more to say than «disconnect one». */
  const reachedText = $derived.by(() => {
    if (progressState !== "reached") return "";
    if (showDeviceTopupAction && canGetPlaces) return t("wa_devices_progress_reached_topup");
    if (subscription?.active === false)
      return t("wa_device_topup_unavailable_subscription_inactive");
    return "";
  });

  let openedDevice = $state<DeviceView | null>(null);
  const giveDevice = (device: DeviceView) => {
    openedDevice = null;
    startInvitation({ token: String(device.token), name: deviceName(device, t) });
  };
  const ongive = $derived(canGiveDevice() ? giveDevice : null);

  // When the screen was drawn: how long ago a device was active counts from it.
  const now = Date.now();
  const fieldsContext = $derived({ t, language, now });

  const viewOf = (type: DevicesBlock) => listed.find((cell) => cell.type === type)?.variant ?? "";
  /** The theme draws the places its own way: the card has the button to connect a device. */
  const ownPlaces = $derived(!hideDevicesSummary && !["", "bar"].includes(viewOf("summary")));
  const placeLeft = $derived(
    Boolean(subscription?.active) && devicesLoaded && progressState !== "reached"
  );
  /** The way to connect a device while there is a place for one. */
  const connect = $derived(placeLeft && progressState !== "pending" ? openConnect : null);
  /** The list has a free place that connects: the card of the places does not repeat it. */
  const listConnects = $derived(
    hasDevices &&
      (viewOf("list") === "focus" || (viewOf("list") === "shelf" && params.list?.free !== "none"))
  );
  /** With no place left: the device the views of a theme offer to disconnect. */
  const idle = $derived(progressState === "reached" ? idleDevice(deviceList, now) : null);
  /** What a view of a theme says at the limit: one line, and only what no button says. */
  const placesNote = $derived.by(() => {
    if (progressState !== "reached") return "";
    if (showTrialTariffAction) return t("wa_devices_trial_limit");
    if (showTopupGuidance) return t(`wa_device_topup_unavailable_${deviceTopupUnavailableReason}`);
    if (subscription?.active === false)
      return t("wa_device_topup_unavailable_subscription_inactive");
    return canGetPlaces ? "" : t("wa_devices_status_reached_hint");
  });
</script>

<main class="content with-nav" style={screenSpacingStyle(devicesLayout?.spacing)}>
  {#snippet summaryBlock(variant: string)}
    {#if ownPlaces}
      <DevicesPlaces
        {variant}
        params={params.summary}
        devices={deviceList}
        {devicesData}
        {subscription}
        count={usedPlaces}
        {limit}
        maxDevices={effectiveMaxDevices}
        {progressState}
        busy={devicesBusy || refreshing}
        joined={devicesLayout?.spacing.gap === 0}
        note={placesNote}
        context={fieldsContext}
        onopen={(device) => (openedDevice = device)}
        onconnect={listConnects ? null : connect}
        onbuy={inCard && showDeviceTopupAction && (usedPlaces > 0 || topupSetUp)
          ? openDeviceTopupModal
          : null}
        onchoose={inCard && showTrialTariffAction ? openPaymentModal : null}
        buyExample={topupExample}
        buyMark={inCard && previewing.on ? "topup" : undefined}
        onrefresh={refreshDevices}
      />
    {:else if !hideDevicesSummary}
      <DevicesSummary
        params={params.summary}
        {devicesData}
        {subscription}
        count={usedPlaces}
        {limit}
        maxDevices={effectiveMaxDevices}
        {progressState}
        {reachedText}
        busy={devicesBusy || refreshing}
        {canGetPlaces}
        unavailableReason={showTopupGuidance ? (deviceTopupUnavailableReason ?? "") : ""}
        onrefresh={refreshDevices}
        headingAction={topupInHeading ? buyDevices : undefined}
        {t}
      >
        {#if inCard && !topupInHeading}{@render topupBlock()}{/if}
      </DevicesSummary>
    {/if}
  {/snippet}
  {#snippet buyDevices()}
    <Button
      data-webapp-action="open-device-topup"
      variant={hasReachedDeviceLimit ? "default" : "secondary"}
      class={topupInHeading ? "" : "wide"}
      data-preview-block={inCard && previewing.on ? "topup" : undefined}
      onclick={openDeviceTopupModal}
    >
      <Plus size={17} />
      {t("wa_buy_hwid_devices")}
      {#if topupExample}<PreviewExample {t} />{/if}
    </Button>
  {/snippet}
  {#snippet topupBlock()}
    {#if showDeviceTopupAction || showTrialTariffAction}
      <div class="devices-summary-actions">
        {#if showDeviceTopupAction}
          {@render buyDevices()}
        {:else}
          <Button
            data-webapp-action="open-trial-tariff-purchase"
            variant="secondary"
            class="wide"
            onclick={openPaymentModal}
          >
            {t("wa_trial_device_limit_choose_tariff")}
            <ArrowRight size={17} />
          </Button>
        {/if}
      </div>
    {/if}
  {/snippet}
  {#snippet listBlock(variant: string)}
    {#if devicesBusy && !devicesLoaded && placeholderCount}
      <div class="devices-list" role="status" aria-busy="true" aria-label={t("wa_devices_loading")}>
        {#each Array.from({ length: placeholderCount }, (_, index) => index) as index (index)}
          <Card
            data-part="devices.card"
            class="device-card device-card-placeholder"
            aria-hidden="true"
          >
            <div class="device-card-head">
              <div class="device-icon"><Skeleton width="24px" height="24px" /></div>
              <span>
                <span class="device-placeholder-line device-placeholder-name"
                  ><Skeleton variant="title" /></span
                >
                <span class="device-placeholder-line"><Skeleton variant="short" /></span>
              </span>
            </div>
            <div class="device-meta">
              {#each [0, 1] as row (row)}
                <div>
                  <span class="device-placeholder-line"><Skeleton variant="tiny" /></span>
                  <span class="device-placeholder-line"><Skeleton variant="short" /></span>
                </div>
              {/each}
            </div>
            <Skeleton class="device-placeholder-action" />
          </Card>
        {/each}
      </div>
    {:else if devicesBusy && !devicesLoaded}
      <EmptyCard>{t("wa_devices_loading")}</EmptyCard>
    {:else if showInactiveDevicesNotice}
      <EmptyCard class="devices-empty-card devices-inactive-card">
        <CircleX size={28} />
        <span>{t("wa_home_subscription_inactive")}</span>
      </EmptyCard>
    {:else if devicesStatus}
      <EmptyCard>
        <StatusMessage error={devicesIsError}>{devicesStatus}</StatusMessage>
      </EmptyCard>
    {:else if !hasDevices && variant !== "cards"}
      <DevicesEmpty {t} onconnect={ownPlaces ? null : connect} />
    {:else if !hasDevices}
      <EmptyCard class="devices-empty-card">
        <Smartphone size={28} />
        <span>{t("wa_devices_empty")}</span>
        <small>
          {t("wa_devices_empty_hint", {
            max: devicesLimitLabel(devicesData, t, effectiveMaxDevices),
          })}
        </small>
      </EmptyCard>
    {:else if variant === "list"}
      <DevicesList
        devices={deviceList}
        params={params.list}
        context={fieldsContext}
        {idle}
        onopen={(device) => (openedDevice = device)}
        onrename={openDeviceRenameDialog}
        ondisconnect={openDeviceDisconnectDialog}
      />
    {:else if variant === "shelf"}
      <DevicesShelf
        devices={deviceList}
        {limit}
        params={params.list}
        context={fieldsContext}
        onopen={(device) => (openedDevice = device)}
        onconnect={connect}
      />
    {:else if variant === "focus"}
      <DevicesFocus
        devices={deviceList}
        params={params.list}
        context={fieldsContext}
        {idle}
        onopen={(device) => (openedDevice = device)}
        onrename={openDeviceRenameDialog}
        ondisconnect={openDeviceDisconnectDialog}
        onconnect={connect}
      />
    {:else}
      <DeviceCards
        devices={deviceList}
        params={params.list}
        context={fieldsContext}
        {t}
        onopen={(device) => (openedDevice = device)}
        onrename={openDeviceRenameDialog}
        ondisconnect={openDeviceDisconnectDialog}
        {ongive}
      />
    {/if}
  {/snippet}
  {#snippet block(cell: ComposedCell<DevicesBlock>)}
    {#if cell.type === "summary"}{@render summaryBlock(cell.variant)}
    {:else if cell.type === "topup"}{#if !hideDevicesSummary || topupSetUp}{@render topupBlock()}{/if}
    {:else}
      <FamilyEntry
        devices={deviceList}
        ondisconnect={openDeviceDisconnectDialog}
        onopen={goFamily}
        {language}
        {t}
      />
      {@render listBlock(cell.variant)}
    {/if}
  {/snippet}
  <ScreenComposition
    {cells}
    composed={Boolean(devicesLayout)}
    {block}
    data-screen="devices"
    data-align={devicesLayout?.align || undefined}
    joined={devicesLayout?.spacing.gap === 0}
  />
</main>

<DeviceWindow
  device={openedDevice}
  context={fieldsContext}
  onrename={(device) => {
    openedDevice = null;
    openDeviceRenameDialog(device);
  }}
  ondisconnect={(device) => {
    openedDevice = null;
    openDeviceDisconnectDialog(device);
  }}
  {ongive}
  onclose={() => (openedDevice = null)}
/>
