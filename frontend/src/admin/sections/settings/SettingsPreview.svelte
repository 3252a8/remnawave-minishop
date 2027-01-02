<script lang="ts">
  import type { Snippet } from "svelte";
  import { AdminSelect } from "$components/patterns/admin/index.js";
  import { Gift, Home, LifeBuoy, Settings, Smartphone, Wallet } from "$components/ui/icons.js";
  import { cabinetMenuButtons, type MenuButtonPlace } from "$lib/admin/menuButtons";
  import { loginPreview } from "$lib/admin/settingsLogin";
  import type { SettingsScreenId } from "$lib/admin/settingsScreens";
  import { builderPreviewUrl } from "$lib/admin/themeEditor";
  import type { BuilderPreviewMessage } from "$lib/webapp/builderPreview.svelte";
  import { paymentSettingImage } from "$lib/webapp/paymentIconImage";
  import BuilderPreviewPane from "../../builder/BuilderPreviewPane.svelte";
  import BuilderSegmented from "../../builder/BuilderSegmented.svelte";
  import MiniAppFrame from "../../builder/MiniAppFrame.svelte";
  import type { ShownPayment } from "./paymentWords";
  import { getSettingsPage } from "./settingsPage.svelte";

  // What the customer meets because of the settings on the screen. The sign-in screen and the
  // own buttons of the cabinet are the shop's real app in a frame, with the changes that are
  // not saved yet. The ways to pay and a message of the bot are a drawing with the shop's own
  // words, not its theme: the look of the payment window has a preview in «Appearance».
  let {
    screen: view,
    payments = [],
    selected = "",
    ownButtons = false,
    device = $bindable<"phone" | "desktop">("phone"),
    large,
    telegram,
    telegramTools,
  }: {
    screen: SettingsScreenId;
    payments?: readonly ShownPayment[];
    /** The button being edited. */
    selected?: string;
    /** The shop's own menu buttons are being edited: they stand in the bot and the cabinet. */
    ownButtons?: boolean;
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
  const login = $derived(view === "login-methods" ? loginPreview(tools) : null);
  const PHONE_WIDTH = 390;
  type Message = Omit<BuilderPreviewMessage, "type" | "logo">;
  type Shown = { kind: "builder" | "login"; message: Message };
  /** The shop's theme as it opens for a customer: the draft names none of its own. */
  const THEME: Pick<Message, "key" | "catalog" | "css" | "variant"> = {
    key: "",
    catalog: { default_theme: "", themes: [] },
    css: "",
    variant: "",
  };
  const app = $derived.by((): Shown | null => {
    if (login) return { kind: "login", message: { ...THEME, screen: "home", login } };
    if (!ownButtons || page.menuPlace === "bot") return null;
    const buttons = cabinetMenuButtons(
      tools.effective("MENU_BUTTONS_JSON"),
      page.menuPlace,
      page.language,
      String(tools.effective("DEFAULT_LANGUAGE") || "ru")
    );
    return {
      kind: "builder",
      message: {
        ...THEME,
        screen: "settings",
        menu_buttons: buttons,
        block: buttons.length ? { type: "menu", names: {} } : null,
      },
    };
  });
  const menuMode = $derived(String(tools.effective("TELEGRAM_CHAT_MENU_MODE") || ""));
  const menuText = $derived(String(tools.effective("TELEGRAM_CHAT_MENU_TEXT") || ""));
  const kind = $derived(
    view === "payments" && page.wordsPlace === "webapp" ? "cabinet" : "telegram"
  );
  const NAV = [Home, Gift, Smartphone, LifeBuoy, Settings] as const;
  const note = $derived.by(() => {
    if (login)
      return login.authProviders.length
        ? "settings_preview_login_note"
        : "settings_preview_no_login";
    if (app) return "settings_preview_cabinet_note";
    return telegram ? "telegram_menu_approximate" : "settings_preview_note";
  });
  const labels = $derived({
    device: at("theme_builder_preview_device"),
    phone: at("theme_builder_preview_phone"),
    desktop: at("theme_builder_preview_desktop"),
    note: at(note),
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
{/snippet}

<BuilderPreviewPane
  {labels}
  bind:device
  bind:screenNode
  fill
  {large}
  tools={ownButtons ? places : view === "payments" ? choice : undefined}
  attributes={{ "data-settings-preview": view }}
>
  {#snippet screen(shown)}
    {#if app}
      {#key app.kind}
        <MiniAppFrame
          title={at("settings_preview")}
          src={builderPreviewUrl(window.location, app.kind)}
          message={app.message}
          device={shown}
          {screenNode}
          frameClass="settings-preview-frame"
          phoneWidth={PHONE_WIDTH}
        />
      {/key}
    {:else if shown === "phone"}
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
          <aside class="sp-nav" aria-hidden="true">
            <strong class="sp-brand">{title}</strong>
            {#each NAV as Icon, index (index)}
              <span class={{ "is-open": !index }}><Icon size={20} /><s></s></span>
            {/each}
          </aside>
          <div class="sp-page">{@render cabinet()}</div>
        {/if}
      </div>
    {/if}
  {/snippet}
</BuilderPreviewPane>

{#snippet places()}
  <div class="sp-places">
    <AdminSelect
      controlSize="md"
      value={page.menuPlace}
      items={[
        { value: "bot", label: at("menu_buttons_visible_in_bot") },
        { value: "telegram", label: at("menu_buttons_visible_in_telegram_webapp") },
        { value: "browser", label: at("menu_buttons_visible_in_browser") },
      ]}
      ariaLabel={at("settings_preview_place")}
      onValueChange={(value) => (page.menuPlace = value as MenuButtonPlace)}
    />
    {#if page.menuPlace === "bot"}{@render telegramTools?.()}{/if}
  </div>
{/snippet}

{#snippet choice()}
  <BuilderSegmented
    label={at("settings_preview")}
    labelHidden
    value={page.wordsPlace}
    items={[
      { value: "webapp", label: at("settings_preview_cabinet") },
      { value: "telegram", label: "Telegram" },
    ]}
    onchange={(value) => (page.wordsPlace = value === "telegram" ? "telegram" : "webapp")}
  />
{/snippet}

<style>
  .sp-places {
    display: flex;
    grid-row: 1;
    grid-column: 1;
    gap: 8px;
    min-width: 0;
  }
  .sp-places > :global(:first-child) {
    flex: 1;
    min-width: 0;
  }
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
    background: rgb(0 0 0 / 45%);
  }
  .is-desktop .sp-page > .sp-card {
    width: min(100%, 620px);
    padding: 24px;
  }
  .is-desktop .sp-methods {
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
  .sp-methods {
    display: grid;
    gap: 8px;
  }
  .sp-method,
  .sp-button {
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
  .sp-method :global(svg) {
    flex: none;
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
  .sp-server > :global(.preview-column) {
    min-height: 100%;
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
