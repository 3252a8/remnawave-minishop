<script lang="ts">
  import { ExternalLink, FileText } from "$components/ui/icons.js";
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import { copyTextToClipboard } from "$lib/webapp/clipboard.js";
  import {
    loginProviderCallbackUrl,
    loginProviderGuideUrl,
    loginProviderHelpHint,
    loginProviderHelpTitle,
    loginProviderOfficialUrl,
    type LoginProvider,
  } from "$lib/admin/loginProviderSetup.js";
  import { getSettingsPage } from "./settingsPage.svelte";

  // What to enter in the console of a sign-in service, ready to copy.
  let { provider }: { provider: LoginProvider | "passkey" } = $props();

  const page = getSettingsPage();
  const at = $derived(page.tools.at);
  let copied = $state(false);
  const callback = $derived(
    provider === "passkey"
      ? ""
      : loginProviderCallbackUrl(
          provider,
          String(page.tools.effective("SUBSCRIPTION_MINI_APP_URL") || ""),
          window.location.origin
        )
  );
  const callbackLabel = $derived(
    provider === "google"
      ? at("settings_login_google_redirect_uris_label", {}, "Authorized redirect URIs")
      : provider === "yandex"
        ? at("settings_login_yandex_redirect_uri_label", {}, "Redirect URI")
        : at("settings_login_discord_redirect_uri_label", {}, "Redirect URL")
  );
</script>

<div class="login-help">
  <div>
    <strong>{loginProviderHelpTitle(provider, at)}</strong>
    <p>{loginProviderHelpHint(provider, at)}</p>
  </div>
  <dl>
    {#if provider === "google"}
      <dt>{at("settings_login_google_js_origins_label", {}, "Authorized JavaScript origins")}</dt>
      <dd>{at("settings_login_google_js_origins_not_required")}</dd>
    {:else if provider === "yandex"}
      <dt>{at("settings_login_yandex_platform_label", {}, "Platform")}</dt>
      <dd>{at("settings_login_yandex_platform_value", {}, "Web services")}</dd>
    {/if}
    {#if callback}
      <dt>{callbackLabel}</dt>
      <dd>
        <CopyLinkField
          variant="admin"
          value={callback}
          inputLabel={callbackLabel}
          copyLabel={at(copied ? "copied" : "copy", {}, "Copy")}
          {copied}
          oncopy={async (value) => (copied = await copyTextToClipboard(value))}
        />
      </dd>
    {/if}
    {#if provider === "yandex"}
      <dt>{at("settings_login_yandex_permissions_label", {}, "Permissions")}</dt>
      <dd><code>login:email · login:info · login:avatar</code></dd>
    {:else if provider === "discord"}
      <dt>{at("settings_login_discord_scopes_label", {}, "OAuth2 scopes")}</dt>
      <dd><code>identify · email</code></dd>
    {/if}
  </dl>
  <div class="login-help-links">
    <a
      class="admin-btn admin-btn-sm admin-btn-ghost"
      href={loginProviderGuideUrl(provider, page.repositoryUrl)}
      target="_blank"
      rel="noreferrer noopener"
      ><FileText size={13} /><span>{at("settings_login_open_guide", {}, "Setup guide")}</span></a
    >
    <a
      class="admin-btn admin-btn-sm admin-btn-ghost"
      href={loginProviderOfficialUrl(provider)}
      target="_blank"
      rel="noreferrer noopener"
      ><ExternalLink size={13} /><span
        >{at("settings_login_open_official", {}, "Official docs")}</span
      ></a
    >
  </div>
</div>

<style>
  .login-help {
    display: grid;
    gap: 10px;
    padding: 14px 18px;
    border-bottom: 1px solid var(--admin-border);
    background: color-mix(in srgb, var(--admin-surface-2) 60%, transparent);
    font-size: 13px;
  }
  p {
    margin: 2px 0 0;
    color: var(--admin-muted);
    line-height: 1.45;
  }
  dl {
    display: grid;
    grid-template-columns: minmax(120px, 190px) minmax(0, 1fr);
    align-items: center;
    gap: 6px 14px;
    margin: 0;
  }
  dt {
    color: var(--admin-muted);
  }
  dd {
    min-width: 0;
    margin: 0;
    overflow-wrap: anywhere;
  }
  .login-help-links {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  @media (max-width: 560px) {
    dl {
      grid-template-columns: minmax(0, 1fr);
    }
    dt:not(:first-child) {
      margin-top: 4px;
    }
  }
</style>
