import { describe, expect, it } from "vitest";
import manifest from "$lib/webapp/settingsManifest.generated.json";
import { paymentProviderGroups } from "$lib/admin/settingsLayout";
import { describePaymentProvider } from "$lib/admin/settingsPayments";
import type { SettingsFieldTools } from "$lib/admin/settingsFieldTools.svelte";
import type { PaymentMethodOrderItem } from "$lib/admin/paymentMethodsOrder";
import type { AdminSettingField, AdminSettingsSection } from "$lib/admin/settingsSections";
import { shownPayments } from "./paymentWords";

const providers = paymentProviderGroups(manifest as unknown as AdminSettingsSection[])
  .map(describePaymentProvider)
  .filter((provider) => ["Platega", "Telegram Stars"].includes(provider.id));
const item = (id: string, label: string, extra = {}): PaymentMethodOrderItem => ({
  id,
  label,
  provider_id: id,
  provider_label: id,
  enabled: true,
  admin_only: false,
  known: true,
  ...extra,
});
const tools = (values: Record<string, string>) =>
  ({ value: (field: AdminSettingField) => values[field.key] ?? "" }) as SettingsFieldTools;
const items = [
  item("stars", "Звёзды"),
  item("user_balance", "Баланс"),
  item("platega_sbp", "Оплата картой (СБП)"),
  item("old_plugin", "old_plugin", { enabled: false, known: false }),
];
const only = (...ids: string[]) =>
  ((_provider: unknown, button: { id: string }) => ids.includes(button.id)) as Parameters<
    typeof shownPayments
  >[3];

describe("the buttons in the preview", () => {
  it("keeps the shop's order and the server's words for empty labels", () => {
    const shown = shownPayments(tools({}), items, providers, only("STARS", "PLATEGA_SBP"), "ru");
    expect(shown.map(({ id, label }) => [id, label])).toEqual([
      ["stars", "Звёзды"],
      ["user_balance", "Баланс"],
      ["platega_sbp", "Оплата картой (СБП)"],
    ]);
  });

  it("shows unsaved words, and in Telegram the cabinet's when it has none of its own", () => {
    const [sbp] = shownPayments(
      tools({ PAYMENT_PLATEGA_SBP_WEBAPP_LABEL_RU: "СБП" }),
      items.slice(2, 3),
      providers,
      only("PLATEGA_SBP"),
      "ru"
    );
    expect(sbp).toMatchObject({ label: "СБП", telegramLabel: "СБП", step: "sbp" });
  });

  it("adds a button the saved order does not name", () => {
    const shown = shownPayments(tools({}), [], providers, only("STARS"), "ru");
    expect(shown.map(({ id }) => id)).toEqual(["stars"]);
  });
});
