<script lang="ts">
  import { onMount, tick } from "svelte";
  import { getApiTokenApi } from "$lib/admin/context";
  import { Checkbox, Input } from "$components/ui/index.js";
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import {
    AdminBadge,
    AdminButton,
    AdminField,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import { fmtDateTime } from "$lib/admin/format";
  import { copyTextToClipboard } from "$lib/webapp/clipboard";
  import {
    apiTokenErrorMessage,
    claudeCodeCommand,
    describeScopes,
    highRiskScopes,
    mcpEndpointUrl,
    scopesForAccess,
    type AccessPreset,
    type ApiToken,
    type ApiTokenListing,
    type AreaAccess,
    type CreatedApiToken,
  } from "$lib/admin/apiTokenApi";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type BadgeVariant = "success" | "danger" | "muted";

  let { at }: { at: TranslateFn } = $props();
  const tokenApi = getApiTokenApi();
  let listing = $state<ApiTokenListing | null>(null);
  let name = $state("");
  let preset = $state<AccessPreset>("read");
  let expiry = $state("90");
  let areaAccess = $state<Record<string, AreaAccess>>({});
  let highRisk = $state<string[]>([]);
  let created = $state<CreatedApiToken | null>(null);
  let secretPanel: HTMLDivElement | undefined = $state();
  let copied = $state("");
  let busy = $state(false);
  let error = $state("");

  const endpoint = $derived(
    listing && typeof window !== "undefined"
      ? mcpEndpointUrl(window.location.origin, listing.mcp_path)
      : ""
  );
  const riskScopes = $derived(listing ? highRiskScopes(listing.areas) : []);
  const scopes = $derived(scopesForAccess(preset, areaAccess, highRisk));
  const canCreate = $derived(Boolean(name.trim()) && scopes.length > 0);

  async function load(): Promise<void> {
    error = "";
    try {
      listing = await tokenApi.list();
    } catch {
      error = at("api_tokens_load_failed", {}, "Could not load API tokens.");
    }
  }

  onMount(() => {
    void load();
  });

  async function copy(value: string): Promise<void> {
    copied = (await copyTextToClipboard(value)) ? value : "";
  }

  function setAreaAccess(area: string, access: AreaAccess): void {
    areaAccess = { ...areaAccess, [area]: access };
  }

  function toggleRisk(scope: string, checked: boolean): void {
    highRisk = checked ? [...highRisk, scope] : highRisk.filter((item) => item !== scope);
  }

  function dismissSecret(): void {
    created = null;
    copied = "";
  }

  function accessLabel(access: string): string {
    return access === "write"
      ? at("api_tokens_access_write", {}, "change")
      : at("api_tokens_access_read", {}, "read");
  }

  function riskLabel(scope: string): string {
    const [area, access] = scope.split(":");
    return `${area} · ${accessLabel(access)}`;
  }

  function statusVariant(status: ApiToken["status"]): BadgeVariant {
    if (status === "active") return "success";
    return status === "revoked" ? "danger" : "muted";
  }

  function statusLabel(status: ApiToken["status"]): string {
    if (status === "active") return at("api_tokens_status_active", {}, "Active");
    if (status === "revoked") return at("api_tokens_status_revoked", {}, "Revoked");
    return at("api_tokens_status_expired", {}, "Expired");
  }

  function tokenMeta(token: ApiToken): string {
    const parts: string[] = [];
    if (!token.is_own && token.owner_label) parts.push(token.owner_label);
    if (token.status === "revoked") {
      parts.push(
        at("api_tokens_revoked_at", { date: fmtDateTime(token.revoked_at) }, "Revoked {date}")
      );
    } else if (token.expires_at) {
      parts.push(
        at("api_tokens_expires_at", { date: fmtDateTime(token.expires_at) }, "Expires {date}")
      );
    } else {
      parts.push(at("api_tokens_never_expires", {}, "Never expires"));
    }
    parts.push(
      token.last_used_at
        ? at("api_tokens_last_used", { date: fmtDateTime(token.last_used_at) }, "Used {date}")
        : at("api_tokens_never_used", {}, "Never used")
    );
    if (token.last_used_ip) parts.push(token.last_used_ip);
    return parts.join(" · ");
  }

  async function create(): Promise<void> {
    if (busy || !canCreate) return;
    busy = true;
    error = "";
    try {
      created = await tokenApi.create({
        name: name.trim(),
        scopes,
        expires_in_days: expiry === "never" ? null : Number(expiry),
      });
      copied = "";
      name = "";
      highRisk = [];
      await tick();
      secretPanel?.focus();
      await load();
    } catch (cause) {
      error = apiTokenErrorMessage(cause, at);
    } finally {
      busy = false;
    }
  }

  async function revoke(token: ApiToken): Promise<void> {
    if (busy) return;
    if (
      typeof window !== "undefined" &&
      !window.confirm(
        at(
          "api_tokens_revoke_confirm",
          { name: token.name },
          "Revoke {name}? Agents using it lose access at once."
        )
      )
    )
      return;
    busy = true;
    error = "";
    try {
      await tokenApi.revoke(token.token_id);
      if (created?.token.token_id === token.token_id) dismissSecret();
      await load();
    } catch (cause) {
      error = apiTokenErrorMessage(cause, at);
    } finally {
      busy = false;
    }
  }
</script>

{#if listing}
  <div class="api-tokens">
    <p class="admin-muted">
      {at(
        "api_tokens_hint",
        {},
        "Tokens let AI agents work with the admin API under your account. Connect MCP clients to the endpoint below."
      )}
    </p>
    <CopyLinkField
      variant="admin"
      stackOnPhone
      value={endpoint}
      inputLabel={at("api_tokens_mcp_endpoint", {}, "MCP endpoint")}
      copyLabel={copied === endpoint
        ? at("api_tokens_copied", {}, "Copied")
        : at("api_tokens_copy", {}, "Copy")}
      copied={copied === endpoint}
      oncopy={(value) => void copy(value)}
    />

    {#if created}
      <div class="api-token-secret" role="status" tabindex="-1" bind:this={secretPanel}>
        <strong
          >{at("api_tokens_created_title", { name: created.token.name }, "{name} is ready")}</strong
        >
        <p class="admin-muted">
          {at(
            "api_tokens_created_hint",
            {},
            "Copy the token now: it is not shown again. Anyone holding it acts as you within its access."
          )}
        </p>
        <CopyLinkField
          variant="admin"
          stackOnPhone
          value={created.secret}
          inputLabel={at("api_tokens_secret", {}, "Token")}
          copyLabel={copied === created.secret
            ? at("api_tokens_copied", {}, "Copied")
            : at("api_tokens_copy", {}, "Copy")}
          copied={copied === created.secret}
          oncopy={(value) => void copy(value)}
        />
        <CopyLinkField
          variant="admin"
          stackOnPhone
          value={claudeCodeCommand(endpoint, created.secret)}
          inputLabel={at("api_tokens_claude_code", {}, "Claude Code command")}
          copyLabel={copied === claudeCodeCommand(endpoint, created.secret)
            ? at("api_tokens_copied", {}, "Copied")
            : at("api_tokens_copy", {}, "Copy")}
          copied={copied === claudeCodeCommand(endpoint, created.secret)}
          oncopy={(value) => void copy(value)}
        />
        <div>
          <AdminButton size="sm" onclick={dismissSecret}>
            {at("api_tokens_done", {}, "Done")}
          </AdminButton>
        </div>
      </div>
    {/if}

    <div class="api-token-form">
      <AdminField label={at("api_tokens_name", {}, "Name")}>
        <Input
          bind:value={name}
          maxlength={64}
          placeholder={at("api_tokens_name_placeholder", {}, "For example, Claude Code")}
        />
      </AdminField>
      <AdminField label={at("api_tokens_access", {}, "Access")}>
        <AdminSelect
          value={preset}
          items={[
            { value: "read", label: at("api_tokens_scope_read_all", {}, "Read everything") },
            { value: "full", label: at("api_tokens_scope_full", {}, "Full access") },
            { value: "custom", label: at("api_tokens_scope_custom", {}, "Choose sections") },
          ]}
          ariaLabel={at("api_tokens_access", {}, "Access")}
          onValueChange={(value) => (preset = value as AccessPreset)}
        />
      </AdminField>
      <AdminField label={at("api_tokens_expiry", {}, "Expires")}>
        <AdminSelect
          value={expiry}
          items={[
            { value: "7", label: at("api_tokens_expiry_days", { days: 7 }, "In {days} days") },
            { value: "30", label: at("api_tokens_expiry_days", { days: 30 }, "In {days} days") },
            { value: "90", label: at("api_tokens_expiry_days", { days: 90 }, "In {days} days") },
            { value: "365", label: at("api_tokens_expiry_days", { days: 365 }, "In {days} days") },
            { value: "never", label: at("api_tokens_never_expires", {}, "Never expires") },
          ]}
          ariaLabel={at("api_tokens_expiry", {}, "Expires")}
          onValueChange={(value) => (expiry = value)}
        />
      </AdminField>
    </div>

    {#if preset === "custom"}
      <div class="api-token-areas">
        {#each listing.areas.filter((item) => !item.high_risk_read && (item.read_operations || !item.high_risk_write)) as area (area.area)}
          <div class="api-token-area">
            <AdminField label={area.area}>
              <AdminSelect
                value={Object.hasOwn(areaAccess, area.area) ? areaAccess[area.area] : "none"}
                items={[
                  { value: "none", label: at("api_tokens_access_none", {}, "no access") },
                  ...(area.read_operations ? [{ value: "read", label: accessLabel("read") }] : []),
                  ...(area.write_operations && !area.high_risk_write
                    ? [{ value: "write", label: accessLabel("write") }]
                    : []),
                ]}
                ariaLabel={area.area}
                onValueChange={(value) => setAreaAccess(area.area, value as AreaAccess)}
              />
            </AdminField>
          </div>
        {/each}
      </div>
    {/if}

    {#if riskScopes.length}
      <div class="api-token-risk">
        <strong>{at("api_tokens_high_risk", {}, "High-risk actions")}</strong>
        <p class="admin-muted">
          {at(
            "api_tokens_high_risk_hint",
            {},
            "Never included in presets. Tick only what the agent really needs."
          )}
        </p>
        {#each riskScopes as scope (scope)}
          <label class="api-token-risk-item">
            <Checkbox
              checked={highRisk.includes(scope)}
              ariaLabel={riskLabel(scope)}
              onCheckedChange={(checked) => toggleRisk(scope, checked)}
            />
            {riskLabel(scope)}
          </label>
        {/each}
      </div>
    {/if}

    <div>
      <AdminButton
        size="sm"
        variant="primary"
        disabled={busy || !canCreate || !!created}
        onclick={create}
      >
        {at("api_tokens_create", {}, "Create token")}
      </AdminButton>
    </div>
    {#if error}<p class="admin-error" role="alert">{error}</p>{/if}

    <div class="api-token-list">
      {#if !listing.tokens.length}
        <p class="admin-muted">{at("api_tokens_empty", {}, "No tokens yet.")}</p>
      {/if}
      {#each listing.tokens as token (token.token_id)}
        <div class="api-token-row">
          <div class="api-token-main">
            <strong>{token.name}</strong>
            <span class="admin-muted"
              >{listing.token_prefix}…{token.token_hint} · {describeScopes(token.scopes, at)}</span
            >
            <span class="admin-muted">{tokenMeta(token)}</span>
          </div>
          <AdminBadge variant={statusVariant(token.status)}>{statusLabel(token.status)}</AdminBadge>
          {#if token.status === "active"}
            <AdminButton size="sm" disabled={busy} onclick={() => void revoke(token)}>
              {at("api_tokens_revoke", {}, "Revoke")}
            </AdminButton>
          {/if}
        </div>
      {/each}
    </div>
  </div>
{:else if error}
  <div class="api-tokens">
    <p class="admin-error" role="alert">{error}</p>
    <div><AdminButton size="sm" onclick={load}>{at("retry", {}, "Retry")}</AdminButton></div>
  </div>
{:else}
  <p class="api-tokens admin-muted" role="status">{at("loading", {}, "Loading…")}</p>
{/if}

<style>
  .api-tokens,
  .api-token-list,
  .api-token-secret,
  .api-token-risk {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    overflow-wrap: anywhere;
    gap: 0.75rem;
  }
  .api-tokens {
    padding: 1rem;
  }
  .api-tokens p {
    margin: 0;
  }
  .api-token-secret {
    padding: 0.75rem;
    border: 1px solid var(--admin-border);
    border-radius: 0.5rem;
  }
  .api-token-form {
    display: grid;
    gap: 0.75rem;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr));
  }
  .api-token-areas {
    display: grid;
    gap: 0.5rem;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 16rem), 1fr));
  }
  .api-token-area {
    min-width: 0;
  }
  .api-token-row,
  .api-token-risk-item {
    display: flex;
    align-items: center;
    gap: 0.75rem;
  }
  .api-token-main {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .api-token-row {
    flex-wrap: wrap;
  }
  .api-token-risk {
    gap: 0.5rem;
  }
  .api-token-risk-item {
    font-size: 0.875rem;
  }
  .api-token-main {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 0.125rem;
  }
  @media (max-width: 36rem) {
    .api-token-main {
      flex-basis: 100%;
    }
    .api-token-row {
      justify-content: space-between;
    }
  }
</style>
