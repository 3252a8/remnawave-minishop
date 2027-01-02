import { afterEach, describe, expect, it, vi } from "vitest";

import {
  accountMergeErrorMessage,
  authButtons,
  authProviderName,
  buildExternalOAuthStartUrl,
  buildPluginLoginStartUrl,
  buildTelegramOAuthStartUrl,
  clearAuthQuery,
  emailError,
  orderAuthProviders,
  pluginLoginCabinetPath,
  readReferralParam,
  readRegistrationInviteParam,
  shouldShowInviteOnlyHint,
} from "./authHelpers.js";
import { GIFT_STORAGE_KEY, REFERRAL_STORAGE_KEY } from "./session.js";
import { readCheckoutPromoDeeplink, stripCheckoutPromoQueryFromUrl } from "./deeplinks.js";
import ru from "../../../../locales/ru.json";
import en from "../../../../locales/en.json";

describe("account merge error localization", () => {
  const russian: Record<string, string> = ru;
  const english: Record<string, string> = en;
  it.each(Object.keys(russian).filter((key) => key.startsWith("account_merge_")))(
    "maps %s to a key included in both webapp locale payloads",
    (errorCode) => {
      const key = accountMergeErrorMessage(errorCode, (value) => value);
      expect(key).toBe(`wa_${errorCode}`);
      expect(russian[key]).toBeTruthy();
      expect(english[key]).toBeTruthy();
    }
  );

  it("uses a readable provider conflict and safe unknown error fallback", () => {
    expect(accountMergeErrorMessage("provider_conflict", (value) => value)).toBe(
      "wa_account_merge_provider_conflict"
    );
    expect(accountMergeErrorMessage("account_merge_unknown", (value) => value)).toBe(
      "wa_account_merge_conflict"
    );
  });
});

describe("provider presentation", () => {
  it("keeps the established order and appends new providers without duplicates", () => {
    expect(
      orderAuthProviders(["future-provider", "discord", "google", "future-provider", "email"])
    ).toEqual(["email", "google", "discord", "future-provider"]);
    expect(authProviderName("future-provider", (key) => key)).toBe("future-provider");
    expect(authProviderName("yandex", (key) => key)).toBe("Yandex");
  });

  it("starts plugin login only on a same-origin provider route and keeps the cabinet prefix", () => {
    expect(buildPluginLoginStartUrl("/cabinet/auth/plugins/work/sso/start", "en")).toBe(
      "/cabinet/auth/plugins/work/sso/start?lang=en"
    );
    expect(buildPluginLoginStartUrl("//other.example/auth/plugins/work/sso/start", "en")).toBe("");
    expect(buildPluginLoginStartUrl("/auth/plugins/work/../start", "en")).toBe("");
    expect(pluginLoginCabinetPath("/cabinet/auth/plugins/work/sso/start")).toBe("/cabinet/");
    expect(pluginLoginCabinetPath("/auth/plugins/work/sso/start")).toBe("/");
  });
});

function installBrowser(search = "", pathname = "/") {
  const storage = new Map();
  const localStorage = {
    getItem: vi.fn((key: string) => storage.get(key) || null),
    setItem: vi.fn((key, value) => storage.set(key, String(value))),
    removeItem: vi.fn((key: string) => storage.delete(key)),
  };
  vi.stubGlobal("localStorage", localStorage);
  vi.stubGlobal("window", {
    location: {
      href: `https://app.example.com/${search}`,
      origin: "https://app.example.com",
      pathname,
      search,
    },
    history: { replaceState: vi.fn() },
  });
  return { localStorage, storage };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

it.each(["startapp", "start_param", "tgWebAppStartParam"])(
  "keeps a URL-only checkout code through auth cleanup and consumes it once: %s",
  (key) => {
    installBrowser(`?${key}=promo_SAVE20&id=42&auth_date=1&hash=secret&start=ref_FRIEND&lang=ru`);
    vi.stubGlobal("document", { title: "Shop" });
    vi.mocked(window.history.replaceState).mockImplementation((_state, _title, path) => {
      const url = new URL(String(path), window.location.origin);
      window.location.href = url.href;
      window.location.search = url.search;
    });

    clearAuthQuery();
    expect(window.location.search).toBe(`?${key}=promo_SAVE20&lang=ru`);
    expect(readCheckoutPromoDeeplink()).toBe("SAVE20");
    stripCheckoutPromoQueryFromUrl();
    expect(window.location.search).toBe("?lang=ru");
    expect(readCheckoutPromoDeeplink()).toBe("");
  }
);

describe("auth referral helpers", () => {
  it.each([
    ["?discount=r_ABC123XYZ", "ref_uABC123XYZ"],
    ["?discount=p_PARTNER123", "p_PARTNER123"],
    ["?startapp=discount_r_ABC123XYZ", "ref_uABC123XYZ"],
    ["?tgWebAppStartParam=discount_p_PARTNER123", "p_PARTNER123"],
  ])("carries a new invitation through storage and OAuth: %s", (search, expected) => {
    const { storage } = installBrowser(search);
    expect(readReferralParam()).toBe(expected);
    expect(storage.get(REFERRAL_STORAGE_KEY)).toBe(expected);
    expect(new URL(buildTelegramOAuthStartUrl()).searchParams.get("referral_code")).toBe(expected);
    expect(buildExternalOAuthStartUrl("google", "login", "en")).toContain(`ref=${expected}`);
    window.location.search = "";
    expect(readReferralParam()).toBe(expected);
  });

  it("uses the configured parameter and clears it after authentication", () => {
    installBrowser("?join=p_PARTNER123&lang=ru");
    vi.stubGlobal("document", {
      title: "Shop",
      getElementById: () => ({ textContent: JSON.stringify({ inviteLinkPrefix: "join" }) }),
    });
    expect(readReferralParam()).toBe("p_PARTNER123");
    expect(readReferralParam({ initDataUnsafe: { start_param: "join_r_ABC123XYZ" } })).toBe(
      "ref_uABC123XYZ"
    );
    clearAuthQuery();
    expect(window.history.replaceState).toHaveBeenCalledWith({}, "Shop", "/?lang=ru");
  });

  it.each([
    "?discount=p_PARTNER123&ref=FRIEND",
    "?discount=r_ABC123XYZ&partner=PARTNER123",
    "?discount=r_ABC123XYZ&discount=p_PARTNER123",
  ])("rejects conflicting invitation programs: %s", (search) => {
    installBrowser(search);
    expect(readReferralParam()).toBe("ambiguous_invite");
  });

  it("carries a gift through registration and OAuth without replacing referral storage", () => {
    const token = "G".repeat(43);
    const { storage } = installBrowser(`?gift=${token}&ref=FRIEND`);

    expect(readRegistrationInviteParam()).toBe(`gift_${token}`);
    expect(readReferralParam()).toBe("FRIEND");
    expect(storage.get(REFERRAL_STORAGE_KEY)).toBe("FRIEND");
    expect(shouldShowInviteOnlyHint({ registrationInviteOnlyEnabled: true })).toBe(false);
    expect(new URL(buildTelegramOAuthStartUrl()).searchParams.get("referral_code")).toBe(
      `gift_${token}`
    );
    expect(buildExternalOAuthStartUrl("google", "login", "ru")).toBe(
      `/auth/google/start?purpose=login&lang=ru&ref=gift_${token}`
    );
    expect(buildExternalOAuthStartUrl("google", "link", "ru")).toBe(
      "/auth/google/start?purpose=link&lang=ru"
    );
  });

  it("restores a pending gift after OAuth and accepts Telegram gift launches", () => {
    const token = "T".repeat(43);
    const { storage } = installBrowser();
    expect(readRegistrationInviteParam({ initDataUnsafe: { start_param: `gift_${token}` } })).toBe(
      `gift_${token}`
    );
    storage.set(GIFT_STORAGE_KEY, token);
    expect(readRegistrationInviteParam()).toBe(`gift_${token}`);
    expect(storage.has(REFERRAL_STORAGE_KEY)).toBe(false);
  });

  it("lets a person register by shared access, whichever way its link was opened", () => {
    const token = "F".repeat(43);
    for (const search of [
      `?family=${token}`,
      `?startapp=family_${token}`,
      `?ref=family_${token}`,
    ]) {
      installBrowser(search);
      expect(readRegistrationInviteParam()).toBe(`family_${token}`);
    }
  });

  it("keeps the invite hint for malformed gift tokens", () => {
    installBrowser("?gift=invalid");
    expect(readRegistrationInviteParam()).toBe("");
    expect(shouldShowInviteOnlyHint({ registrationInviteOnlyEnabled: true })).toBe(true);
  });

  it("does not let an older stored gift replace a referral invitation", () => {
    const { storage } = installBrowser("?ref=FRIEND");
    storage.set(GIFT_STORAGE_KEY, "G".repeat(43));
    expect(readRegistrationInviteParam()).toBe("FRIEND");
  });

  it("keeps private tariff access through Telegram OAuth", () => {
    const accessCode = "ab".repeat(16);
    installBrowser("", `/checkout/${accessCode}`);

    expect(buildTelegramOAuthStartUrl()).toBe(
      `https://app.example.com/auth/telegram/start?purpose=login&tariff_access=${accessCode}`
    );
  });

  it("builds external OAuth URLs with the application language", () => {
    expect(buildExternalOAuthStartUrl("yandex", "login", "ru", "ABC 123")).toBe(
      "/auth/yandex/start?purpose=login&lang=ru&ref=ABC+123"
    );
    expect(buildExternalOAuthStartUrl("google", "link", "en")).toBe(
      "/auth/google/start?purpose=link&lang=en"
    );
    expect(buildExternalOAuthStartUrl("discord", "login", "en")).toBe(
      "/auth/discord/start?purpose=login&lang=en"
    );
    expect(buildExternalOAuthStartUrl("google", "login", "en", "", "AB".repeat(16))).toBe(
      `/auth/google/start?purpose=login&lang=en&tariff_access=${"ab".repeat(16)}`
    );
  });

  it.each(["google", "yandex", "discord", "telegram", "future-provider"])(
    "reconfirms %s ownership without registration context before merging",
    (provider) => {
      installBrowser("?ref=REGISTRATION");
      expect(buildExternalOAuthStartUrl(provider, "merge", "en")).toBe(
        `/auth/${provider}/start?purpose=merge&lang=en&return_to=%2Fsettings%2Fsecurity`
      );
    }
  );

  it("carries a partner web link into Google registration", () => {
    const code = "TestPartner_123";
    installBrowser(`?partner=${code}`);

    expect(buildExternalOAuthStartUrl("google", "login", "ru")).toBe(
      `/auth/google/start?purpose=login&lang=ru&ref=p_${code}`
    );
    expect(buildExternalOAuthStartUrl("google", "link", "ru")).toBe(
      "/auth/google/start?purpose=link&lang=ru"
    );
  });

  it("reads referral params from supported query names", () => {
    for (const [search, expected] of [
      ["?ref=ABC123", "ABC123"],
      ["?start=START123", "START123"],
      ["?start_param=MINI123", "MINI123"],
      ["?partner=PARTNER123", "p_PARTNER123"],
    ]) {
      vi.unstubAllGlobals();
      const { storage } = installBrowser(search);

      expect(readReferralParam()).toBe(expected);
      expect(storage.get(REFERRAL_STORAGE_KEY)).toBe(expected);
    }
  });

  it("prefers Telegram start_param over query referral", () => {
    const { storage } = installBrowser("?ref=QUERY123");

    expect(readReferralParam({ initDataUnsafe: { start_param: "TG123" } })).toBe("TG123");
    expect(storage.get(REFERRAL_STORAGE_KEY)).toBe("TG123");
  });

  it("preserves attribution when an action arrives through Telegram", () => {
    for (const action of [
      "promo_SAVE10",
      "plan_standard",
      "gift_token",
      "ticket_7",
      "plans",
      "admin_user_5",
    ]) {
      const { storage } = installBrowser("?ref=ref_FRIEND");
      expect(readReferralParam({ initDataUnsafe: { start_param: action } })).toBe("ref_FRIEND");
      expect(storage.get(REFERRAL_STORAGE_KEY)).toBe("ref_FRIEND");
      window.location.search = "";
      expect(readReferralParam()).toBe("ref_FRIEND");
    }
  });

  it("discards action values left in referral storage by older clients", () => {
    const { storage } = installBrowser("");
    storage.set(REFERRAL_STORAGE_KEY, "promo_SAVE10");
    expect(readReferralParam()).toBe("");
    expect(storage.has(REFERRAL_STORAGE_KEY)).toBe(false);
  });

  it("does not treat a Telegram plan checkout payload as a referral", () => {
    const { storage } = installBrowser("");

    expect(
      readReferralParam({
        initDataUnsafe: { start_param: "plan_standard__months_3__traffic_200" },
      })
    ).toBe("");
    expect(storage.has(REFERRAL_STORAGE_KEY)).toBe(false);
  });

  it("shows the invite-only hint only when no referral is available", () => {
    const { localStorage } = installBrowser("");

    expect(shouldShowInviteOnlyHint({ registrationInviteOnlyEnabled: true })).toBe(true);

    localStorage.setItem(REFERRAL_STORAGE_KEY, "ABC123");

    expect(shouldShowInviteOnlyHint({ registrationInviteOnlyEnabled: true })).toBe(false);
    expect(shouldShowInviteOnlyHint({ registrationInviteOnlyEnabled: false })).toBe(false);
  });

  it("maps invite-only auth errors to the dedicated copy", () => {
    const t = (key: string) => `t:${key}`;

    expect(emailError({ error: "registration_invite_required" }, "fallback", t)).toBe(
      "t:wa_auth_invite_required"
    );
  });
});

describe("the sign-in buttons", () => {
  const buttons = (
    providers: string[],
    options: { email?: boolean; compact?: boolean; wide?: string[] } = {}
  ) => {
    const shown = authButtons(providers, { email: false, compact: true, wide: [], ...options });
    return shown.ids.map((id) => `${id}${shown.isTile(id) ? " tile" : ""}`);
  };

  it("makes tiles of several ways and keeps a single one wide", () => {
    expect(buttons(["google", "telegram"])).toEqual(["telegram tile", "google tile"]);
    expect(buttons(["telegram"])).toEqual(["telegram"]);
    expect(buttons(["google", "telegram"], { compact: false })).toEqual(["telegram", "google"]);
  });

  it("shows the e-mail as a tile only: otherwise its form is open", () => {
    expect(buttons(["telegram", "google"], { email: true })).toContain("email tile");
    expect(buttons(["telegram", "google"], { email: true, wide: ["email"] })).not.toContain(
      "email"
    );
    expect(buttons(["telegram"], { email: true })).toEqual(["telegram"]);
  });

  it("puts the wide ones first", () => {
    expect(buttons(["telegram", "google"], { wide: ["google"] })).toEqual([
      "google",
      "telegram tile",
    ]);
  });
});
