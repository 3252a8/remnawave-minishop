import { describe, expect, it } from "vitest";
import manifest from "../webapp/settingsManifest.generated.json";
import { paymentProviderGroups } from "./settingsLayout";
import { describePaymentProvider } from "./settingsPayments";
import { concernsSettings, problemScreen, problemTarget, providerBroken } from "./settingsProblems";
import type { AdminSettingsSection } from "./settingsSections";
import type { HealthAlert } from "./stores/healthStore";

const providers = paymentProviderGroups(manifest as unknown as AdminSettingsSection[]).map(
  describePaymentProvider
);
const provider = (id: string) => providers.find((item) => item.id === id)!;
const alert = (id: string, params: Record<string, unknown> = {}): HealthAlert => ({
  id,
  severity: "error",
  message_key: id.split(":")[0],
  params,
  sections: ["settings"],
});

describe("problems of the settings", () => {
  it("leads to the payment system the server named", () => {
    const wata = alert("provider_not_configured:wata_crypto", { provider: "Wata" });
    expect(problemTarget(wata)).toEqual({ path: ["payments", "wata"] });
    expect(problemScreen(wata)).toBe("payments");
    expect(providerBroken(provider("Wata"), [wata])).toBe(true);
    expect(providerBroken(provider("Platega"), [wata])).toBe(false);
  });

  it("speaks of the backups kept among the settings", () => {
    const backups = { ...alert("backups_dir_not_writable"), sections: ["backups"] };
    expect(concernsSettings(backups)).toBe(true);
    expect(problemScreen(backups)).toBe("data");
    expect(concernsSettings({ ...alert("tariffs_missing"), sections: ["tariffs"] })).toBe(false);
  });

  it("knows a system whose name has a space", () => {
    const stars = alert("provider_not_configured:stars", { provider: "Telegram Stars" });
    expect(providerBroken(provider("Telegram Stars"), [stars])).toBe(true);
  });

  it("leads to a setting, or nowhere when only the server can be put right", () => {
    expect(problemTarget(alert("mini_app_url_missing"))).toEqual({
      path: ["general"],
      setting: "SUBSCRIPTION_MINI_APP_URL",
    });
    expect(problemTarget(alert("redis_not_configured"))).toBeNull();
    expect(problemScreen(alert("bot_token_invalid"))).toBeUndefined();
  });

  it("leads to the tariffs when sharing is on without places for people", () => {
    const places = { ...alert("family_access_no_places"), sections: ["settings", "tariffs"] };
    expect(concernsSettings(places)).toBe(true);
    expect(problemScreen(places)).toBe("connection");
    expect(problemTarget(places)).toMatchObject({ path: ["connection"], section: "tariffs" });
  });
});
