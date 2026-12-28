<script lang="ts">
  import { slide } from "svelte/transition";
  import Card from "$components/ui/card.svelte";
  import { CircleQuestionMark } from "$components/ui/icons.js";
  import { LinearProgress } from "$components/patterns/webapp/index.js";
  import type { HomeView } from "$lib/webapp/homeView.svelte";
  import type { Translate, VoidAction } from "$lib/webapp/types.js";
  import { formatTrafficBytes } from "$lib/webapp/formatters.js";
  import {
    premiumNextResetDate,
    regularTrafficLimitVisible,
    trafficNextResetDate,
  } from "$lib/webapp/traffic.js";
  import HomeMeterCard from "./HomeMeterCard.svelte";
  import { resetNote, trafficFigures } from "./meterFigures";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";

  // Used traffic and premium traffic of an active subscription. The compact home
  // shows them in its summary, so there this block draws nothing.
  let {
    home,
    compact,
    regularTrafficTopupBarClickable,
    premiumTrafficTopupBarClickable,
    openRegularTopupModal,
    openPremiumTopupModal,
    variant = "bar",
    part = "both",
    figures = false,
    language = "ru",
    t,
  }: {
    home: HomeView;
    compact: boolean;
    regularTrafficTopupBarClickable: boolean;
    premiumTrafficTopupBarClickable: boolean;
    openRegularTopupModal: VoidAction;
    openPremiumTopupModal: VoidAction;
    /** A theme's view of the traffic (homeComposition.ts): a bar, a ring or the figure left. */
    variant?: string;
    /** Both traffics (the core's own home), the regular one or the premium one. */
    part?: "both" | "regular" | "premium";
    /** The theme arranges the blocks: a large figure over the bar, and its reset in words. */
    figures?: boolean;
    language?: string;
    t: Translate;
  } = $props();

  const RESET_DETAIL_TRANSITION = { duration: 220 };
  const REGULAR_TRAFFIC_RESET_DETAIL_ID = "regular-traffic-reset-detail";
  const PREMIUM_TRAFFIC_RESET_DETAIL_ID = "premium-traffic-reset-detail";
  let regularTrafficResetOpen = $state(false);
  let premiumTrafficResetOpen = $state(false);
  const subscription = $derived(home.subscription);
  /** What is left of the limited traffic, "88 GB". */
  const left = $derived(
    formatTrafficBytes(
      Math.max(
        0,
        Number(subscription?.traffic_limit_bytes || 0) -
          Number(subscription?.traffic_used_bytes || 0)
      )
    )
  );
</script>

<!-- What the figure is a part of, at the other end of a card wide enough for both. -->
{#snippet amount(label: string, note: string)}
  <div class="home-figure-side">
    <strong>{label}</strong>
    {#if note}<small>{note}</small>{/if}
  </div>
{/snippet}

{#snippet regular()}
  {#if home.showRegularTraffic && variant === "bar" && figures}
    {const depleted = $derived(home.regularTrafficDepleted(subscription))}
    <HomeMeterCard
      part="home.traffic"
      class={home.regularTrafficCardClass(subscription)}
      title={depleted ? t("wa_home_traffic_depleted") : t("wa_home_traffic_used")}
      {...trafficFigures(subscription.traffic_used_bytes, subscription.traffic_limit_bytes, t)}
      percent={home.trafficPercent(subscription)}
      note={resetNote(
        trafficNextResetDate(subscription),
        home.trafficResetLabel(subscription),
        language,
        t
      )}
      onclick={regularTrafficTopupBarClickable ? openRegularTopupModal : undefined}
      action="open-regular-topup"
      actionLabel={t("wa_add_traffic")}
    />
  {:else if home.showRegularTraffic && variant !== "bar"}
    <Card compact class="home-figure-card" data-part="home.traffic" data-traffic-view={variant}>
      {#if regularTrafficTopupBarClickable}
        <button
          data-webapp-action="open-regular-topup"
          class="card-click-target"
          type="button"
          onclick={openRegularTopupModal}
          aria-label={t("wa_add_traffic")}
        ></button>
      {/if}
      <div class="home-figure">
        {#if variant === "ring"}
          <span
            class="home-mini-ring"
            style:--share="{home.trafficPercent(subscription)}%"
            aria-hidden="true"
          ></span>
        {/if}
        <div>
          <small>{variant === "num" ? t("wa_home_view_left") : t("wa_home_view_traffic")}</small>
          <strong>
            {variant === "num" && regularTrafficLimitVisible(subscription)
              ? left
              : `${home.trafficPercent(subscription)}%`}
          </strong>
        </div>
        {@render amount(
          home.trafficLabel(subscription),
          home.trafficResetScheduled(subscription) ? home.trafficResetLabel(subscription) : ""
        )}
      </div>
    </Card>
  {:else if home.showRegularTraffic}
    <Card compact class={home.regularTrafficCardClass(subscription)} data-part="home.traffic">
      {#if regularTrafficTopupBarClickable}
        <button
          data-webapp-action="open-regular-topup"
          class="card-click-target"
          type="button"
          onclick={openRegularTopupModal}
          aria-label={t("wa_add_traffic")}
        ></button>
      {/if}
      <div
        class="premium-server-dropdown premium-server-dropdown-inline traffic-reset-dropdown"
        data-open={regularTrafficResetOpen ? "true" : undefined}
      >
        <button
          class="traffic-summary-row premium-server-summary premium-server-trigger"
          type="button"
          aria-expanded={regularTrafficResetOpen}
          aria-controls={REGULAR_TRAFFIC_RESET_DETAIL_ID}
          onclick={() => {
            regularTrafficResetOpen = !regularTrafficResetOpen;
          }}
        >
          <span class="traffic-summary-left premium-summary-trigger">
            <span class="premium-summary-copy">
              {home.regularTrafficDepleted(subscription)
                ? t("wa_home_traffic_depleted", {}, "Traffic used up")
                : t("wa_home_traffic_used")}
              {#if home.trafficResetScheduled(subscription)}
                <span class="traffic-summary-separator" aria-hidden="true"></span>
                {home.trafficResetLabel(subscription)}
              {/if}
            </span>
            <CircleQuestionMark class="premium-server-help-icon" size={15} />
          </span>
          <strong class="traffic-summary-right">
            <span>{home.trafficLabel(subscription)}</span>
            <span class="traffic-summary-separator" aria-hidden="true"></span>
            <span>{home.trafficPercent(subscription)}%</span>
          </strong>
        </button>
        {#if regularTrafficResetOpen}
          <div
            id={REGULAR_TRAFFIC_RESET_DETAIL_ID}
            class="premium-server-list premium-server-list-dropdown traffic-reset-detail"
            transition:slide={RESET_DETAIL_TRANSITION}
          >
            <div class="traffic-reset-detail-inner">
              {#if home.trafficResetScheduled(subscription)}
                <div class="traffic-reset-date-row">
                  <small>{t("wa_traffic_next_reset_label", {}, "Next reset")}</small>
                  <strong>{home.trafficNextResetLabel(subscription)}</strong>
                </div>
              {:else}
                <div class="traffic-reset-date-row">
                  <small>{t("wa_traffic_reset_policy", {}, "Traffic reset policy")}</small>
                  <strong>{home.trafficResetLabel(subscription)}</strong>
                </div>
                <p class="traffic-reset-note">
                  {t(
                    "wa_traffic_reset_none_details",
                    {},
                    "Traffic does not reset automatically: available volume stays until you use it. If the tariff supports top-ups, you can add traffic with a separate package."
                  )}
                </p>
              {/if}
            </div>
          </div>
        {/if}
      </div>
      <LinearProgress value={home.trafficPercent(subscription)} label={t("wa_home_traffic_used")} />
    </Card>
  {/if}
{/snippet}

{#snippet premium()}
  {#if home.showPremiumTraffic && variant === "bar" && figures}
    <HomeMeterCard
      part="home.premium-traffic"
      class="traffic-card-compact premium-traffic-card{premiumTrafficTopupBarClickable
        ? ' traffic-card-clickable'
        : ''}{subscription?.premium_is_limited ? ' premium-traffic-card-limited' : ''}"
      title={home.premiumTitle(subscription)}
      {...trafficFigures(subscription.premium_used_bytes, subscription.premium_limit_bytes, t)}
      percent={home.premiumTrafficPercent(subscription)}
      note={subscription?.premium_is_limited
        ? home.premiumTrafficMetaLabel(subscription)
        : resetNote(
            premiumNextResetDate(subscription),
            home.premiumTrafficMetaLabel(subscription),
            language,
            t
          )}
      details={home.premiumServerLabels(subscription).slice(0, 8)}
      onclick={premiumTrafficTopupBarClickable ? openPremiumTopupModal : undefined}
      action="open-premium-topup"
      actionLabel={t("wa_add_traffic_premium", { target: home.premiumTitle(subscription) })}
    />
  {:else if home.showPremiumTraffic && variant !== "bar"}
    <Card
      compact
      class="home-figure-card"
      data-part="home.premium-traffic"
      data-traffic-view={variant}
    >
      {#if premiumTrafficTopupBarClickable}
        <button
          data-webapp-action="open-premium-topup"
          class="card-click-target"
          type="button"
          onclick={openPremiumTopupModal}
          aria-label={t("wa_add_traffic_premium", { target: home.premiumTitle(subscription) })}
        ></button>
      {/if}
      <div class="home-figure">
        {#if variant === "ring"}
          <span
            class="home-mini-ring"
            style:--share="{home.premiumTrafficPercent(subscription)}%"
            aria-hidden="true"
          ></span>
        {/if}
        <div>
          <small>{home.premiumTitle(subscription)}</small>
          <strong>{home.premiumTrafficPercent(subscription)}%</strong>
        </div>
        {@render amount(
          home.premiumTrafficLabel(subscription),
          home.premiumTrafficMetaLabel(subscription)
        )}
      </div>
    </Card>
  {:else if home.showPremiumTraffic}
    <Card
      compact
      data-part="home.premium-traffic"
      class={`traffic-card-compact ${premiumTrafficTopupBarClickable ? "traffic-card-clickable " : ""}premium-traffic-card${subscription?.premium_is_limited ? " premium-traffic-card-limited" : ""}`}
    >
      {#if premiumTrafficTopupBarClickable}
        <button
          data-webapp-action="open-premium-topup"
          class="card-click-target"
          type="button"
          onclick={openPremiumTopupModal}
          aria-label={t("wa_add_traffic_premium", { target: home.premiumTitle(subscription) })}
        ></button>
      {/if}
      <div
        class="premium-server-dropdown premium-server-dropdown-inline traffic-reset-dropdown"
        data-open={premiumTrafficResetOpen ? "true" : undefined}
      >
        <button
          class="traffic-summary-row premium-server-summary premium-server-trigger"
          type="button"
          aria-expanded={premiumTrafficResetOpen}
          aria-controls={PREMIUM_TRAFFIC_RESET_DETAIL_ID}
          onclick={() => {
            premiumTrafficResetOpen = !premiumTrafficResetOpen;
          }}
        >
          <span class="traffic-summary-left premium-summary-trigger">
            <span class="premium-summary-copy">
              {home.premiumTitle(subscription)}
              <span class="traffic-summary-separator" aria-hidden="true"></span>
              {home.premiumTrafficMetaLabel(subscription)}
            </span>
            <CircleQuestionMark class="premium-server-help-icon" size={15} />
          </span>
          <strong class="traffic-summary-right">
            <span>{home.premiumTrafficLabel(subscription)}</span>
            <span class="traffic-summary-separator" aria-hidden="true"></span>
            <span>{home.premiumTrafficPercent(subscription)}%</span>
          </strong>
        </button>
        {#if premiumTrafficResetOpen}
          <div
            id={PREMIUM_TRAFFIC_RESET_DETAIL_ID}
            class="premium-server-list premium-server-list-dropdown traffic-reset-detail"
            transition:slide={RESET_DETAIL_TRANSITION}
          >
            <div class="traffic-reset-detail-inner">
              <div class="traffic-reset-date-row">
                <small>{t("wa_traffic_next_reset_label", {}, "Next reset")}</small>
                <strong>{home.premiumNextResetLabel(subscription)}</strong>
              </div>
              {#if home.premiumServerLabels(subscription).length}
                <div>
                  {#each home.premiumServerLabels(subscription).slice(0, 8) as label, index (index)}
                    <span>{label}</span>
                  {/each}
                </div>
              {/if}
            </div>
          </div>
        {/if}
      </div>
      <LinearProgress
        class="premium-progress"
        value={home.premiumTrafficPercent(subscription)}
        label={home.premiumTitle(subscription)}
      />
    </Card>
  {/if}
{/snippet}

<!-- A theme's arrangement draws the regular and the premium traffic as two blocks; the
     core's own home, one. The plugins' point stays with the regular traffic. -->
{#if subscription.active && !compact}
  {#if part === "premium"}
    {@render premium()}
  {:else}
    <UserExtensionPoint target="user.home.traffic">
      {@render regular()}
      {#if part === "both"}{@render premium()}{/if}
    </UserExtensionPoint>
  {/if}
{/if}
