<script lang="ts">
  import { Fingerprint, Gift, Mail } from "$components/ui/icons.js";
  import { AttentionDot } from "$components/ui/index.js";
  import Badge from "$components/ui/badge.svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import ProviderLogo from "./auth/ProviderLogo.svelte";
  import { authProviderName } from "$lib/webapp/authHelpers";
  import {
    loginMethodRewardText,
    subscriptionRewardDays,
    type LoginMethodLink,
    type LoginMethodReward,
  } from "$lib/webapp/rewardPresentation";
  import type { Translate, VoidAction } from "$lib/webapp/types";
  import type { HomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import HomeBannerClose from "./HomeBannerClose.svelte";

  type Props = {
    rewards?: LoginMethodReward[];
    referral?: { days: number; busy: boolean; claim: VoidAction };
    link: LoginMethodLink;
    language: string;
    t: Translate;
    dismissals: HomeBannerDismissals;
  };
  let { rewards = [], referral, link, language, t, dismissals }: Props = $props();
  const first = $derived(
    rewards.find(
      (reward) => reward.status === "available" && (!referral || reward.method === "telegram")
    )
  );
  const needsBrowser = $derived(first ? link.needsBrowser(first.method) : false);
  const bannerKey = $derived(`reward:${referral ? "referral" : (first?.method ?? "login")}`);
  const linkLabel = $derived.by(() => {
    if (!first) return "";
    if (needsBrowser) return t("wa_external_oauth_open_browser");
    if (first.method === "email") return t("wa_settings_link_email_action");
    if (first.method === "passkey") return t("wa_login_reward_add_passkey");
    return t("wa_login_reward_link_method", { method: authProviderName(first.method, t) });
  });
</script>

{#snippet providerMark(method: string)}
  {#if method === "email"}
    <Mail size={16} />
  {:else if method === "passkey"}
    <Fingerprint size={16} />
  {:else if method === "telegram"}
    <ProviderLogo provider="telegram" size={26} bare />
  {:else}
    <ProviderLogo provider={method} size={18} />
  {/if}
{/snippet}

{#if (first || referral) && dismissals.isVisible(bannerKey)}
  <Card compact class="home-login-reward-card trial-card" data-part="home.reward">
    <div class="reward-offer">
      <div class="trial-card-head">
        <Gift size={22} aria-hidden="true" />
        <h2>
          {t(
            referral ? "wa_referral_welcome_telegram_required_title" : "wa_login_reward_offer_title"
          )}
        </h2>
      </div>
      <HomeBannerClose {dismissals} {bannerKey} {t} />
      <div class="reward-benefits">
        {#if referral}
          <div>
            <Badge variant="success" wrap>
              {subscriptionRewardDays(referral.days, t, language)}
              · {t("wa_login_reward_referral_signup")}
            </Badge>
          </div>
        {/if}
        {#if first}
          <div>
            <Badge variant="success" wrap>
              {loginMethodRewardText(first, t, language)}
              {#if referral && first.method === "telegram"}· {t("wa_login_reward_for_linking")}{/if}
            </Badge>
            {#if first.requires_purchase}
              <small>{t("wa_login_reward_purchase_timing")}</small>
            {/if}
          </div>
        {/if}
      </div>
      {#if referral}
        <Button
          variant="outline"
          class="wide trial-card-action settings-telegram-link-btn reward-link-action attention-wrap"
          disabled={referral.busy}
          onclick={referral.claim}
        >
          <AttentionDot />
          {@render providerMark("telegram")}
          {t("wa_referral_link_telegram_and_claim")}
        </Button>
      {:else if first}
        <Button
          variant="outline"
          class="wide trial-card-action reward-link-action attention-wrap"
          disabled={link.busy}
          onclick={() => link.start(first.method)}
        >
          <AttentionDot />
          {@render providerMark(first.method)}
          {linkLabel}
        </Button>
      {/if}
      {#if link.status}<small role="status">{link.status}</small>{/if}
    </div>
  </Card>
{/if}

<style>
  :global(.home-login-reward-card) {
    position: relative;
  }
  .reward-offer .trial-card-head {
    padding-inline-end: 30px;
  }
  .reward-offer,
  .reward-benefits > div {
    display: grid;
    min-width: 0;
    gap: 6px;
  }
  .reward-offer {
    gap: var(--role-space-2, 8px);
  }
  .reward-benefits {
    display: flex;
    flex-wrap: wrap;
    align-items: start;
    gap: 6px 8px;
  }
  .reward-benefits :global([data-slot="badge"]) {
    justify-self: start;
    line-height: 1.3;
  }
  h2 {
    margin: 0;
    font-size: 1rem;
  }
  small {
    color: var(--muted);
  }
  .reward-offer :global(button) {
    white-space: normal;
  }
  .reward-offer :global(.reward-link-action) {
    border-color: var(--accent);
  }
</style>
