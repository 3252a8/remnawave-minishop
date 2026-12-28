<script lang="ts">
  import type { ApiClient } from "$lib/webapp/publicApi";
  import type { HomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import { parseMaintenanceAppearance } from "$lib/webapp/bannerAppearance";
  import type { ServerStatusStore } from "$lib/webapp/stores/serverStatusStore.svelte";
  import type { SubscriptionView, Translate, VoidAction } from "$lib/webapp/types.js";
  import HomeAnnouncement from "../HomeAnnouncement.svelte";
  import HomeAnnouncements from "../HomeAnnouncements.svelte";
  import MaintenanceAnnouncements from "../MaintenanceAnnouncements.svelte";
  import TelegramNotificationsBanner from "../TelegramNotificationsBanner.svelte";

  // The banners of the home screen: the offer to turn on notifications, the shop's
  // announcements, maintenance notices and the grace period.
  let {
    api,
    account,
    language,
    dismissals,
    subscription,
    telegramNotificationsNeedPrompt,
    telegramNotificationsStartLink,
    telegramNotificationsStatus,
    openTelegramNotificationsBot,
    openCheckoutPromo,
    serverStatusShowOnHome,
    statusStore,
    t,
  }: {
    api?: ApiClient["api"];
    account: string;
    language: string;
    dismissals: HomeBannerDismissals;
    subscription: SubscriptionView;
    telegramNotificationsNeedPrompt: boolean;
    telegramNotificationsStartLink: string;
    telegramNotificationsStatus: string;
    openTelegramNotificationsBot: VoidAction;
    openCheckoutPromo?: (code: string, planId: string | null) => void;
    serverStatusShowOnHome: boolean;
    statusStore: ServerStatusStore;
    t: Translate;
  } = $props();
</script>

{#if telegramNotificationsNeedPrompt}
  <TelegramNotificationsBanner
    {dismissals}
    startLink={telegramNotificationsStartLink}
    status={telegramNotificationsStatus}
    onOpenBot={openTelegramNotificationsBot}
    {t}
  />
{/if}
<HomeAnnouncements {api} {account} {language} {dismissals} {t} onaction={openCheckoutPromo} />
{#if serverStatusShowOnHome}<MaintenanceAnnouncements
    status={statusStore.data}
    {language}
    {dismissals}
    {t}
  />{/if}
{#if subscription.grace_until}
  {const style = $derived(parseMaintenanceAppearance(subscription.grace_banner_appearance))}
  <HomeAnnouncement
    title={t("wa_grace_title")}
    body={t("wa_subscription_grace_message", {
      date: new Date(String(subscription.grace_until)).toLocaleString(language, {
        dateStyle: "medium",
        timeStyle: "short",
      }),
    })}
    {...style}
  />
{/if}
