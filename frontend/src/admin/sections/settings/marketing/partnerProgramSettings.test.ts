import { readFileSync } from "node:fs";
import { render } from "svelte/server";
import { describe, expect, it, vi } from "vitest";
import { createSettingsStore, type SettingsStore } from "$lib/admin/stores/settingsStore.svelte.js";

let activeStore: SettingsStore;
vi.mock("$lib/admin/context.js", () => ({
  getSettingsStore: () => activeStore,
  getAdminApi: () => vi.fn().mockResolvedValue({ ok: true, promos: [], total: 0 }),
}));

import PartnerProgramSettings, {
  syncChangedPartnerSettings,
} from "./PartnerProgramSettings.svelte";
import PartnerWithdrawalMethods from "./PartnerWithdrawalMethods.svelte";
import { previewWithdrawalMethods } from "./partnerProgramMethods";

const at = (_k: string, _p?: Record<string, unknown>, fb?: string) => fb || "";
const noop = vi.fn();
type MethodsProps = Parameters<typeof render<typeof PartnerWithdrawalMethods>>[1] extends {
  props: infer P;
}
  ? P
  : never;

describe("PartnerWithdrawalMethods and PartnerProgramSettings", () => {
  it("keys withdrawal methods by stable _uid and renders duplicate IDs without crash", () => {
    const src = readFileSync(new URL("./PartnerWithdrawalMethods.svelte", import.meta.url), "utf8");
    expect(src).not.toMatch(/\{#each\s+methods\s+as\s+method,\s*index\s*\(\s*method\.id\s*\)\}/);
    expect(src).toMatch(/\{#each\s+methods\s+as\s+method,\s*index\s*\(\s*method\._uid\b/);
    const [card] = previewWithdrawalMethods("");
    const fns = Object.fromEntries(
      "addMethod,moveMethod,duplicateMethod,deleteMethod,updateMethod,addNetwork,updateNetwork,removeNetwork"
        .split(",")
        .map((n) => [n, noop])
    );
    const props = {
      at,
      methods: [
        { ...card, _uid: "m-1" },
        { ...card, _uid: "m-2" },
      ],
      methodEditor: 0,
      duplicateMethodIds: [card.id],
      cryptoInvalid: false,
      networkConfigurationInvalid: () => false,
      methodTitle: (item: typeof card) => item.label || item.type,
      switchStateLabel: (checked: boolean) => (checked ? "Enabled" : "Disabled"),
      ...fns,
    } as unknown as MethodsProps;
    expect(render(PartnerWithdrawalMethods, { props }).body).toContain("Duplicate method IDs");
  });

  it("hydrates from settingsDirty, syncs Undo, and marks only changed keys dirty", async () => {
    const fields = [
      { key: "PARTNER_COMMISSION_HOLD_DAYS", value: 0 },
      { key: "PARTNER_PROGRAM_ENABLED", value: false },
    ];
    const api = vi.fn().mockResolvedValue({ ok: true, sections: [{ id: "pricing", fields }] });
    activeStore = createSettingsStore({ api: api as never, at, onToast: noop });
    await activeStore.loadSettings();
    activeStore.markDirty("PARTNER_COMMISSION_HOLD_DAYS", 7);
    expect(render(PartnerProgramSettings, { props: { at } }).body).toContain('value="7"');
    activeStore.discardChanges();
    expect(render(PartnerProgramSettings, { props: { at } }).body).not.toContain('value="7"');
    const saved = { PARTNER_PROGRAM_ENABLED: false, PARTNER_COMMISSION_HOLD_DAYS: 0 };
    const edited = { ...saved, PARTNER_COMMISSION_HOLD_DAYS: 7 };
    expect(syncChangedPartnerSettings(saved, edited, saved, activeStore)).toEqual([
      "PARTNER_COMMISSION_HOLD_DAYS",
    ]);
    expect(Object.keys(activeStore.settingsDirty)).toEqual(["PARTNER_COMMISSION_HOLD_DAYS"]);
    syncChangedPartnerSettings(edited, saved, saved, activeStore);
    expect(activeStore.settingsDirty).toEqual({});
  });
});
