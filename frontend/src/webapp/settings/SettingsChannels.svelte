<script lang="ts">
  import NotificationPreferenceSwitch from "$components/patterns/NotificationPreferenceSwitch.svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { Check, Gift } from "$components/ui/icons.js";
  import type { NotificationSaver } from "$lib/webapp/notificationSaver.svelte";
  import { loginMethodRewardText } from "$lib/webapp/rewardPresentation";
  import type { UserProfile } from "$lib/webapp/types.js";
  import type { AccountView } from "./accountFacts";
  import SettingsRows from "./SettingsRows.svelte";
  import { notificationKey, type ChannelId, type NotificationKind } from "./settingsState";
  import WayLogo from "./WayLogo.svelte";

  // «Channels»: Telegram and the email side by side — whose account it is, whether it opens
  // the cabinet and what comes to it. One that is not linked offers to link it.
  let {
    facts,
    go,
    user,
    saver,
    language,
    linkBusy,
    linkStatus,
    t,
  }: AccountView & {
    user: UserProfile;
    saver: NotificationSaver;
    language: string;
    linkBusy: boolean;
    linkStatus: string;
  } = $props();

  const KINDS: readonly NotificationKind[] = ["system", "marketing"];
  const isChannel = (id: string): id is ChannelId => id === "telegram" || id === "email";
  const columns = $derived(facts.ways.filter((way) => isChannel(way.id)));
  const others = $derived(facts.ways.filter((way) => !isChannel(way.id)));
  const addressOf = (id: string) =>
    id === "email"
      ? String(user.email || "")
      : user.username
        ? `@${user.username}`
        : `ID ${user.telegram_id ?? ""}`;
  /** The letters go to another address than the one that signs in. */
  const lettersTo = $derived(
    user.notification_email && user.notification_email !== user.email
      ? String(user.notification_email)
      : ""
  );
  const rewardOf = (id: string) => {
    const reward = user.login_method_rewards?.find(
      ({ method, status }) => method === id && status === "available"
    );
    return reward ? loginMethodRewardText(reward, t, language) : "";
  };
  function toggle(kind: NotificationKind, id: ChannelId, on: boolean) {
    void saver.save({ ...saver.preferences, [notificationKey(kind, id)]: on });
  }
</script>

{#snippet marks()}
  {#if others.length}
    <span class="settings-ways">
      {#each others as way (way.id)}
        <WayLogo
          id={way.id}
          size={30}
          linked={way.linked}
          label={`${way.name}: ${t(way.linked ? "wa_settings_way_linked" : "wa_settings_way_free")}`}
        />
      {/each}
    </span>
  {/if}
{/snippet}

<div class="settings-channels">
  <div class="settings-channels-grid" data-columns={columns.length}>
    {#each columns as way (way.id)}
      {const id = $derived(way.id as ChannelId)}
      {const writes = $derived(Boolean(facts.preferences) && facts.channels.includes(id))}
      <Card
        data-part="settings.group"
        class={way.linked ? "settings-channel" : "settings-channel is-free"}
        data-channel={id}
      >
        <div class="settings-channel-head">
          <WayLogo {id} size={44} linked={way.linked} />
          {#if way.linked}
            <span class="settings-channel-ok"><Check size={15} />{t("wa_settings_way_opens")}</span>
          {/if}
        </div>
        <div class="settings-channel-who">
          <strong>{way.name}</strong>
          {#if way.linked}<span title={addressOf(id)}>{addressOf(id)}</span>
          {:else}<p>{t(`wa_settings_channel_${id}_why`)}</p>{/if}
          {#if !way.linked && rewardOf(id)}
            <p class="settings-fact is-good"><Gift size={16} /><span>{rewardOf(id)}</span></p>
          {/if}
        </div>
        {#if writes}
          <div class="settings-channel-switches" role="group" aria-label={way.name}>
            {#if id === "email" && lettersTo}
              <span class="settings-channel-to"
                >{t("wa_settings_letters_to", { address: lettersTo })}</span
              >
            {/if}
            {#each KINDS as kind (kind)}
              {const name = $derived(t(`wa_settings_notify_${kind}`))}
              <div class="settings-channel-switch">
                <span aria-hidden="true">{name}</span>
                <!-- Pressed while a change is being saved it stays as it is (notificationSaver);
                     a switch turned off for that time would lose the focus of the keyboard. -->
                <NotificationPreferenceSwitch
                  checked={saver.preferences[notificationKey(kind, id)]}
                  busy={saver.busy}
                  ariaLabel={`${way.name}: ${name}`}
                  onCheckedChange={(on) => toggle(kind, id, on)}
                />
              </div>
            {/each}
          </div>
        {/if}
        {#if !way.linked}
          <Button
            variant={facts.advice?.id === id ? "default" : "secondary"}
            disabled={linkBusy}
            data-webapp-action={`link-${id}`}
            onclick={() => go.link(id)}>{t("wa_settings_link")}</Button
          >
        {/if}
      </Card>
    {/each}
    <Card data-part="settings.group" class="settings-values settings-channels-rest">
      <SettingsRows {facts} {go} ways={marks} {t} />
    </Card>
  </div>
  <p class="settings-channels-error" role="alert">
    {#if saver.result === "failed"}{t("wa_notification_preferences_save_failed")}
    {:else if linkStatus}{linkStatus}{/if}
  </p>
</div>
