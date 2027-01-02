import { describe, expect, it } from "vitest";

import { activeTabForWebappSection, resolveAvailableWebappSection } from "./sectionAvailability.js";

describe("section availability", () => {
  it("keeps available sections unchanged", () => {
    expect(
      resolveAvailableWebappSection({
        devicesEnabled: true,
        installGuidesAvailable: true,
        isAdmin: true,
        section: "devices",
        supportEnabled: true,
      })
    ).toBe("devices");
  });

  it("redirects unavailable guarded sections", () => {
    expect(resolveAvailableWebappSection({ isAdmin: false, section: "admin" })).toBe("settings");
    expect(resolveAvailableWebappSection({ devicesEnabled: false, section: "devices" })).toBe(
      "home"
    );
    expect(
      resolveAvailableWebappSection({ referralProgramEnabled: false, section: "invite" })
    ).toBe("invite");
    expect(resolveAvailableWebappSection({ referralProgramEnabled: true, section: "invite" })).toBe(
      "invite"
    );
    expect(resolveAvailableWebappSection({ section: "partner" })).toBe("home");
    expect(resolveAvailableWebappSection({ partnerProgramEnabled: true, section: "partner" })).toBe(
      "partner"
    );
    expect(resolveAvailableWebappSection({ section: "support", supportEnabled: false })).toBe(
      "home"
    );
    expect(
      resolveAvailableWebappSection({
        installGuidesAvailable: false,
        section: "install",
      })
    ).toBe("home");
  });

  it("leaves shared access to its own screen, which tells why it is not available", () => {
    // Only the list of people answers whether sharing is on, so nothing redirects here.
    expect(resolveAvailableWebappSection({ devicesEnabled: false, section: "family" })).toBe(
      "family"
    );
  });

  it("maps non-tab sections to their visible tab", () => {
    expect(activeTabForWebappSection("admin")).toBe("settings");
    expect(activeTabForWebappSection("notifications")).toBe("settings");
    expect(activeTabForWebappSection("payment-history")).toBe("settings");
    expect(activeTabForWebappSection("install")).toBe("home");
    expect(activeTabForWebappSection("trial")).toBe("home");
    expect(activeTabForWebappSection("family")).toBe("devices");
    expect(activeTabForWebappSection("partner")).toBe("partner");
    expect(
      activeTabForWebappSection("partner", {
        partnerSettingsVisible: true,
      })
    ).toBe("settings");
    expect(activeTabForWebappSection("support")).toBe("support");
  });
});
