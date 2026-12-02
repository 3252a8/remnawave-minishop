import { render } from "svelte/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { asBroadcastChannels } from "$lib/admin/stores/broadcastChannels";
import { createBroadcastStore, type BroadcastStore } from "$lib/admin/stores/broadcastStore.svelte";
import UserMessageComposerCard from "./UserMessageComposerCard.svelte";

const context = vi.hoisted(() => ({ store: null as BroadcastStore | null }));
vi.mock("$lib/admin/context", () => ({
  getBroadcastStore: () => context.store,
  getAdminApi: () => vi.fn(),
  getAdminApiBlob: () => vi.fn(),
}));

const at = (key: string, _params?: Record<string, unknown>, fallback?: string) => fallback || key;

beforeEach(() => {
  context.store = createBroadcastStore({ api: vi.fn(), onToast: vi.fn(), at });
});

const DELIVERABLE_WEB_PUSH = {
  active_subscriptions: 1,
  enabled: true,
  can_deliver: true,
  unavailable_reason: null,
};

describe("user message delivery", () => {
  it.each([true, false])("shows the discovered Web Push channel (available: %s)", (available) => {
    context.store!.updateField({
      broadcastChannels: asBroadcastChannels([
        {
          name: "push",
          label_key: "broadcast_channel_push",
          fallback_label: "Web Push",
          available,
          reason: available ? "" : "push_disabled",
          supports_push_preview: true,
        },
      ]),
    });
    const html = render(UserMessageComposerCard, {
      props: { at, userId: 42, webPush: DELIVERABLE_WEB_PUSH },
    }).body;
    expect(html).toContain('id="user-message-channel-push"');
    expect(html).toContain("Web Push");
    const pushCheckbox = html.match(/<button[^>]*id="user-message-channel-push"[^>]*>/)?.[0];
    expect(pushCheckbox).toBeTruthy();
    expect(pushCheckbox?.includes("disabled")).toBe(!available);
    if (available) {
      expect(html).toContain("Plain text to subscribed devices");
    } else {
      expect(html).not.toContain("Plain text to subscribed devices");
    }
  });

  it.each([
    [
      "no subscriptions",
      {
        active_subscriptions: 0,
        enabled: true,
        can_deliver: false,
        unavailable_reason: "no_subscriptions",
      },
      false,
      "No subscribed devices",
    ],
    [
      "disabled by user",
      {
        active_subscriptions: 1,
        enabled: false,
        can_deliver: false,
        unavailable_reason: "disabled_by_user",
      },
      false,
      "Disabled by user",
    ],
    [
      "user banned",
      {
        active_subscriptions: 1,
        enabled: true,
        can_deliver: false,
        unavailable_reason: "user_banned",
      },
      true,
      "User is banned",
    ],
    ["missing webPush payload", null, false, "No subscribed devices"],
  ])(
    "disables Web Push when unavailable for this user (%s)",
    (_label, webPush, isBanned, expectedHint) => {
      context.store!.updateField({
        broadcastChannels: asBroadcastChannels([
          {
            name: "push",
            label_key: "broadcast_channel_push",
            fallback_label: "Web Push",
            available: true,
            reason: "",
            supports_push_preview: true,
          },
        ]),
      });
      const html = render(UserMessageComposerCard, {
        props: { at, userId: 42, webPush, isBanned },
      }).body;
      const pushCheckbox = html.match(/<button[^>]*id="user-message-channel-push"[^>]*>/)?.[0];
      expect(pushCheckbox).toBeTruthy();
      expect(pushCheckbox?.includes("disabled")).toBe(true);
      expect(html).toContain(expectedHint);
      expect(html).not.toContain("Plain text to subscribed devices");
    }
  );

  it("renders structured copy stacks for delivery channels and disabled hints", () => {
    const html = render(UserMessageComposerCard, {
      props: { at, userId: 42, hasTelegram: false, hasEmail: true },
    }).body;
    expect(html).toContain("admin-check-copy");
    expect(html).toContain("admin-check-title");
    expect(html).toContain("No linked account");
    expect(html).not.toContain("No linked address");
  });
});
