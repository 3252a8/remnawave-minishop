<script lang="ts">
  import type { Snippet } from "svelte";
  import { paymentSettingImage } from "$lib/webapp/paymentIconImage";
  import {
    Activity,
    Fingerprint,
    Gift,
    Home,
    LifeBuoy,
    Mail,
    Settings,
    Smartphone,
    TriangleAlert,
    Wallet,
  } from "$components/ui/icons.js";
  import type { SettingsScreenId } from "$lib/admin/settingsLayout";
  import ProviderLogo from "../../../webapp/auth/ProviderLogo.svelte";
  import BuilderPreviewPane from "../../builder/BuilderPreviewPane.svelte";
  import BuilderSegmented from "../../builder/BuilderSegmented.svelte";
  import type { ShownPayment } from "./paymentWords";
  import { getSettingsPage } from "./settingsPage.svelte";

  // What the customer meets because of the settings on the screen: the ways to pay and to
  // sign in, a message of the bot, the closed shop. A drawing with the shop's own words, not
  // its theme: the look belongs to «Appearance» and has a preview of its own there.
  let {
    screen: view,
    payments = [],
    selected = "",
    loginMethods = [],
    placeBeside = false,
    device = $bindable<"phone" | "desktop">("phone"),
    large,
    telegram,
    telegramTools,
  }: {
    screen: SettingsScreenId;
    payments?: readonly ShownPayment[];
    /** The button being edited. */
    selected?: string;
    /** The ways to sign in that are on. */
    loginMethods?: readonly string[];
    /** The setting beside the preview already chooses between the cabinet and Telegram. */
    placeBeside?: boolean;
    device?: "phone" | "desktop";
    large?: { on: boolean; toggle: () => void };
    /** The bot's menu as the server drew it, with what it is drawn for. */
    telegram?: Snippet;
    telegramTools?: Snippet;
  } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  const DESKTOP_WIDTH = 1080;

  let channel = $state("telegram");
  let screenNode = $state<HTMLElement | null>(null);
  let scale = $state(1);
  $effect(() => {
    if (device !== "desktop" || !screenNode) return;
    const node = screenNode;
    const sizes = new ResizeObserver(() => (scale = node.clientWidth / DESKTOP_WIDTH));
    sizes.observe(node);
    return () => sizes.disconnect();
  });

  const on = (key: string) => Boolean(tools.effective(key));
  const title = $derived(String(tools.effective("WEBAPP_TITLE") || "Minishop"));
  const closed = $derived(on("MAINTENANCE_MODE_ENABLED"));
  const days = $derived(Number(tools.effective("SUBSCRIPTION_NOTIFY_DAYS_BEFORE")) || 0);
  const menuMode = $derived(String(tools.effective("TELEGRAM_CHAT_MENU_MODE") || ""));
  const menuText = $derived(String(tools.effective("TELEGRAM_CHAT_MENU_TEXT") || ""));
  const external = $derived(loginMethods.filter((id) => id !== "email"));
  const reminder = $derived(at("settings_preview_expires", { days }));
  const kind = $derived(
    view === "bot" || view === "menu-buttons"
      ? "telegram"
      : view === "payments"
        ? page.wordsPlace === "telegram"
          ? "telegram"
          : "cabinet"
        : view === "notifications"
          ? channel
          : view === "login-methods" || closed
            ? "page"
            : "cabinet"
  );
  const NAV = [Home, Gift, Smartphone, LifeBuoy, Settings] as const;
  const labels = $derived({
    device: at("theme_builder_preview_device"),
    phone: at("theme_builder_preview_phone"),
    desktop: at("theme_builder_preview_desktop"),
    note: at("settings_preview_note"),
    large: at("theme_builder_preview_large"),
    back: at("theme_builder_preview_back"),
  });
</script>

{#snippet paymentMark(payment: ShownPayment)}
  {const image = $derived(paymentSettingImage(payment.icon, payment.logo) || payment.logo)}
  {const Icon = $derived(page.icon(payment.icon))}
  {#if Icon}<Icon size={18} />{:else if image}<img src={image} alt="" />{:else}<Wallet
      size={18}
    />{/if}
{/snippet}

{#snippet message(text: string, buttons: readonly { id: string; text: string }[])}
  <p class="sp-message">{text}</p>
  <div class="sp-keys">
    {#each buttons as button (button.id)}
      <span class={{ "is-selected": Boolean(selected) && button.id === selected }}
        >{button.text}</span
      >
    {/each}
  </div>
{/snippet}

{#snippet chat()}
  <div class="sp-chat">
    {#if view === "payments"}
      {@render message(
        at("settings_preview_choose_payment"),
        payments.map((item) => ({
          id: item.id,
          text: [item.emoji, item.telegramLabel].filter(Boolean).join(" "),
        }))
      )}
    {:else if view === "notifications"}
      {#if on("SUBSCRIPTION_NOTIFICATIONS_ENABLED")}
        {@render message(reminder, [{ id: "renew", text: at("settings_preview_renew") }])}
      {:else}<p class="sp-none">{at("settings_preview_no_messages")}</p>{/if}
    {:else}
      <p class="sp-message is-own">/start</p>
      {#if String(tools.effective("REQUIRED_CHANNEL_ID") || "0") !== "0"}
        {@render message(at("settings_preview_join"), [
          { id: "channel", text: at("settings_preview_open_channel") },
          { id: "joined", text: at("settings_preview_joined") },
        ])}
      {:else}
        {@render message(
          at(
            on("DISABLE_WELCOME_MESSAGE")
              ? "settings_preview_choose_action"
              : "settings_preview_welcome"
          ),
          [
            { id: "cabinet", text: at("telegram_menu_button_personal_account") },
            ...(on("TELEGRAM_BOT_MENU_DISABLED")
              ? []
              : [{ id: "bot", text: at("telegram_menu_button_bot_interface") }]),
          ]
        )}
      {/if}
    {/if}
  </div>
{/snippet}

{#snippet telegramWindow()}
  <div class="sp-telegram">
    <header>
      <span aria-hidden="true">🤖</span><strong>{at("telegram_menu_preview_bot")}</strong>
    </header>
    {@render chat()}
    <footer>
      {#if menuMode === "web_app" && menuText}<b>{menuText}</b>{/if}
      <span>{at("settings_preview_message_field")}</span>
    </footer>
  </div>
{/snippet}

{#snippet cabinet()}
  {#if view === "payments"}
    <div class="sp-card">
      <strong>{at("settings_preview_payment_method")}</strong>
      <div class="sp-methods">
        {#each payments as payment (payment.id)}
          <span class={["sp-method", { "is-selected": payment.id === selected }]}
            >{@render paymentMark(payment)}{payment.label}</span
          >
        {:else}<p class="sp-none">{at("health_no_payment_methods")}</p>{/each}
      </div>
      <span class="sp-button">{at("settings_preview_pay")}</span>
    </div>
  {:else if view === "login-methods"}
    <div class="sp-card">
      {#if loginMethods.includes("email")}
        <span class="sp-field">{at("settings_preview_email")}</span>
        <span class="sp-button"><Mail size={16} />{at("settings_preview_send_code")}</span>
      {/if}
      {#if loginMethods.includes("email") && external.length}
        <p class="sp-none">{at("settings_preview_or")}</p>
      {/if}
      {#each external as id (id)}
        <span class="sp-method is-center"
          >{#if id === "passkey"}<Fingerprint size={18} />{:else}<ProviderLogo
              provider={id}
              size={18}
            />{/if}{at(`settings_subsection_${id}`, {}, id)}</span
        >
      {/each}
      {#if !loginMethods.length}<p class="sp-none">{at("settings_preview_no_login")}</p>{/if}
    </div>
    {#if on("REGISTRATION_INVITE_ONLY_ENABLED")}
      <p class="sp-none">{at("settings_preview_invite_only")}</p>
    {/if}
  {:else if view === "notifications"}
    {#if on("SUBSCRIPTION_EMAIL_NOTIFICATIONS_ENABLED")}
      <div class="sp-card">
        <strong>{reminder}</strong>
        <span class="sp-button">{at("settings_preview_renew")}</span>
        {#if on("USER_NOTIFICATION_PREFERENCES_ENABLED")}
          <p class="sp-none"><u>{at("settings_preview_manage")}</u></p>
        {/if}
      </div>
    {:else}<p class="sp-none">{at("settings_preview_no_letters")}</p>{/if}
  {:else if closed}
    <div class="sp-card is-center">
      <TriangleAlert size={28} />
      <strong>{at("settings_preview_closed")}</strong>
    </div>
  {:else}
    <div class="sp-card"><strong>{at("settings_preview_active")}</strong></div>
    {#if on("SERVER_STATUS_ENABLED") && on("SERVER_STATUS_SHOW_ON_HOME")}
      <span class="sp-method"><Activity size={17} />{at("telegram_menu_button_server_status")}</span
      >
    {/if}
    <span class="sp-button">{at("settings_preview_renew")}</span>
  {/if}
{/snippet}

<BuilderPreviewPane
  {labels}
  bind:device
  bind:screenNode
  fill
  {large}
  top={telegramTools ||
    ((view === "payments" && !placeBeside) || view === "notifications" ? choice : undefined)}
  attributes={{ "data-settings-preview": view }}
>
  {#snippet screen(shown)}
    {#if shown === "phone"}
      <div class="sp" data-kind={kind}>
        {#if telegram}<div class="sp-server">{@render telegram()}</div>
        {:else if kind === "telegram"}{@render telegramWindow()}
        {:else}
          <div class="sp-page">
            <strong class="sp-brand">{title}</strong>
            {@render cabinet()}
          </div>
        {/if}
      </div>
    {:else}
      <div class="sp is-desktop" data-kind={kind} style:--sp-scale={scale}>
        {#if kind === "telegram"}
          <aside class="sp-chats" aria-hidden="true">
            <div class="is-open"><i></i><b>{at("telegram_menu_preview_bot")}</b></div>
            <div><i></i><s></s></div>
            <div><i></i><s></s></div>
          </aside>
          {#if telegram}<div class="sp-server">{@render telegram()}</div>
          {:else}{@render telegramWindow()}{/if}
        {:else}
          {#if kind === "cabinet" && view !== "notifications"}
            <aside class="sp-nav" aria-hidden="true">
              <strong class="sp-brand">{title}</strong>
              {#each NAV as Icon, index (index)}
                <span class={{ "is-open": !index }}><Icon size={20} /><s></s></span>
              {/each}
            </aside>
          {/if}
          <div class={["sp-page", { "is-window": view === "payments" }]}>
            {#if view !== "payments"}<strong class="sp-brand">{title}</strong>{/if}
            {@render cabinet()}
          </div>
        {/if}
      </div>
    {/if}
  {/snippet}
</BuilderPreviewPane>

{#snippet choice()}
  <BuilderSegmented
    label={at("settings_preview")}
    labelHidden
    value={view === "payments" ? page.wordsPlace : channel}
    items={view === "payments"
      ? [
          { value: "webapp", label: at("settings_preview_cabinet") },
          { value: "telegram", label: "Telegram" },
        ]
      : [
          { value: "telegram", label: "Telegram" },
          { value: "cabinet", label: at("settings_preview_letter") },
        ]}
    onchange={(value) => {
      if (view !== "payments") channel = value;
      else page.wordsPlace = value === "telegram" ? "telegram" : "webapp";
    }}
  />
{/snippet}

<style>
  .sp {
    display: flex;
    height: 100%;
    background: var(--admin-bg);
    color: var(--admin-text);
    font-size: 14px;
  }
  .sp.is-desktop {
    width: 1080px;
    height: 675px;
    transform: scale(var(--sp-scale));
    transform-origin: 0 0;
    font-size: 16px;
  }
  .sp-page {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: 12px;
    min-width: 0;
    padding: 56px 16px 20px;
    overflow: auto;
    scrollbar-width: none;
  }
  .is-desktop .sp-page {
    align-items: center;
    justify-content: center;
    padding: 24px;
  }
  .is-desktop .sp-page > :global(*) {
    width: min(100%, 440px);
  }
  .is-desktop .sp-page.is-window {
    background: rgb(0 0 0 / 45%);
  }
  .is-desktop .sp-page.is-window .sp-card {
    width: 620px;
    padding: 24px;
  }
  .is-desktop .is-window .sp-methods {
    grid-template-columns: 1fr 1fr;
  }
  .sp-brand {
    display: block;
    margin-bottom: 14px;
    color: var(--accent);
    font-size: 24px;
    text-align: center;
    overflow-wrap: anywhere;
  }
  .sp-card {
    display: grid;
    gap: 10px;
    padding: 16px;
    border: 1px solid var(--admin-border);
    border-radius: 14px;
    background: var(--admin-surface);
  }
  .sp-card.is-center {
    justify-items: center;
    padding-block: 28px;
    text-align: center;
  }
  .sp-methods {
    display: grid;
    gap: 8px;
  }
  .sp-method,
  .sp-button,
  .sp-field {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
    min-height: 44px;
    padding: 8px 13px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    background: var(--admin-surface-2);
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .sp-method.is-center,
  .sp-button {
    justify-content: center;
    text-align: center;
  }
  .sp-method img {
    width: 20px;
    height: 20px;
    border-radius: 5px;
    object-fit: contain;
  }
  .sp-method :global(svg),
  .sp-button :global(svg) {
    flex: none;
  }
  .sp-field {
    color: var(--admin-muted);
    font-weight: 400;
  }
  .sp-button {
    border-color: transparent;
    background: var(--accent);
    color: var(--accent-contrast);
  }
  .is-selected {
    outline: 2px solid var(--accent);
    outline-offset: 1px;
  }
  .sp-none {
    margin: 0;
    color: var(--admin-muted);
    font-size: 0.92em;
    text-align: center;
  }
  .sp-telegram {
    display: grid;
    flex: 1;
    grid-template-rows: auto minmax(0, 1fr) auto;
    min-width: 0;
    background: #0e1621;
    color: #eaf2f7;
  }
  .sp-telegram header,
  .sp-telegram footer {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 12px 14px;
    background: #17212b;
  }
  .sp-telegram footer {
    padding-block: 9px;
    color: #8a9dad;
  }
  .sp-telegram footer b {
    max-width: 60%;
    padding: 6px 12px;
    overflow: hidden;
    border-radius: 99px;
    background: #2481cc;
    color: #fff;
    font-size: 0.92em;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  /* The bot's menu comes from the server with its own frame. */
  .sp-server {
    flex: 1;
    min-width: 0;
    overflow: auto;
    scrollbar-width: none;
    background: #0e1621;
  }
  .sp-server :global(.telegram-preview) {
    min-height: 100%;
    border: 0;
    border-radius: 0;
  }
  .is-desktop .sp-server :global(.telegram-keyboard),
  .is-desktop .sp-server :global(.telegram-message) {
    max-width: 480px;
  }
  .sp-chat {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-height: 0;
    padding: 14px 12px;
    overflow: auto;
    scrollbar-width: none;
  }
  .sp-chat > :global(:first-child) {
    margin-top: auto;
  }
  .is-desktop .sp-chat > :global(*) {
    width: 480px;
  }
  .sp-message {
    margin: 0;
    padding: 10px 13px;
    border-radius: 14px 14px 14px 4px;
    background: #182533;
    line-height: 1.45;
    white-space: pre-line;
    overflow-wrap: anywhere;
  }
  .sp .sp-message.is-own {
    align-self: flex-end;
    width: auto;
    border-radius: 14px 14px 4px;
    background: #2b5278;
  }
  .sp-keys {
    display: grid;
    gap: 5px;
  }
  .sp-keys span {
    padding: 9px;
    border-radius: 8px;
    background: #25374a;
    font-weight: 600;
    text-align: center;
    overflow-wrap: anywhere;
  }
  .sp-chats {
    width: 290px;
    padding-top: 8px;
    background: #17212b;
    color: #eaf2f7;
  }
  .sp-chats div {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 14px;
  }
  .sp-chats .is-open {
    background: #2b5278;
  }
  .sp-chats i {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    background: #25374a;
  }
  s {
    width: 110px;
    height: 9px;
    border-radius: 5px;
    background: currentcolor;
    opacity: 0.18;
    text-decoration: none;
  }
  .sp-nav {
    display: grid;
    align-content: start;
    gap: 6px;
    width: 236px;
    padding: 26px 14px;
    border-right: 1px solid var(--admin-border);
  }
  .sp-nav span {
    display: flex;
    align-items: center;
    gap: 14px;
    min-height: 46px;
    padding: 0 16px;
    border-radius: 11px;
  }
  .sp-nav .is-open {
    background: color-mix(in srgb, var(--accent) 16%, transparent);
  }
</style>
