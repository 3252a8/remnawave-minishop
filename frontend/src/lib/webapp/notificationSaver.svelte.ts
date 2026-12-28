/**
 * Saves what may be sent to the customer (`user.notification_preferences`): the screen
 * «Notifications» and the switches of «Settings». A change shows at once and goes back when
 * the server refuses it; a press while another change is being saved does nothing, so
 * the switches never say what the server does not have.
 */
import {
  normalizeNotificationPreferences,
  type NotificationPreferences,
} from "./notificationPreferences";
import { buildAccountNotificationPreferencesPath, type ApiClient } from "./publicApi";
import type { UserProfile } from "./types";

export type NotificationSaver = {
  readonly preferences: NotificationPreferences;
  readonly busy: boolean;
  /** How the last change ended; empty before the first and while one is being saved. */
  readonly result: "saved" | "failed" | "";
  save: (next: NotificationPreferences) => Promise<void>;
};

export function createNotificationSaver(source: {
  api: () => ApiClient["api"] | undefined;
  user: () => UserProfile | undefined;
}): NotificationSaver {
  const account = () => source.user()?.id ?? null;
  /**
   * What the customer has changed here, over the data of the cabinet: data asked for before
   * the change and come after it do not take it back. Another customer has none of it.
   */
  let changed = $state.raw<{ account: unknown; preferences: NotificationPreferences } | null>(null);
  let ended = $state.raw<{ account: unknown; result: "saved" | "failed" } | null>(null);
  let busy = $state(false);
  const preferences = $derived(
    changed && changed.account === account()
      ? changed.preferences
      : normalizeNotificationPreferences(source.user()?.notification_preferences)
  );

  return {
    get preferences() {
      return preferences;
    },
    get busy() {
      return busy;
    },
    get result() {
      return ended && ended.account === account() ? ended.result : "";
    },
    async save(next) {
      if (busy) return;
      const owner = account();
      const previous = preferences;
      const api = source.api();
      changed = { account: owner, preferences: next };
      ended = null;
      if (!api) return;
      busy = true;
      try {
        const response = await api(buildAccountNotificationPreferencesPath(), {
          method: "POST",
          body: JSON.stringify(next),
        });
        if (!response?.ok) throw response;
        const saved = normalizeNotificationPreferences(response.notification_preferences);
        changed = { account: owner, preferences: saved };
        const user = source.user();
        if (user && account() === owner) user.notification_preferences = saved;
        ended = { account: owner, result: "saved" };
      } catch {
        changed = { account: owner, preferences: previous };
        ended = { account: owner, result: "failed" };
      } finally {
        busy = false;
      }
    },
  };
}
