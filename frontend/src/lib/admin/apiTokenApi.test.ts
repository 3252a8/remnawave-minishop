import { describe, expect, it, vi } from "vitest";
import ru from "../../../../locales/ru.json";
import en from "../../../../locales/en.json";

import {
  API_TOKENS_SETTINGS_SUBSECTION,
  apiTokenErrorMessage,
  apiTokensSettingsSearchEntry,
  claudeCodeCommand,
  createApiTokenApi,
  describeScopes,
  highRiskScopes,
  mcpEndpointUrl,
  scopesForAccess,
  type ApiArea,
} from "./apiTokenApi";
import { searchSettingsEntries } from "./settingsSearch";
import { settingsSubsectionAnchorKey } from "./settingsSections";
import type { AdminApi } from "./stores/usersStoreState";

function at(key: string, _vars: Record<string, unknown> = {}, fallback = ""): string {
  return fallback || key;
}

const AREAS: ApiArea[] = [
  {
    area: "backup-archives",
    read_operations: 2,
    write_operations: 0,
    high_risk_read: true,
    high_risk_write: true,
  },
  {
    area: "settings",
    read_operations: 1,
    write_operations: 1,
    high_risk_read: false,
    high_risk_write: true,
  },
  {
    area: "users",
    read_operations: 9,
    write_operations: 12,
    high_risk_read: false,
    high_risk_write: false,
  },
];

describe("token scopes", () => {
  it("maps presets to wildcards and keeps explicit high-risk grants", () => {
    expect(scopesForAccess("read", {}, [])).toEqual(["*:read"]);
    expect(scopesForAccess("full", {}, ["settings:write"])).toEqual(["*", "settings:write"]);
  });

  it("turns custom per-area access into area scopes", () => {
    expect(
      scopesForAccess("custom", { users: "write", settings: "read", ads: "none" }, [])
    ).toEqual(["settings:read", "users:write"]);
    expect(scopesForAccess("custom", {}, [])).toEqual([]);
  });

  it("lists the high-risk permissions the server reports", () => {
    expect(highRiskScopes(AREAS)).toEqual(["backup-archives:read", "settings:write"]);
  });

  it("summarizes wildcards in words and keeps named scopes", () => {
    expect(describeScopes(["*", "settings:write"], at)).toBe("Full access, settings:write");
    expect(describeScopes(["*:read"], at)).toBe("Read everything");
  });
});

describe("connection details", () => {
  it("builds the MCP endpoint and the Claude Code command", () => {
    const endpoint = mcpEndpointUrl("https://shop.example/", "/api/admin/mcp");
    expect(endpoint).toBe("https://shop.example/api/admin/mcp");
    expect(claudeCodeCommand(endpoint, "msk_secret")).toBe(
      'claude mcp add --transport http minishop https://shop.example/api/admin/mcp --header "Authorization: Bearer msk_secret"'
    );
  });
});

describe("settings search", () => {
  it("finds the token block by its words in either language", () => {
    for (const locale of [ru, en] as Record<string, string>[]) {
      const translate = (key: string, _vars: Record<string, unknown> = {}, fallback = "") =>
        locale[`admin_${key}`] || fallback || key;
      const entry = apiTokensSettingsSearchEntry(translate);
      expect(entry.anchorKey).toBe(
        settingsSubsectionAnchorKey("general", API_TOKENS_SETTINGS_SUBSECTION)
      );
      const queries =
        locale === ru
          ? ["API", "токен", "агент", "MCP", "claude"]
          : ["api", "token", "agent", "mcp"];
      for (const query of queries) {
        expect(
          searchSettingsEntries([entry], query, 8).map((result) => result.key),
          query
        ).toEqual(["API_TOKENS"]);
      }
    }
  });
});

describe("token requests", () => {
  it("returns the one-time secret of a created token", async () => {
    const api = vi.fn(async () => ({
      ok: true,
      secret: "msk_new",
      token: { token_id: 3, name: "Agent" },
    })) as unknown as AdminApi;
    const created = await createApiTokenApi(api).create({
      name: "Agent",
      scopes: ["*:read"],
      expires_in_days: 30,
    });
    expect(created.secret).toBe("msk_new");
    expect(api).toHaveBeenCalledWith("/admin/api-tokens", {
      method: "POST",
      body: JSON.stringify({ name: "Agent", scopes: ["*:read"], expires_in_days: 30 }),
    });
  });

  it("reports a list failure instead of leaving the section empty", async () => {
    const api = vi.fn(async () => ({ ok: false, error: "forbidden" })) as unknown as AdminApi;
    await expect(createApiTokenApi(api).list()).rejects.toMatchObject({ code: "forbidden" });
  });

  it("explains rejected requests in words, never as a code", async () => {
    const api = vi.fn(async () => ({
      ok: false,
      error: "scope_not_grantable",
    })) as unknown as AdminApi;
    const error = await createApiTokenApi(api)
      .create({ name: "x", scopes: ["roles:write"], expires_in_days: null })
      .then(
        () => null,
        (cause: unknown) => cause
      );
    expect(apiTokenErrorMessage(error, at)).toBe(
      "Tokens cannot manage administrators or other tokens."
    );
    expect(apiTokenErrorMessage(new TypeError("Failed to fetch"), at)).toBe(
      "Could not save the token. Try again."
    );
  });

  it("revokes through the token's own path", async () => {
    const api = vi.fn(async () => ({ ok: true, token: { token_id: 9, status: "revoked" } }));
    const token = await createApiTokenApi(api as unknown as AdminApi).revoke(9);
    expect(token.status).toBe("revoked");
    expect(api).toHaveBeenCalledWith("/admin/api-tokens/9/revoke", { method: "POST" });
  });
});

describe("token translations", () => {
  it("has both base translations for every token message", () => {
    const keys = [
      "admin_api_tokens_error_scope_not_grantable",
      "admin_api_tokens_error_scopes",
      "admin_api_tokens_error_name",
      "admin_api_tokens_error_not_found",
      "admin_api_tokens_error_forbidden",
      "admin_api_tokens_error_generic",
      "admin_api_tokens_load_failed",
      "admin_api_tokens_scope_full",
      "admin_api_tokens_scope_read_all",
      "admin_api_tokens_search_keywords",
    ];
    for (const locale of [ru, en] as Record<string, string>[]) {
      for (const key of keys) expect(locale[key], key).toBeTruthy();
    }
  });
});
