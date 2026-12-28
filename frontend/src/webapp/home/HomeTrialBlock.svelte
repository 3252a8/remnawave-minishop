<script lang="ts">
  import { AttentionDot, Button } from "$components/ui/index.js";
  import Card from "$components/ui/card.svelte";
  import { Gift, Send } from "$components/ui/icons.js";
  import type { HomeView } from "$lib/webapp/homeView.svelte";
  import type { Translate, VoidAction } from "$lib/webapp/types.js";

  // The trial offer, while there is no active subscription.
  let {
    home,
    trialBusy,
    linkTelegramBusy,
    activateTrial,
    linkTelegramAndActivateTrial,
    goSecurity,
    t,
  }: {
    home: HomeView;
    trialBusy: boolean;
    linkTelegramBusy: boolean;
    activateTrial: VoidAction;
    linkTelegramAndActivateTrial: VoidAction;
    goSecurity: VoidAction;
    t: Translate;
  } = $props();
</script>

{#if !home.subscription.active}
  {#if home.trialOfferAvailable}
    <Card class="trial-card trial-offer-card" data-part="home.trial">
      <div class="trial-card-head">
        <Gift size={22} />
        <span>
          <strong>{t("wa_trial_offer_title", {}, "Start with a grace period")}</strong>
          <small>{t("wa_trial_title")}</small>
        </span>
      </div>
      <p class="trial-card-description">
        {home.trialPaymentEnabled
          ? t(
              "wa_trial_offer_paid_description",
              { duration: home.trialDurationLabel(), traffic: home.trialTrafficLabel() },
              "Pay once to activate {duration} of trial access with {traffic}."
            )
          : t(
              "wa_trial_offer_description",
              { duration: home.trialDurationLabel(), traffic: home.trialTrafficLabel() },
              "Activate a trial: {duration} of access and {traffic} available to download for free."
            )}
      </p>
      <div class="trial-card-facts">
        <span>
          <small>{t("wa_trial_duration_label", {}, "Duration")}</small>
          <strong>{home.trialDurationLabel()}</strong>
        </span>
        <span>
          <small>{t("wa_trial_download_traffic_label", {}, "Available to download")}</small>
          <strong>{home.trialTrafficLabel()}</strong>
        </span>
      </div>
      <Button class="wide trial-card-action" onclick={activateTrial} disabled={trialBusy}>
        <Gift size={18} />
        {home.trialPaymentEnabled
          ? t("wa_trial_pay_and_activate", {}, "Pay and activate")
          : t("wa_trial_try_free", {}, "Try for free")}
      </Button>
    </Card>
  {:else if home.trialRequiresOauth}
    <Card class="trial-card trial-offer-card" data-part="home.trial">
      <div class="trial-card-head">
        <Gift size={22} />
        <span>
          <strong>
            {home.trialRequiresTelegram
              ? t("wa_trial_telegram_required_title", {}, "Link Telegram to start trial")
              : t("wa_trial_oauth_required_title", {}, "Link an account to start trial")}
          </strong>
          <small>{t("wa_trial_title")}</small>
        </span>
      </div>
      <p class="trial-card-description">
        {home.trialRequiresTelegram
          ? t(
              "wa_trial_telegram_required_description",
              { duration: home.trialDurationLabel(), traffic: home.trialTrafficLabel() },
              "To activate a {duration} trial with {traffic}, link Telegram first."
            )
          : t(
              "wa_trial_oauth_required_description",
              { duration: home.trialDurationLabel(), traffic: home.trialTrafficLabel() },
              "To activate a {duration} trial with {traffic}, link Telegram or another available login provider first."
            )}
      </p>
      <div class="trial-card-facts">
        <span>
          <small>{t("wa_trial_duration_label", {}, "Duration")}</small>
          <strong>{home.trialDurationLabel()}</strong>
        </span>
        <span>
          <small>{t("wa_trial_download_traffic_label", {}, "Available to download")}</small>
          <strong>{home.trialTrafficLabel()}</strong>
        </span>
      </div>
      {#if home.trialRequiresTelegram}
        <Button
          class="wide trial-card-action settings-telegram-link-btn attention-wrap"
          variant="telegram"
          onclick={linkTelegramAndActivateTrial}
          disabled={linkTelegramBusy || trialBusy}
        >
          <AttentionDot />
          <Send size={18} />
          {t("wa_trial_link_telegram_and_activate", {}, "Link and activate")}
        </Button>
      {:else}
        <Button class="wide trial-card-action attention-wrap" onclick={goSecurity}>
          <AttentionDot />
          {t("wa_trial_choose_oauth_provider", {}, "Choose login provider")}
        </Button>
      {/if}
    </Card>
  {/if}
{/if}
