import type { BroadcastState } from "./broadcastStore.svelte";

type Translate = (key: string, values?: Record<string, unknown>, fallback?: string) => string;

export type PluginChannel = { key: string; label: string; label_key?: string | null };

export function pluginChannels(value: unknown): PluginChannel[] {
  if (!Array.isArray(value)) return [];
  return value.filter(
    (row): row is PluginChannel =>
      typeof row?.key === "string" &&
      /^[a-z][a-z0-9_-]*:[a-z][a-z0-9_-]*$/.test(row.key) &&
      typeof row.label === "string" &&
      Boolean(row.label) &&
      (row.label_key == null || typeof row.label_key === "string")
  );
}

export function channelLabel(key: string, plugins: PluginChannel[], at: Translate): string {
  if (key === "telegram") return at("broadcast_channel_telegram", {}, "Telegram");
  if (key === "email") return at("broadcast_channel_email", {}, "Email");
  const plugin = plugins.find((item) => item.key === key);
  return plugin?.label_key ? at(plugin.label_key, {}, plugin.label) : plugin?.label || key;
}

export function channelStats(value: unknown): Record<string, { sent: number; failed: number }> {
  if (!value || typeof value !== "object") return {};
  return Object.fromEntries(
    Object.entries(value).map(([key, stats]) => [
      key,
      { sent: Number(stats?.sent) || 0, failed: Number(stats?.failed) || 0 },
    ])
  );
}

export function channelsForPayload(snapshot: BroadcastState): string[] {
  const channels: string[] = [];
  if (snapshot.broadcastTelegramEnabled) channels.push("telegram");
  if (
    snapshot.broadcastEmailEnabled &&
    (!snapshot.broadcastEmailAvailabilityKnown || snapshot.broadcastEmailAvailable)
  ) {
    channels.push("email");
  }
  return [...channels, ...snapshot.broadcastSelectedPlugins];
}
