<script lang="ts">
  import { visibleReferralLinks } from "$lib/webapp/referralLinks.js";
  import { referralStats } from "$lib/webapp/referralStats.js";
  import type { ReferralBonusListMode } from "$lib/webapp/themeStyle.js";
  import type {
    CopyTextAction,
    ReferralBonusDetail,
    ReferralState,
    Translate,
  } from "$lib/webapp/types.js";
  import LinkActions from "./LinkActions.svelte";
  import ReferralBonusList from "./ReferralBonusList.svelte";
  import ReferralInvite from "./ReferralInvite.svelte";
  import ReferralOffer from "./ReferralOffer.svelte";
  import ReferralRoad from "./ReferralRoad.svelte";
  import ReferralTerms from "./ReferralTerms.svelte";
  import { referralWords } from "./referralView";

  // The referral programme as a view of a theme (layout.bonuses): one card of a few groups —
  // what is promised, the action, who came and what was received, the terms.
  let {
    view,
    referral,
    details,
    welcomeDays,
    once,
    listMode,
    folded,
    joined = false,
    inTelegram = false,
    brand,
    saveChoice,
    copyText,
    language,
    t,
  }: {
    view: string;
    referral: ReferralState;
    details: readonly ReferralBonusDetail[];
    welcomeDays: number;
    once: boolean;
    /** How the theme lists the terms (`referral_bonus_list`, `referral_bonus_fold`). */
    listMode: ReferralBonusListMode;
    folded: boolean;
    joined?: boolean;
    /** The cabinet is open in Telegram: the bot's link comes first there. */
    inTelegram?: boolean;
    brand: string;
    saveChoice: (choice: "days" | "balance") => Promise<boolean>;
    copyText: CopyTextAction;
    language: string;
    t: Translate;
  } = $props();

  const links = $derived.by(() => {
    const all = visibleReferralLinks(referral).map(({ id, url }) => ({
      id,
      url,
      label: t(`wa_referral_link_${id}`),
    }));
    return inTelegram ? all.reverse() : all;
  });
  let chosen = $state("");
  const link = $derived((links.find(({ id }) => id === chosen) ?? links[0])?.url ?? "");
  const stats = $derived(referralStats(referral));
  const words = $derived(
    referralWords({ referral, details, stats, welcomeDays, once }, { t, language })
  );
  const totals = $derived(referral.received_reward_totals);
  const byTariff = $derived(details.some((detail) => Array.isArray(detail.details)));
</script>

{#snippet actions()}
  <LinkActions {links} about="referral" {copyText} onchoose={(id) => (chosen = id)} {t} />
{/snippet}
{#snippet list()}
  <ReferralBonusList {details} {referral} mode={listMode} nested {language} {t} />
{/snippet}
{#snippet terms()}
  <ReferralTerms
    list={details.length ? list : null}
    {byTariff}
    {folded}
    choice={String(referral.reward_choice || "")}
    {saveChoice}
    {t}
  />
{/snippet}

{#if view === "road"}
  <ReferralRoad {words} {totals} {actions} {terms} {language} {t} />
{:else if view === "invite"}
  <ReferralInvite {words} {totals} {link} {brand} {actions} {terms} {language} {t} />
{:else}
  <ReferralOffer {words} {totals} {joined} {actions} {terms} {language} {t} />
{/if}
