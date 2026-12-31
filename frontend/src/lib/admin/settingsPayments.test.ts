import { describe, expect, it } from "vitest";
import manifest from "../webapp/settingsManifest.generated.json";
import type { PaymentMethodOrderItem } from "./paymentMethodsOrder";
import { paymentProviderGroups, resolveSettingsTarget } from "./settingsLayout";
import {
  buttonAudience,
  buttonStep,
  describePaymentProvider,
  paymentButtonPlace,
  providerEnabled,
  providerStepOf,
  resolveProviderStep,
} from "./settingsPayments";
import type { AdminSettingField, AdminSettingsSection } from "./settingsSections";

const groups = paymentProviderGroups(manifest as unknown as AdminSettingsSection[]);
const sorted = (items: string[]) => [...items].sort();
const provider = (id: string) => describePaymentProvider(groups.find((group) => group.id === id)!);
const steps = (id: string) =>
  provider(id).buttons.map((button) => buttonStep(provider(id), button));
const reads =
  (...on: string[]) =>
  (field: AdminSettingField) =>
    on.includes(field.key);

describe("a payment system in its editor", () => {
  it("shows every setting of every system exactly once", () => {
    expect(groups.length).toBeGreaterThan(20);
    for (const group of groups) {
      const item = describePaymentProvider(group);
      const keys = [
        item.toggle,
        ...item.connection,
        ...item.rare,
        ...item.accounting,
        ...item.buttons.flatMap((button) => [
          button.toggle,
          button.adminOnly,
          ...button.fields,
          ...Object.values(button.labels),
        ]),
      ].flatMap((field) => (field ? [field.key] : []));
      expect(sorted(keys), group.id).toEqual(sorted(group.fields.map((field) => field.key)));
      expect(item.buttons.length, group.id).toBeGreaterThan(0);
    }
  });

  it("leads from every button of the shop's order to that button", () => {
    const sections = manifest as unknown as AdminSettingsSection[];
    const order = sections
      .flatMap((section) => section.fields)
      .find((field) => field.key === "PAYMENT_METHODS_ORDER");
    const items = (order?.payment_method_options ?? []) as PaymentMethodOrderItem[];
    const providers = groups.map(describePaymentProvider);
    const ids = providers.flatMap((item) => item.buttons.map((button) => button.id.toLowerCase()));
    const led = items.filter((item) => ids.includes(item.id));
    expect(led.length).toBeGreaterThan(20);
    for (const { id } of led) {
      const place = paymentButtonPlace(providers, id);
      const target = resolveSettingsTarget(place?.path, sections);
      const found = providers.find((item) => item.id === target?.provider)!;
      expect(place?.provider, id).toBe(found);
      const step = resolveProviderStep(found, target?.step);
      const button = found.buttons.find((own) => buttonStep(found, own) === step);
      expect(button?.id.toLowerCase(), id).toBe(id);
    }
    // A button without words of its own leads to its system, an unknown one nowhere.
    expect(paymentButtonPlace(providers, "rollypay")?.path).toEqual(["payments", "RollyPay"]);
    expect(paymentButtonPlace(providers, "qa")).toBeUndefined();
  });

  it("gives each button its own step", () => {
    expect(sorted(steps("Platega"))).toEqual(
      sorted(["all-methods", "card", "crypto", "international", "sbp", "subscription"])
    );
    expect(sorted(steps("YooKassa"))).toEqual(["bank-card", "button", "sbp"]);
    expect(sorted(steps("Wata"))).toEqual(["button", "crypto", "subscription"]);
    expect(sorted(steps("RivaraPay"))).toEqual(["crypto", "sbp"]);
    expect(steps("PayHot")).toEqual(["button"]);
  });

  it("keeps the keys of a second terminal with its button", () => {
    const wata = provider("Wata");
    expect(providerStepOf(wata, "WATA_CRYPTO_API_TOKEN")).toBe("crypto");
    expect(providerStepOf(wata, "WATA_API_TOKEN")).toBe("connection");
    expect(providerStepOf(wata, "PAYMENT_WATA_WEBAPP_LABEL_RU")).toBe("button");
    expect(providerStepOf(wata, "WATA_REPORTING_FEE_PERCENT")).toBe("accounting");
  });

  it("opens the steps former addresses named", () => {
    expect(resolveProviderStep(provider("Platega"), "platega_international")).toBe("international");
    expect(resolveProviderStep(provider("Platega"), "chooser")).toBe("all-methods");
    expect(resolveProviderStep(provider("Platega"), "recurring")).toBe("subscription");
    expect(resolveProviderStep(provider("Wata"), "fiat")).toBe("button");
    expect(resolveProviderStep(provider("Wata"), "webhook")).toBe("connection");
    expect(resolveProviderStep(provider("Platega"), undefined)).toBe("connection");
  });

  it("knows who meets a button, as the server does", () => {
    const meets = (id: string, step: string, ...on: string[]) => {
      const item = provider(id);
      const button = item.buttons.find((own) => buttonStep(item, own) === step)!;
      return buttonAudience(item, button, reads(...on));
    };
    expect(meets("Platega", "sbp", "PLATEGA_SBP_ENABLED")).toBe("none");
    expect(meets("Platega", "sbp", "PLATEGA_ENABLED", "PLATEGA_SBP_ENABLED")).toBe("all");
    expect(meets("Platega", "sbp", "PLATEGA_ENABLED", "PLATEGA_SBP_ADMIN_ONLY_ENABLED")).toBe(
      "admins"
    );
    expect(meets("Wata", "button", "WATA_ENABLED")).toBe("all");
    expect(meets("Wata", "button", "WATA_ADMIN_ONLY_ENABLED")).toBe("admins");
    expect(meets("RivaraPay", "crypto", "RIVARAPAY_CRYPTO_ENABLED")).toBe("all");
  });

  it("follows the list of YooKassa's buttons", () => {
    const yookassa = provider("YooKassa");
    const shown = (methods: string, enabled = "YOOKASSA_ENABLED") =>
      yookassa.buttons
        .filter(
          (button) =>
            buttonAudience(yookassa, button, (field) =>
              field.key === "YOOKASSA_PAYMENT_METHODS" ? methods : field.key === enabled
            ) !== "none"
        )
        .map((button) => buttonStep(yookassa, button));
    expect(shown("")).toEqual(["button"]);
    expect(sorted(shown("sbp, bank_card"))).toEqual(["bank-card", "sbp"]);
    expect(shown("sbp", "YOOKASSA_ADMIN_ONLY_ENABLED")).toEqual(["sbp"]);
    expect(shown("sbp", "")).toEqual([]);
  });

  it("counts a system only administrators use as used", () => {
    expect(providerEnabled(provider("RivaraPay"), reads("RIVARAPAY_SBP_ENABLED"))).toBe(true);
    expect(providerEnabled(provider("RivaraPay"), reads())).toBe(false);
    expect(providerEnabled(provider("Stripe"), reads("STRIPE_ADMIN_ONLY_ENABLED"))).toBe(true);
    expect(providerEnabled(provider("Platega"), reads("PLATEGA_ENABLED"))).toBe(true);
  });
});
