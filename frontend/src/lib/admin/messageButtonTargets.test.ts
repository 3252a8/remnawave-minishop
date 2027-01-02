import { describe, expect, it } from "vitest";

import en from "../../../../locales/en.json";
import ru from "../../../../locales/ru.json";
import { miniAppPathFromStartParam } from "../webapp/miniAppStartRoute.js";
import { isCustomerSectionPath } from "../webapp/routes.js";
import {
  CUSTOMER_WEBAPP_SECTIONS,
  isTelegramMessageButtonLink,
  normalizeMessageButtonLink,
  withUnavailableTarget,
} from "./messageButtonTargets.js";

describe("message button targets", () => {
  it("preserves an inactive plugin target as disabled without duplicating active options", () => {
    const active = [{ value: "/extensions/sample/services", label: "Services" }];
    expect(
      withUnavailableTarget(
        active,
        "/extensions/disabled/services",
        (target) => `Unavailable: ${target}`
      )
    ).toEqual([
      ...active,
      {
        value: "/extensions/disabled/services",
        label: "Unavailable: /extensions/disabled/services",
        disabled: true,
      },
    ]);
    expect(withUnavailableTarget(active, active[0].value, () => "missing")).toBe(active);
  });
  it.each([
    ["@help_center", "https://t.me/help_center"],
    ["t.me/help_center", "https://t.me/help_center"],
    ["https://telegram.me/help_center?start=hello", "https://t.me/help_center?start=hello"],
  ])("normalizes Telegram shortcut %s", (source, expected) => {
    expect(normalizeMessageButtonLink(source)).toBe(expected);
    expect(isTelegramMessageButtonLink(source)).toBe(true);
  });

  it("keeps ordinary HTTP links and rejects unsafe protocols", () => {
    expect(normalizeMessageButtonLink(" https://example.com/docs ")).toBe(
      "https://example.com/docs"
    );
    expect(normalizeMessageButtonLink("javascript:alert(1)")).toBeNull();
    expect(normalizeMessageButtonLink("https://user:secret@example.com")).toBeNull();
  });

  it("shares the customer Web App screens without promo targets", () => {
    expect(CUSTOMER_WEBAPP_SECTIONS).toContain("plans");
    expect(CUSTOMER_WEBAPP_SECTIONS).toContain("notifications");
    expect(CUSTOMER_WEBAPP_SECTIONS).toContain("payment-history");
    expect(CUSTOMER_WEBAPP_SECTIONS).toContain("family");
    expect(CUSTOMER_WEBAPP_SECTIONS).not.toContain("promo" as never);
  });

  it.each(CUSTOMER_WEBAPP_SECTIONS)("names and opens the screen %s", (section) => {
    // The editors show the key itself when a caption is missing, and a menu button of the
    // cabinet goes home when its target has no path.
    for (const locale of [ru, en] as Record<string, string>[])
      for (const key of [
        `admin_broadcast_button_section_${section}`,
        `admin_menu_buttons_section_${section}`,
        `message_button_${section}`,
      ])
        expect(locale[key], key).toBeTruthy();
    expect(isCustomerSectionPath(miniAppPathFromStartParam(`page_${section}`) ?? "")).toBe(true);
  });
});
