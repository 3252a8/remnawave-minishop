import { describe, expect, it, vi } from "vitest";
import {
  CHECKOUT_EDITOR_SETTING_KEYS,
  changesClassicLayout,
  createCheckoutStoreSettings,
} from "./checkoutStoreSettings.svelte.js";
import type { SettingsStore } from "./stores/settingsStore";

function settings(values: Record<string, unknown>) {
  const store = {
    settingsSections: [
      { id: "appearance", fields: Object.entries(values).map(([key, value]) => ({ key, value })) },
    ],
    settingsDirty: {} as SettingsStore["settingsDirty"],
    settingsSaving: false,
    markDirty: (key: string, value: unknown) => {
      store.settingsDirty[key] = { value, deleted: false };
    },
    clearDirty: (key: string) => {
      delete store.settingsDirty[key];
    },
    saveSettings: vi.fn(async (...args: Parameters<SettingsStore["saveSettings"]>) => {
      const [onSaved] = args;
      const updates = Object.fromEntries(
        Object.entries(store.settingsDirty).map(([key, change]) => [key, change.value])
      );
      await onSaved?.({ updates, deletes: [] });
      return true;
    }),
  };
  return store;
}

describe("checkout store settings", () => {
  it("shows the description in the customer's language and nothing when it is off", () => {
    const store = settings({
      SUBSCRIPTION_PURCHASE_DESCRIPTION_ENABLED: true,
      SUBSCRIPTION_PURCHASE_DESCRIPTION_RU: " Doc RU ",
      SUBSCRIPTION_PURCHASE_DESCRIPTION_EN: "Doc EN",
      PAYMENT_METHODS_DISPLAY_MODE: "buttons",
    });
    const checkout = createCheckoutStoreSettings(store as unknown as SettingsStore, () => {});
    expect(checkout.shownDescription("ru")).toBe("Doc RU");
    expect(checkout.shownDescription("en")).toBe("Doc EN");
    expect(checkout.methodsMode).toBe("buttons");
    expect(checkout.dirty).toBe(false);

    checkout.setDescriptionEnabled(false);
    expect(checkout.shownDescription("ru")).toBe("");
    expect(checkout.dirty).toBe(true);
    // Back to the saved value: nothing left to save.
    checkout.setDescriptionEnabled(true);
    expect(checkout.dirty).toBe(false);
  });

  it("drops every unsaved choice of the editor at once and nothing else", () => {
    const store = settings({
      SUBSCRIPTION_PURCHASE_DESCRIPTION_ENABLED: true,
      PAYMENT_METHODS_DISPLAY_MODE: "dropdown",
      WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED: true,
      WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT: false,
    });
    const checkout = createCheckoutStoreSettings(store as unknown as SettingsStore, () => {});
    expect([checkout.valueAnimation, checkout.addonsExpanded]).toEqual([true, false]);

    for (const change of [
      () => checkout.setMethodsMode("buttons"),
      () => checkout.setValueAnimation(false),
      () => checkout.setAddonsExpanded(true),
      () => checkout.setDescriptionEnabled(false),
      () => checkout.setDescriptionText("en", "New"),
    ]) {
      change();
      expect(checkout.dirty).toBe(true);
      checkout.reset();
      expect(checkout.dirty).toBe(false);
    }
    store.markDirty("WEBAPP_COMPACT_LOGIN_ENABLED", true);
    expect(checkout.dirty).toBe(false);
    checkout.setValueAnimation(false);
    checkout.setAddonsExpanded(true);
    expect([checkout.valueAnimation, checkout.addonsExpanded]).toEqual([false, true]);
    checkout.reset();
    expect([checkout.valueAnimation, checkout.addonsExpanded]).toEqual([true, false]);
    expect(Object.keys(store.settingsDirty)).toEqual(["WEBAPP_COMPACT_LOGIN_ENABLED"]);
  });

  it("asks for a fresh Mini App config only for settings it is started with", async () => {
    const onSaved = vi.fn();
    const store = settings({
      PAYMENT_METHODS_DISPLAY_MODE: "dropdown",
      WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT: false,
    });
    const checkout = createCheckoutStoreSettings(store as unknown as SettingsStore, onSaved);
    checkout.setMethodsMode("buttons");
    await checkout.save();
    expect(onSaved.mock.lastCall?.[0].reloadFrontend).toBe(false);
    // Another form's pending changes are not this editor's to save.
    expect(store.saveSettings.mock.lastCall?.[1]).toEqual({ only: CHECKOUT_EDITOR_SETTING_KEYS });
    checkout.setAddonsExpanded(true);
    await checkout.save();
    expect(onSaved.mock.lastCall?.[0].reloadFrontend).toBe(true);
  });

  it("knows which saved settings change classic's template", () => {
    const saved = (key: string) => changesClassicLayout({ updates: { [key]: true }, deletes: [] });
    expect(saved("WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT")).toBe(true);
    expect(saved("PAYMENT_METHODS_DISPLAY_MODE")).toBe(true);
    expect(saved("WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED")).toBe(true);
    expect(saved("SUBSCRIPTION_PURCHASE_DESCRIPTION_RU")).toBe(false);
    expect(changesClassicLayout({ updates: {}, deletes: ["PAYMENT_METHODS_DISPLAY_MODE"] })).toBe(
      true
    );
  });

  it("sees balance payment in the user's balance or a running partner program", () => {
    const balance = (values: Record<string, unknown>) =>
      createCheckoutStoreSettings(settings(values) as unknown as SettingsStore, () => {})
        .balancePayment;
    expect(balance({})).toBe(false);
    expect(balance({ USER_BALANCE_ENABLED: true })).toBe(true);
    expect(balance({ PARTNER_BALANCE_PAYMENT_ENABLED: true })).toBe(false);
    expect(balance({ PARTNER_PROGRAM_ENABLED: true, PARTNER_BALANCE_PAYMENT_ENABLED: true })).toBe(
      true
    );
    expect(balance({ PARTNER_PROGRAM_ENABLED: true, PARTNER_BALANCE_PAYMENT_ENABLED: false })).toBe(
      false
    );
  });
});
