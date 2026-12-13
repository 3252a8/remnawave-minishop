<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { FileText } from "$components/ui/icons.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  let {
    at,
    configuredValue,
    onOpenSettingsPath,
  }: {
    at: TranslateFn;
    configuredValue: (key: string) => boolean;
    onOpenSettingsPath: (path: string[]) => void;
  } = $props();
  const emailReady = $derived(
    configuredValue("QA_AUTH_ENABLED") ||
      ["SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM_EMAIL"].every(
        configuredValue
      )
  );
  const telegramReady = $derived(configuredValue("TELEGRAM_OAUTH_CLIENT_ID"));
</script>

<div class="admin-login-method-hints">
  {#if configuredValue("EMAIL_LOGIN_ENABLED") && !emailReady}
    <div class="admin-settings-warning">
      <FileText size={18} />
      <div class="admin-settings-warning-copy">
        <strong>{at("settings_login_email_setup_title", {}, "Email needs SMTP")}</strong>
        <p>
          {at(
            "settings_login_email_setup_hint",
            {},
            "Configure SMTP before enabling email codes and password recovery."
          )}
        </p>
      </div>
      <AdminButton
        class="admin-settings-warning-action"
        size="sm"
        variant="ghost"
        onclick={() => onOpenSettingsPath(["email", "smtp"])}
      >
        {at("settings_login_open_smtp", {}, "Open SMTP")}
      </AdminButton>
    </div>
  {/if}
  {#if configuredValue("TELEGRAM_LOGIN_ENABLED") && !telegramReady}
    <div class="admin-settings-warning">
      <FileText size={18} />
      <div class="admin-settings-warning-copy">
        <strong>{at("settings_login_telegram_setup_title", {}, "Telegram bot setup")}</strong>
        <p>
          {at(
            "settings_login_telegram_setup_hint",
            {},
            "A bot token and Telegram Login client are required outside Telegram Mini Apps."
          )}
        </p>
      </div>
      <AdminButton
        class="admin-settings-warning-action"
        size="sm"
        variant="ghost"
        onclick={() => onOpenSettingsPath(["login_methods", "telegram"])}
      >
        {at("settings_login_open_telegram", {}, "Open Telegram")}
      </AdminButton>
    </div>
  {/if}
</div>
