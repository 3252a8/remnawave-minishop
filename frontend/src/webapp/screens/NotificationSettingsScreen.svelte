<script lang="ts">
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import { Megaphone } from "$components/ui/icons.js";
  import Card from "$components/ui/card.svelte";
  import NotificationPreferencesPanel from "$components/patterns/NotificationPreferencesPanel.svelte";
  import { createNotificationSaver } from "$lib/webapp/notificationSaver.svelte";
  import type { ApiClient } from "$lib/webapp/publicApi.js";
  import type { Translate, UserProfile, VoidAction } from "$lib/webapp/types.js";

  type Props = {
    api?: ApiClient["api"];
    emailAuthEnabled?: boolean;
    goSettings?: VoidAction;
    t?: Translate;
    user?: UserProfile;
  };

  let {
    api = undefined,
    emailAuthEnabled = true,
    goSettings = () => {},
    t = (key) => key,
    user = {},
  }: Props = $props();

  const preferencesDescription = $derived(
    emailAuthEnabled
      ? t(
          "wa_notification_preferences_hint",
          {},
          "Choose separately what may be sent to your email and Telegram."
        )
      : t(
          "wa_notification_preferences_telegram_hint",
          {},
          "Choose what may be sent to your Telegram account."
        )
  );

  const saver = createNotificationSaver({ api: () => api, user: () => user });
  const notificationPreferencesStatus = $derived(
    saver.result === "saved"
      ? t("wa_notification_preferences_saved", {}, "Notification preferences saved")
      : saver.result === "failed"
        ? t(
            "wa_notification_preferences_save_failed",
            {},
            "Could not save notification preferences"
          )
        : ""
  );
</script>

<main class="content with-nav security-screen">
  <Card class="security-overview-card">
    <ScreenHeading
      title={t("wa_notification_preferences_title", {}, "Notifications")}
      subtitle={preferencesDescription}
      back={{ label: t("wa_back"), onclick: goSettings, railItem: true }}
    >
      {#snippet icon()}<Megaphone />{/snippet}
    </ScreenHeading>
  </Card>

  <NotificationPreferencesPanel
    preferences={saver.preferences}
    telegramOnly={!emailAuthEnabled}
    disabled={saver.busy}
    title={t("wa_notification_preferences_delivery_title", {}, "Delivery settings")}
    description=""
    marketingLabel={t("wa_notification_preferences_marketing", {}, "News and offers")}
    marketingHint={t(
      "wa_notification_preferences_marketing_hint",
      {},
      "Announcements, promotions and broadcast campaigns"
    )}
    systemLabel={t("wa_notification_preferences_system", {}, "System notifications")}
    systemHint={t(
      "wa_notification_preferences_system_hint",
      {},
      "Payments, subscription expiration and renewal, traffic and devices"
    )}
    emailLabel={t("wa_notification_preferences_email", {}, "Email")}
    telegramLabel={t("wa_notification_preferences_telegram", {}, "Telegram")}
    note={notificationPreferencesStatus ||
      t(
        "wa_notification_preferences_direct_note",
        {},
        "Personal administrator messages, security messages and support replies are always delivered."
      )}
    onChange={saver.save}
  />
</main>
