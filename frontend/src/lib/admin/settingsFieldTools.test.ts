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
function setup(own = fields) {
  const store = createSettingsStore({
    api: (async () => ({ ok: false })) as never,
    onToast() {},
    at,
  });
  store.settingsSections = [{ id: "general", fields: own }];
  const tools = createSettingsFieldTools({ store, at: () => at, language: () => "ru" });
  return { store, tools, field: (key: string) => tools.field(key)! };
}

describe("the value of .env", () => {
  const env: AdminSettingField[] = [
    { key: "ON", label: "On", type: "bool", value: false, overridden: true, env_value: true },
    { key: "KEY", label: "K", secret: true, has_value: true, overridden: true },
    { key: "SPARE", label: "S", secret: true, has_value: true, overridden: true },
    { key: "STOPPED", label: "S", type: "bool", value: true, inactive: true },
  ];
  env[1].env_has_value = false;
  env[2].env_has_value = true;

  it("is what a reset shows and what the previews take", () => {
    const { tools, field } = setup(env);
    expect([tools.value(field("ON")), tools.configured("ON")]).toEqual([false, false]);
    for (const key of ["ON", "KEY", "SPARE"]) tools.reset(field(key));
    expect([tools.value(field("ON")), tools.configured("ON")]).toEqual([true, true]);
    expect([tools.configured("KEY"), tools.configured("SPARE")]).toEqual([false, true]);
  });

  it("stops a switch the server does not follow", () => {
    const { tools, field } = setup(env);
    expect(tools.value(field("STOPPED"))).toBe(true);
    expect(tools.configured("STOPPED")).toBe(false);
  });
});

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
    // An older answer does not know the value of `.env`: the field is empty.
    expect(tools.value(field("SHOP_URL"))).toBe("");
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
