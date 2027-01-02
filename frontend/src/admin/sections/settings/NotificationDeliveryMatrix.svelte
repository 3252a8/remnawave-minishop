<script lang="ts" module>
  /** A kind of automatic message: its switch for Telegram and for email. */
  const ROWS = [
    [
      "payments",
      "USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED",
      "USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED",
    ],
    [
      "subscriptions",
      "SUBSCRIPTION_NOTIFICATIONS_ENABLED",
      "SUBSCRIPTION_EMAIL_NOTIFICATIONS_ENABLED",
    ],
    [
      "traffic",
      "USER_NOTIFICATION_TRAFFIC_TELEGRAM_ENABLED",
      "USER_NOTIFICATION_TRAFFIC_EMAIL_ENABLED",
    ],
    [
      "devices",
      "USER_NOTIFICATION_DEVICES_TELEGRAM_ENABLED",
      "USER_NOTIFICATION_DEVICES_EMAIL_ENABLED",
    ],
    [
      "device_activity",
      "USER_NOTIFICATION_DEVICE_ACTIVITY_TELEGRAM_ENABLED",
      "USER_NOTIFICATION_DEVICE_ACTIVITY_EMAIL_ENABLED",
    ],
    [
      "device_limit",
      "USER_NOTIFICATION_DEVICE_LIMIT_TELEGRAM_ENABLED",
      "USER_NOTIFICATION_DEVICE_LIMIT_EMAIL_ENABLED",
    ],
    [
      "limits",
      "TORRENT_BLOCKER_TELEGRAM_NOTIFICATIONS_ENABLED",
      "TORRENT_BLOCKER_EMAIL_NOTIFICATIONS_ENABLED",
    ],
    [
      "support",
      "USER_NOTIFICATION_SUPPORT_TELEGRAM_ENABLED",
      "USER_NOTIFICATION_SUPPORT_EMAIL_ENABLED",
    ],
    [
      "referrals",
      "USER_NOTIFICATION_REFERRALS_TELEGRAM_ENABLED",
      "USER_NOTIFICATION_REFERRALS_EMAIL_ENABLED",
    ],
  ] as const;
  /** The settings the table takes: the rest of the card are rows. */
  export const DELIVERY_KEYS: ReadonlySet<string> = new Set(
    ROWS.flatMap(([, telegram, email]) => [telegram, email])
  );
</script>

<script lang="ts">
  import { Checkbox } from "$components/ui/index.js";
  import { RotateCcw, Undo2 } from "$components/ui/icons.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { settingsFieldAnchorKey, type AdminSettingField } from "$lib/admin/settingsSections";
  import { getSettingsPage } from "./settingsPage.svelte";

  // What customers hear about and where: one table in place of two switches a kind.
  let { fields }: { fields: readonly AdminSettingField[] } = $props();

  const { tools } = getSettingsPage();
  const at = $derived(tools.at);
  const byKey = $derived(new Map(fields.map((field) => [field.key, field])));
</script>

<table class="settings-table delivery">
  <thead>
    <tr>
      <th scope="col">{at("notification_delivery_type")}</th>
      <th scope="col">{at("notification_delivery_telegram")}</th>
      <th scope="col">{at("notification_delivery_email")}</th>
    </tr>
  </thead>
  <tbody>
    {#each ROWS as [id, telegram, email] (id)}
      {const name = $derived(at(`notification_delivery_category_${id}`))}
      <tr>
        <th scope="row">{name}<small>{at(`notification_delivery_category_${id}_hint`)}</small></th>
        {#each [telegram, email] as key (key)}
          {const field = $derived(byKey.get(key))}
          {const change = $derived(tools.dirty(key))}
          {const channel = $derived(key === telegram ? "telegram" : "email")}
          <td data-settings-anchor={settingsFieldAnchorKey(key)} tabindex="-1">
            {#if field}
              <span class="delivery-channel">
                <Checkbox
                  checked={Boolean(tools.value(field))}
                  ariaLabel={`${name} · ${at(`notification_delivery_${channel}`)}`}
                  onCheckedChange={(checked) => tools.setBool(field, checked)}
                />
                {#if change || tools.overridden(field)}
                  {const label = $derived(
                    at(change ? "settings_undo_hint" : "settings_as_env_hint")
                  )}
                  <AdminButton
                    size="icon"
                    variant="ghost"
                    class="delivery-back"
                    data-setting-back={change ? "undo" : "env"}
                    title={label}
                    aria-label={`${label}: ${name} · ${at(`notification_delivery_${channel}`)}`}
                    onclick={() => (change ? tools.undo(field) : tools.reset(field))}
                    >{#if change}<Undo2 size={14} />{:else}<RotateCcw size={13} />{/if}</AdminButton
                  >
                {/if}
              </span>
            {/if}
          </td>
        {/each}
      </tr>
    {/each}
  </tbody>
</table>

<style>
  .delivery th small {
    display: block;
    color: var(--admin-muted);
    font-size: 12.5px;
    font-weight: 400;
    line-height: 1.4;
  }
  .delivery :is(thead th, td):not(:first-child) {
    width: 92px;
  }
  .delivery-channel {
    display: inline-flex;
    align-items: center;
    gap: 2px;
  }
  .delivery :global(.delivery-back) {
    width: 28px;
    height: 28px;
    color: var(--admin-muted);
  }
  @media (max-width: 560px) {
    .delivery :is(thead th, td):not(:first-child) {
      width: 76px;
    }
  }
</style>
