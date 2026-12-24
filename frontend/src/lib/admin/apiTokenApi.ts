import type { components } from "../api/openapi.generated";
import { builtApiPath } from "../webapp/publicApi";
import { normalizeSettingsSearchText, type SettingsSearchEntry } from "./settingsSearch";
import { settingsSubsectionAnchorKey } from "./settingsSections";
import type { AdminApi } from "./stores/usersStoreState";

export type ApiToken = components["schemas"]["AdminApiTokenOut"];
export type ApiTokenStatus = ApiToken["status"];
export type ApiArea = components["schemas"]["AdminApiAreaOut"];
export type ApiTokenListing = components["schemas"]["AdminApiTokensListOut"];
export type ApiTokenDraft = components["schemas"]["AdminApiTokenCreateBody"];
export type CreatedApiToken = components["schemas"]["AdminApiTokenCreatedOut"];
export type ApiTokenApi = {
  list: () => Promise<ApiTokenListing>;
  create: (draft: ApiTokenDraft) => Promise<CreatedApiToken>;
  revoke: (tokenId: number) => Promise<ApiToken>;
};

/** How much of the admin API a new token reaches. */
export type AccessPreset = "read" | "full" | "custom";
/** Per-area access in the custom preset; "write" includes reading. */
export type AreaAccess = "none" | "read" | "write";

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type ErrorEnvelope = { ok?: boolean; error?: string } | null | undefined;

const ERROR_KEYS: Record<string, [string, string]> = {
  scope_not_grantable: [
    "api_tokens_error_scope_not_grantable",
    "Tokens cannot manage administrators or other tokens.",
  ],
  unknown_scope_area: ["api_tokens_error_scopes", "Choose what the token may access."],
  invalid_scope: ["api_tokens_error_scopes", "Choose what the token may access."],
  scopes_required: ["api_tokens_error_scopes", "Choose what the token may access."],
  too_many_scopes: ["api_tokens_error_scopes", "Choose what the token may access."],
  token_name_required: ["api_tokens_error_name", "Give the token a name."],
  token_name_too_long: ["api_tokens_error_name", "Give the token a name."],
  api_token_not_found: ["api_tokens_error_not_found", "This token no longer exists."],
  forbidden: ["api_tokens_error_forbidden", "Only an owner can revoke another admin's token."],
};

function requestError(response: ErrorEnvelope, fallbackCode: string): Error {
  const code = (response && !response.ok && response.error) || fallbackCode;
  return Object.assign(new Error(code), { code });
}

/** A token request failure in the admin's language, never a bare error code. */
export function apiTokenErrorMessage(error: unknown, at: Translate): string {
  const code =
    error && typeof error === "object" && "code" in error ? String(error.code ?? "") : "";
  const [key, fallback] = ERROR_KEYS[code] ?? [
    "api_tokens_error_generic",
    "Could not save the token. Try again.",
  ];
  return at(key, {}, fallback);
}

/** Scope strings the backend expects for the chosen access. */
export function scopesForAccess(
  preset: AccessPreset,
  areaAccess: Readonly<Record<string, AreaAccess>>,
  highRisk: Iterable<string>
): string[] {
  const scopes = new Set<string>(highRisk);
  if (preset === "full") scopes.add("*");
  else if (preset === "read") scopes.add("*:read");
  else {
    for (const [area, access] of Object.entries(areaAccess)) {
      if (access !== "none") scopes.add(`${area}:${access}`);
    }
  }
  return [...scopes].sort();
}

/** Explicit scopes a wildcard never grants, in display order. */
export function highRiskScopes(areas: readonly ApiArea[]): string[] {
  const scopes: string[] = [];
  for (const area of areas) {
    if (area.high_risk_read) scopes.push(`${area.area}:read`);
    if (area.high_risk_write && area.write_operations) scopes.push(`${area.area}:write`);
  }
  return scopes;
}

/** Short human-readable access summary for the token list. */
export function describeScopes(scopes: readonly string[], at: Translate): string {
  const parts: string[] = [];
  const named: string[] = [];
  for (const scope of scopes) {
    if (scope === "*") parts.push(at("api_tokens_scope_full", {}, "Full access"));
    else if (scope === "*:read") parts.push(at("api_tokens_scope_read_all", {}, "Read everything"));
    else named.push(scope);
  }
  return [...parts, ...named].join(", ");
}

export function mcpEndpointUrl(origin: string, mcpPath: string): string {
  return `${origin.replace(/\/+$/, "")}${mcpPath}`;
}

/** The one-line command that connects Claude Code to this shop. */
export function claudeCodeCommand(endpoint: string, secret: string): string {
  return `claude mcp add --transport http minishop ${endpoint} --header "Authorization: Bearer ${secret}"`;
}

/** The token block's id inside the General settings section. */
export const API_TOKENS_SETTINGS_SUBSECTION = "api_tokens";

/** Lets the settings search find the token block, which has no settings fields of its own. */
export function apiTokensSettingsSearchEntry(at: Translate): SettingsSearchEntry {
  const title = at("api_tokens_title", {}, "API tokens and agents");
  const hint = at("api_tokens_hint", {}, "");
  return {
    key: "API_TOKENS",
    sectionId: "general",
    subsectionId: API_TOKENS_SETTINGS_SUBSECTION,
    label: title,
    description: hint,
    pathLabel: title,
    anchorKey: settingsSubsectionAnchorKey("general", API_TOKENS_SETTINGS_SUBSECTION),
    searchText: normalizeSettingsSearchText(
      [
        title,
        hint,
        at("api_tokens_search_keywords", {}, "API token key agent AI MCP"),
        "API_TOKENS",
      ].join(" ")
    ),
  };
}

export function createApiTokenApi(api: AdminApi): ApiTokenApi {
  return {
    async list() {
      const response = await api("/admin/api-tokens");
      if (!response?.ok || !("tokens" in response))
        throw requestError(response, "api_token_list_failed");
      return {
        tokens: response.tokens,
        areas: response.areas,
        mcp_path: response.mcp_path,
        token_prefix: response.token_prefix,
        is_owner: response.is_owner,
      };
    },
    async create(draft) {
      const response = await api("/admin/api-tokens", {
        method: "POST",
        body: JSON.stringify(draft),
      });
      if (!response?.ok || !("secret" in response)) {
        throw requestError(response, "api_token_create_failed");
      }
      return { token: response.token, secret: response.secret };
    },
    async revoke(tokenId) {
      const path = builtApiPath<"/api/admin/api-tokens/{token_id}/revoke">(
        `/admin/api-tokens/${encodeURIComponent(String(tokenId))}/revoke`
      );
      const response = await api(path, { method: "POST" });
      if (!response?.ok || !("token" in response)) {
        throw requestError(response, "api_token_revoke_failed");
      }
      return response.token;
    },
  };
}
