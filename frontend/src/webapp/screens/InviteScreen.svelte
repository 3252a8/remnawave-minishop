<script lang="ts">
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";
  import GiftEntry from "../gifts/GiftEntry.svelte";
  import { ChevronDown, CircleQuestionMark, Gift } from "$components/ui/icons.js";
  import { slide } from "svelte/transition";

  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import LinkQrDialog from "$components/patterns/webapp/LinkQrDialog.svelte";
  import Card from "$components/ui/card.svelte";
  import { StatusMessage } from "$components/patterns/webapp/index.js";
  import { visibleReferralLinks, type ReferralLinkEntry } from "$lib/webapp/referralLinks.js";
  import { formatReceivedSince, referralStats } from "$lib/webapp/referralStats.js";
  import { trackLinkedSubsection } from "$lib/webapp/linkedSubsectionScroll.js";
  import { inviteSubsectionFromPath } from "$lib/webapp/routes.js";
  import PromoActivationCard from "../PromoActivationCard.svelte";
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
    referralProgramEnabled?: boolean;
    referralBonusDetails?: ReferralBonusDetail[];
    referralBonusListMode?: ReferralBonusListMode;
    referralOneBonusPerReferee?: boolean;
    referralWelcomeBonusDays?: number;
    routePrefix?: string;
    setPromoCode?: StringAction;
    t?: Translate;
  };

  let {
    referral = {},
    referralProgramEnabled = true,
    referralBonusDetails = [],
    referralBonusListMode = "plain",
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

  const tariffBonusSummaries = $derived(
    referralBonusDetails.filter((bonus) => Array.isArray(bonus.details))
  );
  const periodBonusDetails = $derived(
    referralBonusDetails.filter((bonus) => !Array.isArray(bonus.details))
  );
  const usesTariffBonusSummaries = $derived(tariffBonusSummaries.length > 0);
  const referralLinks = $derived(visibleReferralLinks(referral));
  const stats = $derived(referralStats(referral));
  const totals = $derived(referral?.received_reward_totals);
  const welcomePremium = $derived(Number(referral?.welcome_premium_gb || 0));
  const periodBonusListCollapsible = $derived(referralBonusListMode !== "plain");
  // Mirrors the traffic reset disclosure in HomeScreen.svelte: the theme picks
  // the default state, the reader can still expand and collapse it by hand.
  const PERIOD_BONUS_LIST_ID = "referral-bonus-period-list";
  const PERIOD_BONUS_LIST_TRANSITION = { duration: 220 };
  let periodBonusListOpen = $state(false);
  let qrLink = $state<ReferralLinkEntry | null>(null);
    });
  }
  function scrollToLinkedSubsection(content: HTMLElement) {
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

  $effect(() => {
    periodBonusListOpen = referralBonusListMode === "expanded";
  });

  function daysRange(minDays: unknown, maxDays: unknown): string {
    return t("wa_referral_bonus_range_days", {
      min: Number(minDays || 0),
      max: Number(maxDays || 0),
    });
  }
</script>

<main class="content with-nav" {@attach scrollToLinkedSubsection}>
  <UserExtensionPoint target="user.invite.gifts">
    <GiftEntry id="invite-gifts" {t} full />
  </UserExtensionPoint>
  <UserExtensionPoint target="user.invite.codes">
    <PromoActivationCard
      id="invite-codes"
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
    {/each}
  {/snippet}
  {#snippet periodBonusRows(nested = false)}
    {#each periodBonusDetails as bonus, index (bonus.id || `${bonus.tariff_key || "legacy"}:${bonus.months || index}`)}
      <div class={nested ? "referral-bonus-row referral-bonus-row-nested" : "referral-bonus-row"}>
        <strong>{bonus.title || `${bonus.months || "?"}`}</strong>
        <small
          >{t("wa_referral_bonus_you_days", {
            days: Number(bonus.inviter_days || 0),
          })}</small
        >
        <small
          >{t("wa_referral_bonus_friend_days", {
            days: Number(bonus.friend_days || 0),
          })}</small
        >
      </div>
    {/each}
  {/snippet}
  {#snippet tariffBonusRows()}
    {#each tariffBonusSummaries as tariffBonus, index (tariffBonus.id || `tariff:${tariffBonus.tariff_key || index}`)}
      <details class="referral-tariff-dropdown" open={referralBonusListMode === "expanded"}>
        <summary class="referral-tariff-summary">
          <span class="referral-tariff-copy">
            <strong
              >{Array.isArray(tariffBonus.tariff_names) && tariffBonus.tariff_names.length > 1
                ? tariffBonus.tariff_names.join(", ")
                : tariffBonus.title || tariffBonus.tariff_name}</strong
            >
            {#if Array.isArray(tariffBonus.tariff_names) && tariffBonus.tariff_names.length > 1}
              <small>{t("wa_referral_bonus_shared_terms")}</small>
            {/if}
            <small>
              {t("wa_referral_bonus_you_range", {
                range: daysRange(tariffBonus.inviter_min_days, tariffBonus.inviter_max_days),
              })}
            </small>
            <small>
              {t("wa_referral_bonus_friend_range", {
                range: daysRange(tariffBonus.friend_min_days, tariffBonus.friend_max_days),
              })}
            </small>
          </span>
          <CircleQuestionMark class="premium-server-help-icon" size={16} />
        </summary>
        <div class="referral-tariff-details">
          <div class="referral-tariff-detail-list">
            {#each tariffBonus.details || [] as bonus, detailIndex (bonus.id || `${tariffBonus.tariff_key || index}:${bonus.months || detailIndex}`)}
              <div class="referral-bonus-row referral-bonus-row-nested">
                <strong>{bonus.title || `${bonus.months || "?"}`}</strong>
                <small
                  >{t("wa_referral_bonus_you_days", {
                    days: Number(bonus.inviter_days || 0),
                  })}</small
                >
                <small
                  >{t("wa_referral_bonus_friend_days", {
                    days: Number(bonus.friend_days || 0),
                  })}</small
                >
              </div>
            {/each}
          </div>
        </div>
      </details>
    {/each}
  {/snippet}
  <UserExtensionPoint target="user.invite.referrals">
    {#if referralProgramEnabled}<section id="invite-referrals" class="referral-program-shell">
        <div class="referral-program-content">
          <Card class="bonus-card">
            <ScreenHeading
              level={2}
              title={t("wa_referral_bonus_overview_title")}
              subtitle={referralOneBonusPerReferee ? t("wa_referral_bonus_once_note") : ""}
            >
              {#snippet icon()}<Gift />{/snippet}
            </ScreenHeading>
            <dl class="referral-stats">
              <div class="referral-stat">
                <dt>{t("wa_referral_stats_invited")}</dt>
                <dd>{stats.invited}</dd>
              </div>
              <div class="referral-stat">
                <dt>{t("wa_referral_stats_paid")}</dt>
                <dd>{stats.paid}</dd>
              </div>
                <div class="referral-stat">
                </div>
              {/if}
              {#if stats.received}
                <div class="referral-stat">
                  <dt>
                    {stats.received.since
                      ? t("wa_referral_stats_received_since", {
                          date: formatReceivedSince(stats.received.since),
                        })
                      : t("wa_referral_stats_received")}
                  </dt>
                  <dd>{t("wa_referral_stats_received_days", { days: stats.received.days })}</dd>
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
                      >{t("wa_referral_bonus_friend_days", {
                        days: referralWelcomeBonusDays,
                      })}</small
                    >
                  </div>
                {/if}
                {#if referralBonusDetails.length && periodBonusListCollapsible}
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
                          {#if usesTariffBonusSummaries}
                            {@render tariffBonusRows()}
                          {:else}
                            {@render periodBonusRows(true)}
                          {/if}
                        </div>
                      </div>
                    {/if}
                  </div>
                {:else if usesTariffBonusSummaries}
                  <p class="referral-bonus-intro">{t("wa_referral_bonus_depends_on_tariff")}</p>
                  {@render tariffBonusRows()}
                {:else if periodBonusDetails.length}
                  <p class="referral-bonus-intro">{t("wa_referral_bonus_paid_intro")}</p>
                  {@render periodBonusRows()}
                {/if}
              </div>
            {:else}
              <StatusMessage>{t("wa_referral_bonus_not_configured")}</StatusMessage>
            {/if}
          </Card>
        </div>
      </section>{/if}
  </UserExtensionPoint>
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
