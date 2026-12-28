<script lang="ts">
  import {
    BONUSES_REGISTRY,
    screenCells,
    screenSpacingStyle,
    type ThemeScreenLayout,
  } from "$lib/webapp/screenLayout";
  import type { BonusesBlock } from "$lib/theme/screensComposition";
  import type { ComposedCell } from "$lib/theme/composition";
  import { innerWidth } from "svelte/reactivity/window";
  import ScreenComposition from "../ScreenComposition.svelte";
  import { Settings } from "$components/ui/icons.js";
  import { formatMinorMoney } from "$lib/webapp/formatters.js";
  import { subscriptionRewardDays } from "$lib/webapp/rewardPresentation";
  import Button from "$components/ui/button.svelte";
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";
  import GiftBox from "../gifts/GiftBox.svelte";
  import GiftEntry from "../gifts/GiftEntry.svelte";
  import GiftLine from "../gifts/GiftLine.svelte";
  import { ChevronDown, Gift } from "$components/ui/icons.js";
  import { slide } from "svelte/transition";

  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import LinkQrDialog from "$components/patterns/webapp/LinkQrDialog.svelte";
  import Card from "$components/ui/card.svelte";
  import { StatusMessage } from "$components/patterns/webapp/index.js";
  import { visibleReferralLinks, type ReferralLinkEntry } from "$lib/webapp/referralLinks.js";
  import { formatReceivedSince, referralStats } from "$lib/webapp/referralStats.js";
  import { trackLinkedSubsection } from "$lib/webapp/linkedSubsectionScroll.js";
  import { previewCustomer } from "$lib/webapp/builderPreview.svelte";
  import { giftState } from "$lib/webapp/gifts.svelte.js";
  import { previewGifts } from "$lib/webapp/previewCustomer";
  import {
    GIFT_CHECKOUT_PATH,
    inviteSubsectionFromPath,
    stripRoutePrefix,
    withRoutePrefix,
  } from "$lib/webapp/routes.js";
  import PromoActivationCard from "../PromoActivationCard.svelte";
  import ReferralBonusList from "../bonuses/ReferralBonusList.svelte";
  import ReferralChoice from "../bonuses/ReferralChoice.svelte";
  import ReferralViews from "../bonuses/ReferralViews.svelte";
  import type {
    CopyTextAction,
    ReferralBonusDetail,
    ReferralState,
    StringAction,
    Translate,
    VoidAction,
  } from "$lib/webapp/types.js";
  import type { ReferralBonusListMode } from "$lib/webapp/themeStyle.js";

  type Props = {
    applyPromo?: VoidAction;
    clearPromoFieldError?: VoidAction;
    copyText?: CopyTextAction;
    promoBusy?: boolean;
    promoCode?: string;
    promoFieldError?: string;
    promoIsError?: boolean;
    promoStatus?: string;
    referral?: ReferralState;
    language: string;
    giftsEnabled?: boolean;
    referralProgramEnabled?: boolean;
    referralBonusDetails?: ReferralBonusDetail[];
    referralBonusListMode?: ReferralBonusListMode;
    referralBonusListCollapsible?: boolean;
    /** The theme's order of the blocks (`layout.bonuses`); null for the core's. */
    bonusesLayout?: ThemeScreenLayout["bonuses"];
    telegramMiniAppContext?: boolean;
    brandTitle?: string;
    saveRewardChoice?: (choice: "days" | "balance") => Promise<boolean>;
    referralOneBonusPerReferee?: boolean;
    referralWelcomeBonusDays?: number;
    routePrefix?: string;
    setPromoCode?: StringAction;
    t?: Translate;
  };

  let {
    referral = {},
    language,
    giftsEnabled = false,
    referralProgramEnabled = true,
    referralBonusDetails = [],
    referralBonusListMode = "plain",
    referralBonusListCollapsible = true,
    bonusesLayout = null,
    telegramMiniAppContext = false,
    brandTitle = "",
    saveRewardChoice = async () => false,
    referralOneBonusPerReferee = false,
    referralWelcomeBonusDays = 0,
    routePrefix = "",
    promoBusy = false,
    promoCode = "",
    promoFieldError = "",
    promoIsError = false,
    promoStatus = "",
    applyPromo = () => {},
    setPromoCode = () => {},
    clearPromoFieldError = () => {},
    copyText = async () => {},
    t = (key) => key,
  }: Props = $props();
  // A computer has the menu as a rail beside the content (webapp.css, 1024 px).
  const wide = $derived((innerWidth.current ?? 0) >= 1024);
  /** The theme leaves no gap between the blocks. */
  const joined = $derived(bonusesLayout?.spacing.gap === 0);
  const cells = $derived(screenCells(bonusesLayout, BONUSES_REGISTRY, wide));

  const usesTariffBonusSummaries = $derived(
    referralBonusDetails.some((bonus) => Array.isArray(bonus.details))
  );
  const referralLinks = $derived(visibleReferralLinks(referral));
  const stats = $derived(referralStats(referral));
  const gifts = $derived(previewGifts(giftState.gifts, previewCustomer.state));
  const totals = $derived(referral?.received_reward_totals);
  const welcomePremium = $derived(Number(referral?.welcome_premium_gb || 0));
  const PERIOD_BONUS_LIST_ID = "referral-bonus-period-list";
  const PERIOD_BONUS_LIST_TRANSITION = { duration: 220 };
  let periodBonusListOpen = $state(false);
  let qrLink = $state<ReferralLinkEntry | null>(null);
  let editingChoice = $state(false);
  const moneyText = (minor: number, currency: string) => formatMinorMoney(minor, currency);
  function scrollToLinkedSubsection(content: HTMLElement) {
    if (stripRoutePrefix(window.location.pathname, routePrefix) === GIFT_CHECKOUT_PATH) {
      const url = new URL(window.location.href);
      url.pathname = withRoutePrefix("/invite/gifts", routePrefix);
      for (const key of ["startapp", "start_param", "tgWebAppStartParam"]) {
        if (url.searchParams.get(key)?.toLowerCase() === "page_gift-new")
          url.searchParams.delete(key);
      }
      window.history.replaceState(window.history.state, "", url);
      if (giftsEnabled && !giftState.open && !giftState.token) giftState.purchaseRequested = true;
    }
    const getSubsection = () => inviteSubsectionFromPath(window.location.pathname, routePrefix);
    return trackLinkedSubsection(
      content,
      () => Boolean(getSubsection()),
      () => {
        const subsection = getSubsection();
        return subsection ? content.querySelector(`#invite-${subsection}`) : null;
      }
    );
  }
</script>

<main
  class="content with-nav"
  style={screenSpacingStyle(bonusesLayout?.spacing)}
  {@attach scrollToLinkedSubsection}
>
  {#snippet giftsBlock(variant: string)}
    <UserExtensionPoint target="user.invite.gifts">
      {#if variant === "card"}<GiftEntry id="invite-gifts" {gifts} {t} />
      {:else if giftState.enabled || gifts.length || giftState.token || giftState.pending}
        {const View = $derived(variant === "line" ? GiftLine : GiftBox)}
        <View
          id="invite-gifts"
          {gifts}
          {joined}
          inTelegram={telegramMiniAppContext}
          {copyText}
          {language}
          {t}
        />
      {/if}
    </UserExtensionPoint>
  {/snippet}
  {#snippet codesBlock(variant: string)}
    <UserExtensionPoint target="user.invite.codes">
      <PromoActivationCard
        id="invite-codes"
        view={variant}
        {promoCode}
        {promoFieldError}
        {promoBusy}
        {promoIsError}
        {promoStatus}
        {applyPromo}
        {setPromoCode}
        {clearPromoFieldError}
        {t}
      />
    </UserExtensionPoint>
  {/snippet}
  {#snippet bonusList(nested: boolean)}
    <ReferralBonusList
      details={referralBonusDetails}
      {referral}
      mode={referralBonusListMode}
      {nested}
      {language}
      {t}
    />
  {/snippet}
  {#snippet referralsBlock(variant: string)}
    <UserExtensionPoint target="user.invite.referrals">
      {#if referralProgramEnabled}<section id="invite-referrals" class="referral-program-shell">
          <div class="referral-program-content">
            {#if variant !== "card"}
              <ReferralViews
                view={variant}
                {referral}
                details={referralBonusDetails}
                welcomeDays={referralWelcomeBonusDays}
                once={referralOneBonusPerReferee}
                listMode={referralBonusListMode}
                folded={referralBonusListCollapsible}
                {joined}
                inTelegram={telegramMiniAppContext}
                brand={brandTitle}
                saveChoice={saveRewardChoice}
                {copyText}
                {language}
                {t}
              />
            {:else}
              <Card data-part="invite.bonus" class="bonus-card">
                <ScreenHeading
                  level={2}
                  title={t("wa_referral_bonus_overview_title")}
                  subtitle={referralOneBonusPerReferee ? t("wa_referral_bonus_once_note") : ""}
                >
                  {#snippet icon()}<Gift />{/snippet}
                  {#snippet actions()}
                    {#if referral.reward_choice}
                      <Button
                        variant="icon"
                        size="icon"
                        aria-label={t("wa_referral_choice_settings")}
                        title={t("wa_referral_choice_settings")}
                        onclick={() => (editingChoice = true)}
                      >
                        <Settings size={18} />
                      </Button>
                    {/if}
                  {/snippet}
                </ScreenHeading>
                {#if referral.reward_choice}
                  <p class="referral-choice-summary"
                    >{t("wa_referral_current_choice", {
                      mode:
                        referral.reward_choice === "balance"
                          ? t("wa_referral_choice_balance")
                          : t("wa_referral_choice_days"),
                    })}</p
                  >
                  {#if editingChoice}
                    <ReferralChoice
                      choice={referral.reward_choice}
                      onconfirm={saveRewardChoice}
                      onclose={() => (editingChoice = false)}
                      {t}
                    />
                  {/if}
                {/if}
                <dl class="referral-stats">
                  <div class="referral-stat">
                    <dt>{t("wa_referral_stats_invited")}</dt>
                    <dd>{stats.invited}</dd>
                  </div>
                  <div class="referral-stat">
                    <dt>{t("wa_referral_stats_paid")}</dt>
                    <dd>{stats.paid}</dd>
                  </div>
                  {#if Number(totals?.regular_bytes) > 0}
                    <div class="referral-stat">
                      <dt>{t("wa_referral_regular_received")}</dt>
                      <dd
                        >{t("wa_referral_gb_amount", {
                          gb: Number(totals?.regular_bytes) / 1024 ** 3,
                        })}</dd
                      >
                    </div>
                  {/if}
                  {#if Number(totals?.premium_bytes) > 0}
                    <div class="referral-stat">
                      <dt>{t("wa_referral_premium_received")}</dt>
                      <dd
                        >{t("wa_referral_gb_amount", {
                          gb: Number(totals?.premium_bytes) / 1024 ** 3,
                        })}</dd
                      >
                    </div>
                  {/if}
                  {#each Object.entries(totals?.balance || {}).filter(([, minor]) => Number(minor) > 0) as [currency, minor] (currency)}
                    <div class="referral-stat">
                      <dt>{t("wa_referral_received_balance")}</dt>
                      <dd>{moneyText(Number(minor), currency)}</dd>
                    </div>
                  {/each}
                  {#if stats.received}
                    <div class="referral-stat">
                      <dt>
                        {stats.received.since
                          ? t("wa_referral_stats_received_since", {
                              date: formatReceivedSince(stats.received.since),
                            })
                          : t("wa_referral_stats_received")}
                      </dt>
                      <dd>{subscriptionRewardDays(stats.received.days, t, language)}</dd>
                    </div>
                  {/if}
                </dl>
                <div>
                  <h3 class="card-heading">{t("wa_referral_link_title")}</h3>
                  {#if referralLinks.length}
                    <div class="referral-link-list">
                      {#each referralLinks as link (link.id)}
                        <div class="referral-link-item">
                          <small class="referral-link-label">{t(link.labelKey)}</small>
                          <CopyLinkField
                            value={link.url}
                            inputLabel={t(link.labelKey)}
                            copyLabel={t("wa_copy")}
                            qrLabel={t("wa_referral_qr_show")}
                            oncopy={(value) => copyText(value, t("wa_link_copied"))}
                            onqr={() => (qrLink = link)}
                          />
                        </div>
                      {/each}
                    </div>
                  {:else}
                    <CopyLinkField
                      inputLabel={t("wa_copy_link_label")}
                      copyLabel={t("wa_copy")}
                      unavailableLabel={t("wa_link_unavailable")}
                    />
                  {/if}
                </div>
                {#if referralBonusDetails.length || referralWelcomeBonusDays > 0 || welcomePremium > 0}
                  <div class="referral-bonus-list">
                    {#if welcomePremium > 0}
                      <div class="referral-bonus-row">
                        <strong>{t("wa_referral_bonus_registration_title")}</strong>
                        <small>{t("wa_reward_premium_traffic", { gb: welcomePremium })}</small>
                      </div>
                    {:else if referralWelcomeBonusDays > 0}
                      <div class="referral-bonus-row">
                        <strong>{t("wa_referral_bonus_registration_title")}</strong>
                        <small
                          >{t("wa_referral_traffic_referee", {
                            parts: subscriptionRewardDays(referralWelcomeBonusDays, t, language),
                          })}</small
                        >
                      </div>
                    {/if}
                    {#if referralBonusDetails.length && referralBonusListCollapsible}
                      <div
                        class="referral-bonus-disclosure"
                        data-open={periodBonusListOpen ? "true" : undefined}
                      >
                        <button
                          class="referral-bonus-summary"
                          type="button"
                          aria-expanded={periodBonusListOpen}
                          aria-controls={PERIOD_BONUS_LIST_ID}
                          onclick={() => (periodBonusListOpen = !periodBonusListOpen)}
                        >
                          <span
                            >{t(
                              usesTariffBonusSummaries
                                ? "wa_referral_bonus_depends_on_tariff"
                                : "wa_referral_bonus_paid_intro"
                            )}</span
                          >
                          <ChevronDown class="referral-bonus-chev" size={16} />
                        </button>
                        {#if periodBonusListOpen}
                          <div
                            id={PERIOD_BONUS_LIST_ID}
                            class="referral-bonus-detail"
                            transition:slide={PERIOD_BONUS_LIST_TRANSITION}
                          >
                            <div class="referral-bonus-detail-inner">
                              {@render bonusList(true)}
                            </div>
                          </div>
                        {/if}
                      </div>
                    {:else if referralBonusDetails.length}
                      <p class="referral-bonus-intro"
                        >{t(
                          usesTariffBonusSummaries
                            ? "wa_referral_bonus_depends_on_tariff"
                            : "wa_referral_bonus_paid_intro"
                        )}</p
                      >
                      {@render bonusList(false)}
                    {/if}
                  </div>
                {:else}
                  <StatusMessage>{t("wa_referral_bonus_not_configured")}</StatusMessage>
                {/if}
              </Card>
            {/if}
          </div>
        </section>{/if}
    </UserExtensionPoint>
  {/snippet}
  <!-- The theme's arrangement of the blocks (layout.bonuses); the core's without one. -->
  {#snippet block(cell: ComposedCell<BonusesBlock>)}
    {#if cell.type === "gifts"}{@render giftsBlock(
        cell.variant
      )}{:else if cell.type === "codes"}{@render codesBlock(
        cell.variant
      )}{:else}{@render referralsBlock(cell.variant)}{/if}
  {/snippet}
  <ScreenComposition
    {cells}
    composed={Boolean(bonusesLayout)}
    {block}
    data-screen="bonuses"
    data-align={bonusesLayout?.align || undefined}
    {joined}
  />
</main>

<LinkQrDialog
  open={qrLink !== null}
  link={qrLink?.url ?? ""}
  title={t("wa_referral_qr_title")}
  description={t("wa_referral_qr_description")}
  caption={qrLink ? t(qrLink.labelKey) : ""}
  alt={t("wa_referral_qr_alt")}
  closeLabel={t("wa_close")}
  onclose={() => (qrLink = null)}
  {t}
/>

<style>
  .referral-choice-summary {
    margin: 0;
    font-size: 13px;
    color: var(--muted);
  }
  .referral-stat dd {
    overflow-wrap: normal;
  }
</style>
