import { describe, expect, it, vi } from "vitest";
import { createNotificationSaver } from "./notificationSaver.svelte";
import type { ApiClient } from "./publicApi";
import type { UserProfile } from "./types";

const ON = {
  marketing_email: true,
  marketing_telegram: true,
  system_email: true,
  system_telegram: true,
};
const OFF = { ...ON, marketing_email: false };

/** A saver in a component's place, and the answers of the server given by hand. */
function setup() {
  const user = { id: 1, notification_preferences: { ...ON } } as unknown as UserProfile;
  const answers: { resolve: (value: unknown) => void; reject: (reason: unknown) => void }[] = [];
  const api = vi.fn(() => new Promise((resolve, reject) => answers.push({ resolve, reject })));
  const saver = createNotificationSaver({
    api: () => api as unknown as ApiClient["api"],
    user: () => user,
  });
  return { saver, api, answers, user };
}

describe("saving what may be sent to the customer", () => {
  it("shows a change at once and keeps what the server answered", async () => {
    const { saver, api, answers, user } = setup();
    const saved = saver.save(OFF);
    expect(saver.preferences).toEqual(OFF);
    expect(saver.busy).toBe(true);
    answers[0].resolve({ ok: true, notification_preferences: OFF });
    await saved;
    expect([saver.busy, saver.result]).toEqual([false, "saved"]);
    expect(user.notification_preferences).toEqual(OFF);
    const [, options] = api.mock.calls[0] as unknown as [string, { body: string }];
    expect(JSON.parse(options.body)).toEqual(OFF);
  });

  it("goes back and says so when the server refuses or does not answer", async () => {
    for (const end of ["refused", "lost"] as const) {
      const { saver, answers, user } = setup();
      const saved = saver.save(OFF);
      if (end === "refused") answers[0].resolve({ ok: false });
      else answers[0].reject(new Error("offline"));
      await saved;
      expect(saver.preferences).toEqual(ON);
      expect([saver.busy, saver.result]).toEqual([false, "failed"]);
      expect(user.notification_preferences).toEqual(ON);
    }
  });

  it("takes no second change while one is being saved", async () => {
    const { saver, api, answers } = setup();
    const saved = saver.save(OFF);
    await saver.save({ ...ON, system_email: false });
    expect(saver.preferences).toEqual(OFF);
    expect(api).toHaveBeenCalledTimes(1);
    answers[0].resolve({ ok: true, notification_preferences: OFF });
    await saved;
    expect(saver.preferences).toEqual(OFF);
  });
});
