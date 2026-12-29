import { describe, expect, it } from "vitest";
import { createSettingsFieldTools } from "./settingsFieldTools.svelte";
import { createSettingsStore } from "./stores/settingsStore";
import type { AdminSettingField } from "./settingsSections";

const words: Record<string, string> = {
  settings_name_shop_url: "Адрес",
  shop_url_label: "URL магазина",
  settings_default_value: "По умолчанию",
};
const at = (key: string, _params?: Record<string, unknown>, fallback = "") =>
  words[key] ?? fallback;
const fields: AdminSettingField[] = [
  {
    key: "SHOP_URL",
    label: "Shop URL",
    type: "url",
    value: "https://a.example",
    i18n_label_key: "admin_shop_url_label",
    overridden: true,
  },
  { key: "DAYS", label: "Days", type: "int", value: null, default: 7 },
  { key: "TOKEN", label: "Token", type: "string", secret: true, has_value: true },
  { key: "A_ENABLED", label: "A", type: "bool", value: false, mutually_exclusive_key: "A_ADMIN" },
  { key: "A_ADMIN", label: "A", type: "bool", value: true },
];
function setup() {
  const store = createSettingsStore({
    api: (async () => ({ ok: false })) as never,
    onToast() {},
    at,
  });
  store.settingsSections = [{ id: "general", fields }];
  const tools = createSettingsFieldTools({ store, at: () => at, language: () => "ru" });
  return { store, tools, field: (key: string) => tools.field(key)! };
}

describe("what a settings row does with its field", () => {
  it("names a setting shortly and remembers its former name", () => {
    const { tools, field } = setup();
    expect(tools.label(field("SHOP_URL"))).toBe("Адрес");
    expect(tools.manifestLabel(field("SHOP_URL"))).toBe("URL магазина");
  });

  it("shows an empty setting as its default", () => {
    const { tools, field } = setup();
    expect(tools.value(field("DAYS"))).toBe("");
    expect(tools.effective("DAYS")).toBe(7);
    expect(tools.placeholder(field("DAYS"))).toBe("По умолчанию");
  });

  it("tells a dropped change from a value given back to .env", () => {
    const { store, tools, field } = setup();
    tools.set(field("SHOP_URL"), "https://b.example");
    tools.undo(field("SHOP_URL"));
    expect(store.settingsDirty).toEqual({});
    expect(tools.overridden(field("SHOP_URL"))).toBe(true);
    tools.reset(field("SHOP_URL"));
    expect(store.settingsDirty.SHOP_URL?.deleted).toBe(true);
    expect(tools.overridden(field("SHOP_URL"))).toBe(false);
  });

  it("keeps one of two exclusive switches", () => {
    const { tools, field } = setup();
    tools.setBool(field("A_ENABLED"), true);
    expect(tools.value(field("A_ADMIN"))).toBe(false);
  });

  it("knows a secret is set without its value", () => {
    const { tools, field } = setup();
    expect(tools.configured("TOKEN")).toBe(true);
    tools.set(field("TOKEN"), "");
    expect(tools.configured("TOKEN")).toBe(false);
    expect(tools.configured("UNKNOWN")).toBe(false);
  });
});
