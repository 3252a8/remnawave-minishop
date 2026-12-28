<script lang="ts">
  import { CircleQuestionMark } from "$components/ui/icons.js";
  import { formatMinorMoney } from "$lib/webapp/formatters.js";
  import { subscriptionRewardDays } from "$lib/webapp/rewardPresentation";
  import type { ReferralBonusListMode } from "$lib/webapp/themeStyle.js";
  import type { ReferralBonusDetail, ReferralState, Translate } from "$lib/webapp/types.js";

  // The terms of the referral programme row by row: every tariff with its periods, or the
  // periods of the only one. The core's card and the views of a theme show the same rows.
  let {
    details,
    referral,
    mode = "plain",
    nested = false,
    language,
    t,
  }: {
    details: readonly ReferralBonusDetail[];
    referral: ReferralState;
    mode?: ReferralBonusListMode;
    /** The periods of the only tariff stand inside another card. */
    nested?: boolean;
    language: string;
    t: Translate;
  } = $props();

  const tariffBonusSummaries = $derived(details.filter((bonus) => Array.isArray(bonus.details)));
  const periodBonusDetails = $derived(details.filter((bonus) => !Array.isArray(bonus.details)));

  function moneyText(minor: number, currency: string) {
    return formatMinorMoney(minor, currency);
  }
  type RewardRole = "inviter" | "referee";
  type PeriodRewardTerms = {
    inviter_days?: number;
    friend_days?: number;
    inviter_balance_minor?: number | null;
    referee_balance_minor?: number | null;
    traffic?: unknown;
  };
  type RewardLine = { id: string; text: string };
  const REWARD_ROLES: readonly RewardRole[] = ["inviter", "referee"];

  // "You: …" / "Friend: …". The bot wraps all of a person's terms in the same keys.
  function roleLine(role: RewardRole, text: string): string {
    return t(`wa_referral_traffic_${role}`, { parts: text });
  }
  function trafficText(value: unknown, role: RewardRole): string {
    if (!value || typeof value !== "object") return "";
    const terms = Object.entries(value).find(([key]) => key === role)?.[1];
    if (!terms || typeof terms !== "object") return "";
    const regular = "regular_gb" in terms ? Number(terms.regular_gb) : 0;
    const premium = "premium_gb" in terms ? Number(terms.premium_gb) : 0;
    const regularText = regular ? t("wa_reward_regular_traffic", { gb: regular }) : "";
    const premiumText = premium ? t("wa_reward_premium_traffic", { gb: premium }) : "";
    if (!regularText && !premiumText) return "";
    const amount =
      regularText && premiumText
        ? t("wa_referral_traffic_both", { regular: regularText, premium: premiumText })
        : regularText || premiumText;
    const mode =
      "permanent" in terms && terms.permanent
        ? t("wa_reward_mode_permanent")
        : t("wa_reward_mode_carry");
    return `${amount}, ${mode}`;
  }
  function cashText(bonus: PeriodRewardTerms, role: RewardRole): string {
    if (role === "inviter") {
      const minor = Number(bonus.inviter_balance_minor);
      return referral.reward_currency && minor
        ? t("wa_referral_cash_alternative", {
            amount: moneyText(minor, referral.reward_currency),
          })
        : "";
    }
    const currency = referral.referee_reward_currency;
    const minor = Number(bonus.referee_balance_minor);
    return typeof currency === "string" && currency && minor > 0
      ? t("wa_referral_friend_cash", { amount: moneyText(minor, currency) })
      : "";
  }
  // One person at a time, each in the order days, traffic, money.
  function rewardLines(bonus: PeriodRewardTerms): RewardLine[] {
    return REWARD_ROLES.flatMap((role) => {
      const days = Number((role === "inviter" ? bonus.inviter_days : bonus.friend_days) || 0);
      const lines: RewardLine[] = [
        {
          id: `${role}:days`,
          text: roleLine(role, subscriptionRewardDays(days, t, language)),
        },
      ];
      const traffic = trafficText(bonus.traffic, role);
      if (traffic) lines.push({ id: `${role}:traffic`, text: roleLine(role, traffic) });
      const cash = cashText(bonus, role);
      if (cash) lines.push({ id: `${role}:cash`, text: roleLine(role, cash) });
      return lines;
    });
  }

  function daysRange(minDays: unknown, maxDays: unknown): string {
    return t("wa_referral_bonus_range_days", {
      min: Number(minDays || 0),
      max: Number(maxDays || 0),
    });
  }
</script>

{#snippet rewardTerms(bonus: PeriodRewardTerms)}
  {#each rewardLines(bonus) as line (line.id)}
    <small>{line.text}</small>
  {/each}
{/snippet}
{#snippet periodBonusRows()}
  {#each periodBonusDetails as bonus, index (bonus.id || `${bonus.tariff_key || "legacy"}:${bonus.months || index}`)}
    <div class={nested ? "referral-bonus-row referral-bonus-row-nested" : "referral-bonus-row"}>
      <strong>{bonus.title || `${bonus.months || "?"}`}</strong>
      {@render rewardTerms(bonus)}
    </div>
  {/each}
{/snippet}
{#snippet tariffBonusRows()}
  {#each tariffBonusSummaries as tariffBonus, index (tariffBonus.id || `tariff:${tariffBonus.tariff_key || index}`)}
    {#if mode === "list"}
      <!-- «As a list» (theme token): every tariff with its terms in sight, nothing to open. -->
      <div class="referral-tariff-dropdown is-list" data-bonus-list="list">
        <div class="referral-tariff-summary">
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
        </div>
        <div class="referral-tariff-details">
          <div class="referral-tariff-detail-list">
            {#each tariffBonus.details || [] as bonus, detailIndex (bonus.id || `${tariffBonus.tariff_key || index}:${bonus.months || detailIndex}`)}
              <div class="referral-bonus-row referral-bonus-row-nested">
                <strong>{bonus.title || `${bonus.months || "?"}`}</strong>
                {@render rewardTerms(bonus)}
              </div>
            {/each}
          </div>
        </div>
      </div>
    {:else}
      <details class="referral-tariff-dropdown" open={mode === "expanded"}>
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
                {@render rewardTerms(bonus)}
              </div>
            {/each}
          </div>
        </div>
      </details>
    {/if}
  {/each}
{/snippet}

{#if tariffBonusSummaries.length}
  {@render tariffBonusRows()}
{:else}
  {@render periodBonusRows()}
{/if}
