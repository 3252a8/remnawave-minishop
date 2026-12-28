<script lang="ts">
  import { currentEndDateText } from "$lib/checkout/endDate.js";
  import type { SubscriptionView, Translate } from "$lib/webapp/types.js";

  // The tariff and its end at the other end of the core's profile on a computer, in a theme
  // that arranges «Settings». Loaded only there: the date shares its code with the purchase
  // windows, which stays out of the app's start.
  let {
    subscription,
    tariffName,
    t,
  }: { subscription: SubscriptionView; tariffName: string; t: Translate } = $props();

  const until = $derived(currentEndDateText(subscription));
</script>

<div class="settings-profile-tariff">
  <div class="settings-profile-plan">
    <strong>{tariffName || t("wa_home_subscription_active")}</strong>
    {#if until}<small>{t("wa_settings_profile_until", { date: until })}</small>{/if}
  </div>
</div>
