<script lang="ts">
  import { authProviderName } from "$lib/webapp/authHelpers.js";
  import { createNotificationSaver } from "$lib/webapp/notificationSaver.svelte";
  import type { ApiClient } from "$lib/webapp/publicApi.js";
  import type { LoginMethodLink } from "$lib/webapp/rewardPresentation";
  import type { Translate, UserProfile } from "$lib/webapp/types.js";
  import type { AccountActions, AccountFacts } from "./accountFacts";
  import SettingsChannels from "./SettingsChannels.svelte";
  import SettingsPanel from "./SettingsPanel.svelte";
  import SettingsValues from "./SettingsValues.svelte";
  import {
    loginAdvice,
    loginWays,
    notificationChannels,
    waysCount,
    wayWord,
    type PlanFact,
  } from "./settingsState";

  // «Account» as a view of a theme: every row of the core's list says its state here. «A
  // panel» — tiles, «Values» — rows with what is set at their end, «Channels» — Telegram
  // and the email side by side with their switches.
  let {
    variant,
    api,
    user,
    authProviders,
    emailAuthEnabled,
    notificationsEnabled,
    attention,
    plan,
    planSaid,
    language,
    loginMethodLink,
    go,
    t,
  }: {
    variant: "panel" | "values" | "channels";
    api?: ApiClient["api"];
    user: UserProfile;
    authProviders: readonly string[];
    emailAuthEnabled: boolean;
    notificationsEnabled: boolean;
    attention: boolean;
    plan: PlanFact;
    planSaid: boolean;
    language: string;
    loginMethodLink?: LoginMethodLink;
    go: Omit<AccountActions, "link">;
    t: Translate;
  } = $props();

  const saver = createNotificationSaver({ api: () => api, user: () => user });
  const ways = $derived(
    loginWays(user, authProviders, emailAuthEnabled).map((way) => ({
      ...way,
      name: authProviderName(way.id, t),
    }))
  );
  const advice = $derived(loginAdvice(ways));
  const adviceText = $derived.by(() => {
    if (!advice) return "";
    if (advice.id !== "safe") return t(`wa_settings_advice_${advice.id}`);
    if (advice.way === "email") return t("wa_settings_safe_email");
    const way = wayWord(advice.way, authProviderName(advice.way, t), t);
    return t("wa_settings_safe_way", { way });
  });
  const facts = $derived<AccountFacts>({
    ways,
    waysText: waysCount(ways.filter((way) => way.linked).length, t, language),
    advice,
    adviceText,
    adviceShort: advice && advice.id !== "safe" ? t(`wa_settings_advice_${advice.id}_short`) : "",
    attention,
    preferences: notificationsEnabled ? saver.preferences : null,
    channels: notificationChannels(user, emailAuthEnabled),
    plan,
    planSaid,
  });
  const actions = $derived<AccountActions>({
    ...go,
    // The linking of «Security» itself; without it the customer is taken there.
    link: (way) => (loginMethodLink ? loginMethodLink.start(way) : go.security()),
  });
</script>

{#if variant === "panel"}
  <SettingsPanel {facts} go={actions} {t} />
{:else if variant === "values"}
  <SettingsValues {facts} go={actions} {t} />
{:else}
  <SettingsChannels
    {facts}
    go={actions}
    {user}
    {saver}
    {language}
    linkBusy={Boolean(loginMethodLink?.busy)}
    linkStatus={loginMethodLink?.status ?? ""}
    {t}
  />
{/if}
