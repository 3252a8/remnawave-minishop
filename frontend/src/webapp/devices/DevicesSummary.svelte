<script lang="ts">
  import type { Snippet } from "svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import { LinearProgress, StatusMessage } from "$components/patterns/webapp/index.js";
  import { RefreshCw, Smartphone } from "$components/ui/icons.js";
  import type { SummaryParams } from "$lib/theme/devicesParams";
  import {
    devicesCountLabel,
    devicesPercent,
    type DevicesProgressState,
  } from "$lib/webapp/devicesLabels";
  import { shownStatus } from "$lib/webapp/devicesStatus";
  import type { DevicesData, SubscriptionView, Translate } from "$lib/webapp/types.js";
  import DevicesStatus from "./DevicesStatus.svelte";

  // The places of «Devices» as the core draws them: how many are taken as a bar and the
  // status. A theme words the status and shows it in its own form
  // (layout.devices.params.summary); its other views are DevicesPlaces.svelte.
  let {
    params = {},
    devicesData,
    subscription,
    count,
    limit,
    maxDevices,
    progressState,
    reachedText = "",
    busy,
    canGetPlaces,
    unavailableReason,
    onrefresh,
    headingAction,
    t,
    children,
  }: {
    params?: SummaryParams;
    devicesData: DevicesData;
    subscription: SubscriptionView;
    count: number;
    /** The limit of devices; null without one. */
    limit: number | null;
    maxDevices: unknown;
    progressState: DevicesProgressState;
    /** The core's sentence of the limit when it is not the usual one. */
    reachedText?: string;
    busy: boolean;
    /** The screen has a button for more places. */
    canGetPlaces: boolean;
    /** Why more places cannot be bought at the limit; "" when there is nothing to say. */
    unavailableReason: string;
    onrefresh: () => void;
    /** The core's button for more places in the heading of the card, on a computer. */
    headingAction?: Snippet;
    t: Translate;
    /** The core's button for more places, a part of the card. */
    children?: Snippet;
  } = $props();

  const coreText = $derived(reachedText || t(`wa_devices_progress_${progressState}`));
  const countText = $derived(devicesCountLabel(devicesData, t, maxDevices));
  /** The data are there: before them the card is the core's in every view. */
  const known = $derived(progressState === "pending" ? null : progressState);
  const status = $derived(
    known ? shownStatus(params.status, known, { used: count, limit }, t, coreText) : null
  );
  const showCount = $derived(params.count ?? true);
  const inHeading = $derived(status?.place === "heading" && status.form !== "none");
  // At the limit without a way to more places something has to say what to do.
  const hint = $derived(
    known === "reached" && !canGetPlaces && !(status?.sentence && status.form !== "none")
  );
</script>

{#snippet bar()}
  <LinearProgress
    class="devices-progress"
    value={known ? devicesPercent(devicesData, maxDevices) : 0}
    label={t("wa_devices_title")}
    state={progressState}
    aria-valuetext={status?.text ?? coreText}
  />
{/snippet}
{#snippet statusLine()}
  {#if known && status}<DevicesStatus {status} state={known} />{/if}
{/snippet}
{#snippet heading()}
  <div class="devices-heading-line">
    {#if showCount}<p>{countText}</p>{/if}
    {@render statusLine()}
  </div>
{/snippet}

<Card data-part="devices.summary" class="devices-summary-card">
  <ScreenHeading
    title={t("wa_devices_title")}
    subtitle={showCount ? countText : ""}
    meta={inHeading ? heading : undefined}
  >
    {#snippet icon()}<Smartphone />{/snippet}
    {#snippet actions()}
      {@render headingAction?.()}
      <Button
        variant="icon"
        size="icon"
        onclick={onrefresh}
        disabled={busy}
        aria-label={t("wa_devices_refresh")}
      >
        <RefreshCw size={18} />
      </Button>
    {/snippet}
  </ScreenHeading>
  {@render bar()}
  {#if !known}
    <StatusMessage class="devices-progress-status" data-state={progressState} role="status">
      {coreText}
    </StatusMessage>
  {:else if !inHeading}
    {#if params.status}
      {@render statusLine()}
    {:else}
      <StatusMessage class="devices-progress-status" data-state={progressState} role="status">
        {coreText}
      </StatusMessage>
    {/if}
  {/if}
  {#if hint}
    <p class="devices-status-hint" data-status-hint="">{t("wa_devices_status_reached_hint")}</p>
  {/if}
  {#if Number(subscription?.extra_hwid_devices || 0) > 0 && subscription?.extra_hwid_devices_valid_until_text}
    <p class="devices-topup-validity">
      {t("wa_hwid_devices_valid_until", {
        count: Number(subscription.extra_hwid_devices || 0),
        date: subscription.extra_hwid_devices_valid_until_text,
      })}
    </p>
  {/if}
  {#if unavailableReason}
    <StatusMessage>
      {t(`wa_device_topup_unavailable_${unavailableReason}`)}
    </StatusMessage>
  {/if}
  {@render children?.()}
</Card>

<style>
  .devices-heading-line {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 10px;
    margin-top: 2px;
  }
  .devices-heading-line > p {
    margin: 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.4;
  }
  .devices-status-hint {
    margin: 0;
    color: var(--muted);
    font-size: 12px;
    line-height: 1.35;
  }
</style>
