<script lang="ts">
  import { MediaQuery } from "svelte/reactivity";
  import {
    ArrowRight,
    CircleX,
    Trash2,
    Pencil,
    Plus,
    RefreshCw,
    Smartphone,
  } from "$components/ui/icons.js";

  import Button from "$components/ui/button.svelte";
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import { rememberDevicesCount, rememberedDevicesCount } from "$lib/webapp/devicesCountMemory";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";
  import {
    DeviceGlyph,
    EmptyCard,
    LinearProgress,
    StatusMessage,
  } from "$components/patterns/webapp/index.js";
  import {
    deviceLimitReached,
    devicesCountLabel,
    devicesLimitLabel,
    devicesPercent,
    devicesProgressState,
    hasFiniteDeviceLimit,
  } from "../../lib/webapp/devicesLabels.js";
  import { deviceClientLabel } from "../../lib/webapp/deviceClient.js";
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
    loadDevices?: (force?: boolean) => void;
    openDeviceDisconnectDialog?: (device: DeviceView) => void;
    openDeviceRenameDialog?: (device: DeviceView) => void;
    openDeviceTopupModal?: VoidAction;
    openPaymentModal?: VoidAction;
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
    loadDevices = () => {},
    openDeviceDisconnectDialog = () => {},
    openDeviceRenameDialog = () => {},
    openDeviceTopupModal = () => {},
    openPaymentModal = () => {},
    t = (key: string) => key,
  }: Props = $props();

  const desktop = new MediaQuery("(min-width: 1024px)");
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
  const showDeviceTopupAction = $derived(
    Boolean(subscription?.active && hasFiniteDevices && subscription?.can_topup_devices)
  );
  const progressStatusText = $derived.by(() => {
    if (progressState === "reached") {
      if (showDeviceTopupAction) return t("wa_devices_progress_reached_topup");
      if (subscription?.active === false)
        return t("wa_device_topup_unavailable_subscription_inactive");
    }
    return t(`wa_devices_progress_${progressState}`);
  });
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

  // A renamed device keeps its model visible next to the platform.
  function deviceSubtitle(device: DeviceView): string {
    return (
      [
        device.custom_name ? device.default_name : "",
        deviceClientLabel(device.user_agent),
        device.device_type === "router" ? t("wa_devices_type_router") : "",
        device.platform_label,
      ]
        .filter(Boolean)
        .join(" · ") || t("wa_devices_platform_unknown")
    );
  }
</script>

{#snippet buyDevices()}
  <Button
    data-webapp-action="open-device-topup"
    variant={hasReachedDeviceLimit ? "default" : "secondary"}
    class={desktop.current ? "" : "wide"}
    onclick={openDeviceTopupModal}
  >
    <Plus size={17} />
    {t("wa_buy_hwid_devices")}
  </Button>
{/snippet}

<main class="content with-nav">
  {#if !hideDevicesSummary}
    <Card class="devices-summary-card">
      <ScreenHeading
        title={t("wa_devices_title")}
        subtitle={devicesCountLabel(devicesData, t, effectiveMaxDevices)}
      >
        {#snippet icon()}<Smartphone />{/snippet}
        {#snippet actions()}
          {#if desktop.current && showDeviceTopupAction}
            {@render buyDevices()}
          {/if}
          <Button
            variant="icon"
            size="icon"
            onclick={refreshDevices}
            disabled={devicesBusy || refreshing}
            aria-label={t("wa_devices_refresh")}
          >
            <RefreshCw size={18} />
          </Button>
        {/snippet}
      </ScreenHeading>
      <LinearProgress
        class="devices-progress"
        value={progressState === "pending" ? 0 : devicesPercent(devicesData, effectiveMaxDevices)}
        label={t("wa_devices_title")}
        state={progressState}
        aria-valuetext={progressStatusText}
      />
      <StatusMessage class="devices-progress-status" data-state={progressState} role="status">
        {progressStatusText}
      </StatusMessage>
      {#if Number(subscription?.extra_hwid_devices || 0) > 0 && subscription?.extra_hwid_devices_valid_until_text}
        <p class="devices-topup-validity">
          {t("wa_hwid_devices_valid_until", {
            count: Number(subscription.extra_hwid_devices || 0),
            date: subscription.extra_hwid_devices_valid_until_text,
          })}
        </p>
      {/if}
      {#if showTopupGuidance}
        <StatusMessage>
          {t(`wa_device_topup_unavailable_${deviceTopupUnavailableReason}`)}
        </StatusMessage>
      {/if}
      {#if (!desktop.current && showDeviceTopupAction) || showTrialTariffAction}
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
    </Card>
  {/if}

  {#if devicesBusy && !devicesLoaded && placeholderCount}
    <div class="devices-list" role="status" aria-busy="true" aria-label={t("wa_devices_loading")}>
      {#each Array.from({ length: placeholderCount }, (_, index) => index) as index (index)}
        <Card class="device-card device-card-placeholder" aria-hidden="true">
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
  {:else}
    <div class="devices-list">
      {#each deviceList as device (device.token || device.index)}
        {const deviceContext = $derived({ device: Object.freeze({ ...device }) })}
        <UserExtensionPoint target="user.devices.card" context={deviceContext}>
          <Card class="device-card">
            <UserExtensionPoint target="user.devices.card.header" context={deviceContext}>
              <div class="device-card-head">
                <div class="device-icon"><DeviceGlyph {device} size={24} /></div>
                <span class="device-name-row">
                  <strong
                    >{device.display_name ||
                      t("wa_device_fallback_name", { index: device.index })}</strong
                  >
                  {#if device.token}
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      data-webapp-action="open-device-rename"
                      onclick={() => openDeviceRenameDialog(device)}
                      aria-label={t("wa_devices_rename")}
                      title={t("wa_devices_rename")}
                    >
                      <Pencil size={15} />
                    </Button>
                  {/if}
                  <small>{deviceSubtitle(device)}</small>
                </span>
              </div>
            </UserExtensionPoint>
            <UserExtensionPoint target="user.devices.card.details" context={deviceContext}>
              <div class="device-meta">
                {#if device.last_connected_at_text}
                  <div>
                    <span>{t("wa_devices_last_connected_at")}</span>
                    <strong>{device.last_connected_at_text}</strong>
                  </div>
                {/if}
                {#if device.hwid_short}
                  <div>
                    <span>HWID</span>
                    <code>{device.hwid_short}</code>
                  </div>
                {/if}
              </div>
            </UserExtensionPoint>
            <UserExtensionPoint target="user.devices.card.actions" context={deviceContext}>
              {#if device.can_disconnect}
                <Button
                  data-webapp-action="open-device-disconnect"
                  variant="outline"
                  class="wide device-disconnect-button"
                  title={t("wa_devices_disconnect")}
                  onclick={() => openDeviceDisconnectDialog(device)}
                >
                  <Trash2 size={17} aria-hidden="true" />
                  <span class="device-disconnect-label">{t("wa_devices_disconnect")}</span>
                </Button>
              {/if}
            </UserExtensionPoint>
          </Card>
        </UserExtensionPoint>
      {/each}
    </div>
  {/if}
</main>
