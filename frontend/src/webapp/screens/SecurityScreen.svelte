<script lang="ts">
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import {
    ArrowRight,
    CheckCircle2,
    Circle,
    Fingerprint,
    Gift,
    Key,
    Mail,
    Shield,
    Trash2,
  } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import Badge from "$components/ui/badge.svelte";
  import Card from "$components/ui/card.svelte";
  import { AttentionDot } from "$components/ui/index.js";
  import { authProviderName, orderAuthProviders } from "$lib/webapp/authHelpers.js";
  import type { ApiClient } from "$lib/webapp/publicApi.js";
  import {
    loginMethodRewardText,
    type LoginMethodLink,
    type LoginMethodReward,
  } from "$lib/webapp/rewardPresentation";
  import type { Translate, UserProfile, VoidAction } from "$lib/webapp/types.js";
  import ProviderLogo from "../auth/ProviderLogo.svelte";
  import ExternalOAuthBrowserHint from "../auth/ExternalOAuthBrowserHint.svelte";
  import { externalOAuthNeedsBrowser } from "$lib/webapp/externalOAuthBrowser.js";
  import DeviceCleanupPreference from "../security/DeviceCleanupPreference.svelte";
  import ChangeEmailDialog from "../security/ChangeEmailDialog.svelte";

  type ExternalIdentity = {
    provider?: string;
    email?: string | null;
    display_name?: string | null;
    can_unlink?: boolean;
  };
  type Passkey = {
    credential_id?: string;
    name?: string;
    created_at?: string | null;
    last_used_at?: string | null;
    backed_up?: boolean;
    device_type?: string | null;
    transports?: string[];
  };
  type AccountEmailAddress = {
    email?: string;
    verified?: boolean;
    is_primary?: boolean;
    is_notification?: boolean;
    sources?: string[];
  };
  type Props = {
    api: ApiClient["api"];
    authProviders?: string[];
    currentLang?: string;
    emailAuthEnabled?: boolean;
    emailChangeEnabled?: boolean;
    goSettings: VoidAction;
    loginMethodLink: LoginMethodLink;
    onrewardreceipt: (reward: LoginMethodReward) => void;
    openSetPasswordDialog: VoidAction;
    openSubscriptionReissueDialog?: VoidAction;
    subscriptionReissueBusy?: boolean;
    subscriptionReissueVisible?: boolean;
    t: Translate;
    telegramMiniAppContext?: boolean;
    user?: UserProfile;
  };

  let {
    api,
    authProviders = [],
    currentLang = "ru",
    emailAuthEnabled = true,
    emailChangeEnabled = true,
    goSettings,
    loginMethodLink,
    onrewardreceipt,
    openSetPasswordDialog,
    openSubscriptionReissueDialog = () => {},
    subscriptionReissueBusy = false,
    subscriptionReissueVisible = false,
    t,
    telegramMiniAppContext = false,
    user = {},
  }: Props = $props();

  const externalIdentities = $derived((user.external_identities || []) as ExternalIdentity[]);
  const passkeys = $derived((user.passkeys || []) as Passkey[]);
  const emailAddresses = $derived((user.email_addresses || []) as AccountEmailAddress[]);
  const externalProviders = $derived(
    orderAuthProviders([
      ...authProviders,
      ...externalIdentities.map((identity) => String(identity.provider || "")),
    ]).filter((provider) => !["telegram", "email", "passkey", "qr"].includes(provider))
  );
  const passkeyEnabled = $derived(authProviders.includes("passkey"));
  const externalBrowserRequired = $derived(
    externalProviders.some((provider) =>
      externalOAuthNeedsBrowser(provider, telegramMiniAppContext)
    )
  );
  const showPasskeys = $derived(passkeyEnabled || passkeys.length > 0);
  const emailEnabled = $derived(
    emailAuthEnabled && (authProviders.includes("email") || Boolean(user.email))
  );
  const telegramEnabled = $derived(authProviders.includes("telegram"));
  const rewards = $derived(user.login_method_rewards ?? []);
  const offers = $derived(
    new Map(
      rewards
        .filter((reward) => reward.status === "available")
        .map((reward) => [reward.method, reward])
    )
  );
  const receipts = $derived(rewards.filter((reward) => reward.status !== "available"));
  const rewardStatus = {
    awaiting_payment: "wa_reward_awaiting_payment",
    pending: "wa_reward_pending",
    applied: "wa_survey_bonus_credited",
    failed: "wa_reward_delivery_failed",
  } as const;
  let busy = $state(false);
  let status = $state("");
  let emailChangeOpen = $state(false);
  let selectedNotificationEmail = $state("");

  $effect(() => {
    if (!selectedNotificationEmail) {
      selectedNotificationEmail = String(user.notification_email || user.email || "");
    }
  });

  function externalLabel(identity: ExternalIdentity | undefined): string {
    return String(identity?.email || identity?.display_name || "");
  }

  function formatPasskeyDate(value: string | null | undefined): string {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    try {
      return new Intl.DateTimeFormat(currentLang, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
    } catch {
      return date.toLocaleString();
    }
  }

  function passkeyTransportLabel(transports: string[] | undefined): string {
    const labels = (transports || []).map((transport) => {
      if (transport === "internal") return t("wa_security_passkey_transport_internal");
      if (transport === "hybrid") return t("wa_security_passkey_transport_hybrid");
      if (transport === "usb") return "USB";
      if (transport === "nfc") return "NFC";
      if (transport === "ble") return "Bluetooth";
      return "";
    });
    return [...new Set(labels.filter(Boolean))].join(" · ");
  }

  function emailAddressSources(address: AccountEmailAddress): string {
    const labels = (address.sources || []).map((source) => {
      return authProviderName(source, t);
    });
    if (address.is_primary) labels.push(t("wa_security_primary_email", {}, "Primary"));
    return [...new Set(labels)].join(" · ");
  }

  async function chooseNotificationEmail(email: string): Promise<void> {
    if (!email || email === selectedNotificationEmail) return;
    busy = true;
    status = "";
    try {
      const response = await api("/account/email/notification", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      if (!response.ok) throw response;
      selectedNotificationEmail = email;
      status = t("wa_security_notification_email_updated", {}, "Notification email updated");
    } catch {
      status = t(
        "wa_security_notification_email_failed",
        {},
        "Could not update notification email"
      );
    } finally {
      busy = false;
    }
  }

  async function unlinkExternal(provider: string): Promise<void> {
    busy = true;
    status = "";
    try {
      const response = await api("/account/identities/unlink", {
        method: "POST",
        body: JSON.stringify({ provider }),
      });
      if (!response.ok) throw response;
      window.location.reload();
    } catch {
      status = t(
        "wa_security_provider_unlink_failed",
        {},
        "Could not unlink the last available login method"
      );
    } finally {
      busy = false;
    }
  }

  async function removePasskey(credentialId: string): Promise<void> {
    busy = true;
    status = "";
    try {
      const response = await api("/account/passkeys/delete", {
        method: "POST",
        body: JSON.stringify({ credential_id: credentialId }),
      });
      if (!response.ok) throw response;
      window.location.reload();
    } catch {
      status = t(
        "wa_security_passkey_delete_failed",
        {},
        "Could not remove the last available login method"
      );
    } finally {
      busy = false;
    }
  }

  $effect(() => {
    const value = new URLSearchParams(window.location.search).get("external_auth");
    if (!value) return;
    const [, result] = value.split(":", 2);
    status =
      result === "success"
        ? t("wa_security_provider_linked", {}, "Login provider linked")
        : t("wa_security_provider_failed", {}, "Could not link the login provider");
    const clean = new URL(window.location.href);
    clean.searchParams.delete("external_auth");
    window.history.replaceState(null, "", `${clean.pathname}${clean.search}${clean.hash}`);
  });
</script>

{#snippet methodDetails(method: string, label: string, primary = false)}
  {const reward = $derived(offers.get(method))}
  {#if label || reward}
    <span class="security-method-details">
      {#if primary}
        <strong>{label}</strong>
      {:else if label}
        <small>{label}</small>
      {/if}
      {#if reward}
        <Badge variant="success" wrap class="security-reward-badge">
          {loginMethodRewardText(reward, t, currentLang)}
        </Badge>
      {/if}
    </span>
  {/if}
{/snippet}

<main class="content with-nav security-screen">
  <Card class="security-overview-card">
    <ScreenHeading
      title={t("wa_security_title", {}, "Security")}
      subtitle={t("wa_security_hint", {}, "Manage how you sign in and recover access")}
      back={{ label: t("wa_back"), onclick: goSettings, railItem: true }}
    >
      {#snippet icon()}<Shield />{/snippet}
    </ScreenHeading>
  </Card>

  {#if receipts.length}
    <Card class="security-card">
      <h2>{t("wa_login_reward_receipts_title")}</h2>
      <div class="settings-list">
        {#each receipts as reward (reward.method)}
          {#if reward.status !== "available"}
            <button type="button" class="settings-row" onclick={() => onrewardreceipt(reward)}>
              <Gift size={21} />
              <span>
                <strong>{authProviderName(reward.method, t)}</strong>
                <small>{t(rewardStatus[reward.status])}</small>
              </span>
              <ArrowRight size={17} />
            </button>
          {/if}
        {/each}
      </div>
    </Card>
  {/if}

  {#if subscriptionReissueVisible}
    <Card class="security-card">
      <h2>{t("wa_security_subscription_access", {}, "Subscription access")}</h2>
      <div class="settings-list">
        <button
          data-webapp-action="open-subscription-reissue"
          class="settings-row settings-row-subscription-reissue"
          type="button"
          onclick={openSubscriptionReissueDialog}
          disabled={subscriptionReissueBusy}
        >
          <Key size={21} />
          <span>
            <strong>{t("wa_subscription_reissue_action")}</strong>
            <small>{t("wa_settings_subscription_reissue_hint")}</small>
          </span>
          <ArrowRight size={17} />
        </button>
      </div>
    </Card>
  {/if}

  <Card class="security-card">
    <h2>{t("wa_security_login_methods", {}, "Login methods")}</h2>
    {#if [...offers.values()].some((reward) => reward.requires_purchase)}
      <p class="security-reward-conditions">{t("wa_login_reward_offer_after_purchase")}</p>
    {/if}
    <div class="settings-list security-methods">
      {#if telegramEnabled}
        <button
          class="settings-row attention-wrap"
          type="button"
          onclick={user.telegram_linked ? undefined : () => loginMethodLink.start("telegram")}
          disabled={loginMethodLink.busy}
        >
          {#if !user.telegram_linked}<AttentionDot />{/if}
          <ProviderLogo provider="telegram" size={21} />
          <span>
            <strong>Telegram</strong>
            {@render methodDetails(
              "telegram",
              t(user.telegram_linked ? "wa_settings_linked" : "wa_settings_link_telegram_action")
            )}
          </span>
          {#if user.telegram_linked}<CheckCircle2 size={18} />{:else}<ArrowRight size={17} />{/if}
        </button>
      {/if}
      {#if emailEnabled}
        {#if user.email && !emailChangeEnabled}
          <div class="settings-row security-email-change-disabled">
            <Mail size={21} />
            <span>
              <strong>{user.email}</strong>
              <small>{t("wa_security_email_change_disabled")}</small>
            </span>
          </div>
        {:else}
          <button
            class="settings-row attention-wrap"
            type="button"
            onclick={user.email
              ? () => (emailChangeOpen = true)
              : () => loginMethodLink.start("email")}
            disabled={busy || loginMethodLink.busy}
          >
            {#if !user.email}<AttentionDot />{/if}
            <Mail size={21} />
            <span>
              <strong>{user.email || t("wa_settings_link_email_action")}</strong>
              {@render methodDetails("email", user.email ? t("wa_security_change_email") : "")}
            </span>
            <ArrowRight size={17} />
          </button>
        {/if}
        {#if user.email_verified}
          <button class="settings-row" type="button" onclick={openSetPasswordDialog}>
            <Key size={21} />
            <span>
              <strong
                >{user.password_auth_enabled
                  ? t("wa_settings_change_password_action")
                  : t("wa_settings_set_password_action")}</strong
              >
              <small>{t("wa_security_password_hint", {}, "Email and password login")}</small>
            </span>
            <ArrowRight size={17} />
          </button>
        {/if}
      {/if}
      {#each externalProviders as provider (provider)}
        {const identity = $derived(externalIdentities.find((item) => item.provider === provider))}
        {const label = $derived(authProviderName(provider, t))}
        {#if identity}
          <div class="settings-row security-deletable-row">
            <ProviderLogo {provider} size={21} />
            <span><strong>{label}</strong><small>{externalLabel(identity)}</small></span>
            {#if identity.can_unlink}
              <button
                class="security-delete"
                type="button"
                aria-label={t("wa_security_unlink_named_provider", { provider: label })}
                onclick={() => unlinkExternal(provider)}
                disabled={busy}><Trash2 size={17} /></button
              >
            {/if}
          </div>
        {:else}
          <button
            class="settings-row attention-wrap"
            type="button"
            onclick={() => loginMethodLink.start(provider)}
            disabled={busy ||
              loginMethodLink.busy ||
              externalOAuthNeedsBrowser(provider, telegramMiniAppContext)}
          >
            {#if offers.has(provider)}<AttentionDot />{/if}
            <ProviderLogo {provider} size={21} />
            <span>
              <strong>{label}</strong>
              {@render methodDetails(
                provider,
                t(
                  externalOAuthNeedsBrowser(provider, telegramMiniAppContext)
                    ? "wa_external_oauth_link_in_browser"
                    : "wa_security_link_provider"
                )
              )}
            </span>
            <ArrowRight size={17} />
          </button>
        {/if}
      {/each}
    </div>
    {#if externalBrowserRequired}
      <ExternalOAuthBrowserHint {t} security />
    {/if}
  </Card>

  {#if emailAuthEnabled && emailAddresses.length}
    <Card class="security-card">
      <div class="security-card-head">
        <div>
          <h2>{t("wa_security_notification_email", {}, "Notification email")}</h2>
          <p>
            {t(
              "wa_security_notification_email_hint",
              {},
              "Choose where account and subscription notifications are delivered"
            )}
          </p>
        </div>
      </div>
      <div class="settings-list security-email-addresses">
        {#each emailAddresses as address (address.email)}
          {const addressEmail = $derived(String(address.email || ""))}
          {const selected = $derived(addressEmail === selectedNotificationEmail)}
          <button
            class={["settings-row security-notification-email-row", { "is-selected": selected }]}
            type="button"
            onclick={() => chooseNotificationEmail(addressEmail)}
            disabled={busy || !address.verified}
          >
            <span class="security-email-source-logos" aria-hidden="true">
              {#each [...new Set(address.sources || [])].filter((source) => source !== "email") as provider (provider)}
                <ProviderLogo {provider} size={19} />
              {/each}
              {#if !address.sources?.some((source) => source !== "email")}
                <Mail size={19} />
              {/if}
            </span>
            <span>
              <strong>{addressEmail}</strong>
              <small>{emailAddressSources(address)}</small>
            </span>
            {#if selected}<CheckCircle2 size={18} />{:else}<Circle size={18} />{/if}
          </button>
        {/each}
      </div>
    </Card>
  {/if}

  {#if showPasskeys}
    <Card class="security-card">
      <div class="security-card-head">
        <div>
          <h2>{t("wa_security_passkeys", {}, "Passkeys")}</h2>
          <p>{t("wa_security_passkeys_hint", {}, "Sign in with biometrics or your device PIN")}</p>
        </div>
        {#if passkeyEnabled && !offers.has("passkey")}
          <Button
            size="sm"
            onclick={() => loginMethodLink.start("passkey")}
            disabled={busy || loginMethodLink.busy}
          >
            <Fingerprint size={16} />{t(
              loginMethodLink.needsBrowser("passkey") ? "wa_external_oauth_open_browser" : "wa_add"
            )}
          </Button>
        {/if}
      </div>
      {#if passkeyEnabled && offers.has("passkey")}
        <button
          class="settings-row attention-wrap"
          type="button"
          onclick={() => loginMethodLink.start("passkey")}
          disabled={busy || loginMethodLink.busy}
        >
          <AttentionDot />
          <Fingerprint size={21} />
          {@render methodDetails(
            "passkey",
            t(
              loginMethodLink.needsBrowser("passkey")
                ? "wa_external_oauth_open_browser"
                : "wa_login_reward_add_passkey"
            ),
            true
          )}
          <ArrowRight size={17} />
        </button>
      {/if}
      {#if passkeys.length}
        <div class="security-passkey-list">
          {#each passkeys as passkey (passkey.credential_id)}
            <div
              class="settings-row settings-row-linked security-deletable-row security-passkey-row"
            >
              <Fingerprint size={21} />
              <div class="security-passkey-content">
                <strong>{passkey.name || t("wa_security_passkey_default_name")}</strong>
                <div class="security-passkey-meta">
                  <small
                    >{passkey.backed_up || passkey.device_type === "multi_device"
                      ? t("wa_security_passkey_synced", {}, "Synced")
                      : t("wa_security_passkey_device", {}, "This device")}</small
                  >
                  {#if passkeyTransportLabel(passkey.transports)}
                    <small>{passkeyTransportLabel(passkey.transports)}</small>
                  {/if}
                  {#if formatPasskeyDate(passkey.created_at)}
                    <small
                      >{t("wa_security_passkey_created", {
                        date: formatPasskeyDate(passkey.created_at),
                      })}</small
                    >
                  {/if}
                  {#if formatPasskeyDate(passkey.last_used_at)}
                    <small
                      >{t("wa_security_passkey_last_used", {
                        date: formatPasskeyDate(passkey.last_used_at),
                      })}</small
                    >
                  {/if}
                </div>
              </div>
              <button
                class="security-delete"
                type="button"
                aria-label={t("wa_delete")}
                onclick={() => removePasskey(String(passkey.credential_id || ""))}
                disabled={busy}><Trash2 size={17} /></button
              >
            </div>
          {/each}
        </div>
      {:else if !offers.has("passkey")}
        <p class="security-empty">{t("wa_security_no_passkeys", {}, "No passkeys added yet")}</p>
      {/if}
    </Card>
  {/if}
  {#if status || loginMethodLink.status}
    <p class="security-status" role="status">{status || loginMethodLink.status}</p>
  {/if}
  <DeviceCleanupPreference {api} {t} />
</main>

{#if emailAuthEnabled && user.email}
  <ChangeEmailDialog
    {api}
    currentEmail={String(user.email)}
    open={emailChangeOpen}
    onclose={() => (emailChangeOpen = false)}
    {t}
  />
{/if}

<style>
  .settings-row .security-method-details {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--role-space-1, 4px) var(--role-space-2, 8px);
  }
  @media (min-width: 720px) {
    .settings-row .security-method-details {
      flex-direction: row;
      flex-wrap: wrap;
      align-items: center;
    }
  }
  :global(.security-screen .security-reward-badge) {
    display: inline-flex;
    line-height: 1.3;
  }
  .security-reward-conditions {
    margin: 0;
    color: var(--muted);
  }
</style>
