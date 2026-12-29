<script lang="ts">
  import { Input } from "$components/ui/index.js";
  import { Switch } from "$components/ui/primitives.js";
  import { settingsFieldAnchorKey, type AdminSettingField } from "$lib/admin/settingsSections";
  import SettingsCard from "./SettingsCard.svelte";
  import { getSettingsPage } from "./settingsPage.svelte";

  // Events for the administrators' chat: what is sent and to which topic, in one table.
  let { fields, rare }: { fields: readonly AdminSettingField[]; rare: AdminSettingField[] } =
    $props();

  const EVENTS = [
    ["new_users", "LOG_NEW_USERS", "LOG_NEW_USERS_THREAD_ID"],
    ["payments", "LOG_PAYMENTS", "LOG_PAYMENTS_THREAD_ID"],
    ["payment_failures", "LOG_PAYMENT_FAILURES", ""],
    ["support", "LOG_SUPPORT", "LOG_SUPPORT_THREAD_ID"],
    ["promo", "LOG_PROMO_ACTIVATIONS", "LOG_PROMO_ACTIVATIONS_THREAD_ID"],
    ["trial", "LOG_TRIAL_ACTIVATIONS", "LOG_TRIAL_ACTIVATIONS_THREAD_ID"],
    ["suspicious", "LOG_SUSPICIOUS_ACTIVITY", "LOG_SUSPICIOUS_ACTIVITY_THREAD_ID"],
    ["admin_actions", "LOG_ADMIN_ACTIONS", ""],
    ["partner", "", "LOG_PARTNER_THREAD_ID"],
    ["panel_sync", "", "LOG_PANEL_SYNC_THREAD_ID"],
  ] as const;

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  const byKey = $derived(new Map(fields.map((field) => [field.key, field])));
  const rows = $derived(
    EVENTS.map(([id, toggle, topic]) => ({
      id,
      toggle: byKey.get(toggle),
      topic: byKey.get(topic),
    })).filter((row) => row.toggle || row.topic)
  );
  /** An event the table does not know yet keeps a row of its own above it. */
  const other = $derived.by(() => {
    const shown = new Set(rows.flatMap((row) => [row.toggle?.key, row.topic?.key]));
    return fields.filter((field) => !shown.has(field.key));
  });
</script>

<SettingsCard id="journal" title={at("settings_block_journal")} fields={other} {rare} />
<section class="settings-card">
  <table class="settings-table journal">
    <thead>
      <tr>
        <th scope="col">{at("settings_journal_event")}</th>
        <th scope="col">{at("settings_journal_send")}</th>
        <th scope="col">{at("settings_journal_topic")}</th>
      </tr>
    </thead>
    <tbody>
      {#each rows as { id, toggle, topic } (id)}
        {const name = $derived(at(`settings_journal_${id}`))}
        <tr>
          <th scope="row">
            {name}
            {#if id === "payment_failures"}<small>{at("settings_journal_payment_topic")}</small
              >{/if}
          </th>
          <td data-settings-anchor={toggle && settingsFieldAnchorKey(toggle.key)}>
            {#if toggle}
              <Switch.Root
                class="admin-switch-root"
                aria-label={name}
                checked={Boolean(tools.value(toggle))}
                onCheckedChange={(checked) => tools.setBool(toggle, checked)}
                ><Switch.Thumb class="admin-switch-thumb" /></Switch.Root
              >
            {/if}
          </td>
          <td
            class="journal-topic"
            data-settings-anchor={topic && settingsFieldAnchorKey(topic.key)}
          >
            {#if topic}
              <Input
                class="input"
                type="number"
                step="1"
                min={topic.min ?? undefined}
                aria-label={`${at("settings_journal_topic")}: ${name}`}
                placeholder={at("settings_journal_common")}
                value={tools.inputValue(topic)}
                oninput={tools.input(topic)}
              />
            {/if}
          </td>
        </tr>
      {/each}
    </tbody>
  </table>
</section>

<style>
  .journal th small {
    display: block;
    color: var(--admin-muted);
    font-size: 12px;
    font-weight: 400;
  }
  .journal-topic {
    width: 128px;
  }
</style>
