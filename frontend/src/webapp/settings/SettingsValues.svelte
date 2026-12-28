<script lang="ts">
  import Card from "$components/ui/card.svelte";
  import { capital } from "$lib/webapp/capital.js";
  import type { AccountView } from "./accountFacts";
  import SettingsRows from "./SettingsRows.svelte";
  import { enabledChannels, wayWord, type NotificationKind } from "./settingsState";

  // «Values»: the rows of the account with what is set now at their end.
  let { facts, go, t }: AccountView = $props();

  const linked = $derived(facts.ways.filter((way) => way.linked));
  const words = (ids: readonly string[]) =>
    ids.map((id) => wayWord(id, facts.ways.find((way) => way.id === id)?.name ?? "Telegram", t));
  /** Two ways by their names, more by their number. */
  const security = $derived(
    linked.length > 1 && linked.length < 3
      ? capital(words(linked.map((way) => way.id)).join(", "))
      : facts.waysText
  );
  const where = (kind: NotificationKind) =>
    facts.preferences
      ? words(enabledChannels(facts.preferences, facts.channels, kind)).join(", ")
      : "";
  const notifications = $derived.by(() => {
    const [system, news] = [where("system"), where("marketing")];
    const off = t("wa_settings_notify_off");
    if (system === news) return [capital(system || off)];
    return [capital(system || off), t("wa_settings_notify_news", { where: news || off })];
  });
</script>

<Card data-part="settings.group" class="settings-values">
  <SettingsRows
    {facts}
    {go}
    security={{ text: facts.adviceShort || security, warn: Boolean(facts.adviceShort) }}
    {notifications}
    {t}
  />
</Card>
