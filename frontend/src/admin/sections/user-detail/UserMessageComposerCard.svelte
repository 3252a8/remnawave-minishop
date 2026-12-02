<script lang="ts">
  import { onMount } from "svelte";
  import { AdminButton, AdminSectionHeader } from "$components/patterns/admin/index.js";
  import { Checkbox, DateInput, ImageAttachment, Input } from "$components/ui/index.js";
  import { Send } from "$components/ui/icons.js";
  import MessageButtonsEditor from "$lib/admin/components/MessageButtonsEditor.svelte";
  import MessageComposer from "$lib/admin/components/MessageComposer.svelte";
  import { broadcastChannelReason } from "$lib/admin/stores/broadcastChannels";
  import { getBroadcastStore } from "$lib/admin/context";
  import type { BroadcastButtonDraft } from "$lib/admin/stores/broadcastStore.svelte";
  import type { AdminWebPushNotifications } from "$lib/admin/stores/usersStoreState";

  import type { TranslateFn } from "./userDetailTypes";

  let {
    at,
    userId,
    hasTelegram = false,
    hasEmail = false,
    webPush = null,
    isBanned = false,
  }: {
    at: TranslateFn;
    userId: number | null;
    hasTelegram?: boolean;
    hasEmail?: boolean;
    webPush?: AdminWebPushNotifications | null;
    isBanned?: boolean;
  } = $props();

  const MAX_BUTTONS = 4;
  // Shortcodes are advertised by the backend and shared with the broadcast
  // screen, so the composer offers the same set in both places.
  const broadcastStore = getBroadcastStore();
  const shortcodes = $derived(broadcastStore.broadcastShortcodes);
  const pushChannel = $derived(
    broadcastStore.broadcastChannels.find((channel) => channel.name === "push")
  );
  const serverPushAvailable = $derived(Boolean(pushChannel?.available));
  const userPushReason = $derived.by((): string => {
    if (!webPush || (webPush.active_subscriptions ?? 0) <= 0) return "no_subscriptions";
    if (
      !webPush.can_deliver &&
      webPush.unavailable_reason &&
      webPush.unavailable_reason !== "user_banned"
    ) {
      return webPush.unavailable_reason;
    }
    if (isBanned || webPush.unavailable_reason === "user_banned") return "user_banned";
    return webPush.can_deliver ? "" : "no_subscriptions";
  });
  const userPushAvailable = $derived(!userPushReason);
  const pushAvailable = $derived(serverPushAvailable && userPushAvailable);
  onMount(() => {
    void broadcastStore.loadCounts();
  });

  function userPushUnavailableLabel(reason: string): string {
    if (reason === "disabled_by_user") {
      return at("user_message_push_disabled_by_user", {}, "Disabled by user");
    }
    if (reason === "user_banned") {
      return at("user_message_push_user_banned", {}, "User is banned");
    }
    return at("user_message_no_push", {}, "No subscribed devices");
  }

  let text = $state("");
  let image = $state<File | null>(null);
  let emailSubject = $state("");
  let telegramEnabled = $state(false);
  let emailEnabled = $state(false);
  let pushEnabled = $state(false);
  let buttons = $state<BroadcastButtonDraft[]>([]);
  let scheduleEnabled = $state(false);
  let scheduledAt = $state("");
  let scheduleNow = $state(Date.now());
  let busy = $state(false);
  let result = $state<{ kind: "ok" | "error"; message: string } | null>(null);

  const channels = $derived(
    [
      telegramEnabled ? "telegram" : "",
      emailEnabled ? "email" : "",
      pushEnabled && pushAvailable ? "push" : "",
    ].filter(Boolean)
  );
  /** The field a button kind actually needs filled in before it can be sent. */
  function buttonTarget(button: BroadcastButtonDraft): string {
    if (button.kind === "url") return button.url.trim();
    if (button.kind === "webapp_section") return button.section.trim();
    return button.promoCode.trim();
  }

  const buttonsValid = $derived(
    buttons.every((button) => button.label.trim() && Boolean(buttonTarget(button)))
  );
  const minimumScheduledAt = $derived.by(() => {
    const nextMinute = new Date((Math.floor(scheduleNow / 60_000) + 1) * 60_000);
    return new Date(nextMinute.getTime() - nextMinute.getTimezoneOffset() * 60_000)
      .toISOString()
      .slice(0, 16);
  });
  const scheduleValid = $derived(new Date(scheduledAt).getTime() > scheduleNow);
  const scheduleInvalid = $derived(Boolean(scheduledAt) && !scheduleValid);
  const canSend = $derived(
    !busy &&
      userId !== null &&
      Boolean(text.trim() || (image && (telegramEnabled || emailEnabled))) &&
      channels.length > 0 &&
      buttonsValid &&
      (!scheduleEnabled || scheduleValid)
  );

  $effect(() => {
    if (!scheduleEnabled) return;
    scheduleNow = Date.now();
    const timer = window.setInterval(() => (scheduleNow = Date.now()), 15_000);
    return () => window.clearInterval(timer);
  });

  // Unavailable delivery channels stay off instead of reporting a successful
  // zero-recipient send. Email becomes the default for email-only accounts.
  $effect(() => {
    void userId;
    telegramEnabled = hasTelegram;
    emailEnabled = !hasTelegram && hasEmail;
    pushEnabled = false;
  });

  $effect(() => {
    if (!pushAvailable) {
      pushEnabled = false;
    }
  });

  function addButton(): void {
    if (buttons.length >= MAX_BUTTONS) return;
    buttons = [
      ...buttons,
      {
        id: Date.now() + buttons.length,
        kind: "url",
        label: "",
        url: "",
        promoCode: "",
        section: "",
      },
    ];
  }

  function updateButton(index: number, fields: Partial<BroadcastButtonDraft>): void {
    buttons = buttons.map((button, position) =>
      position === index ? { ...button, ...fields } : button
    );
  }

  function removeButton(index: number): void {
    buttons = buttons.filter((_, position) => position !== index);
  }

  function moveButton(from: number, to: number): void {
    if (from === to || from < 0 || to < 0 || from >= buttons.length || to >= buttons.length) return;
    const next = [...buttons];
    const [moved] = next.splice(from, 1);
    next.splice(to, 0, moved);
    buttons = next;
  }

  async function send(): Promise<void> {
    if (!canSend || userId === null) return;
    const schedule = scheduleEnabled;
    busy = true;
    result = null;
    const error = await broadcastStore.sendToUser({
      userId,
      text,
      channels,
      emailSubject,
      buttons,
      image,
      scheduledAt: schedule ? scheduledAt : undefined,
    });
    if (error === null) {
      text = "";
      emailSubject = "";
      buttons = [];
      image = null;
      scheduleEnabled = false;
      scheduledAt = "";
      result = {
        kind: "ok",
        message: schedule
          ? at("user_message_scheduled", {}, "Message scheduled")
          : at("user_message_sent", {}, "Message sent"),
      };
    } else {
      result = { kind: "error", message: error };
    }
    busy = false;
  }
</script>

<section class="admin-user-action-sheet admin-user-action-sheet--message">
  <AdminSectionHeader
    title={at("user_message_title", {}, "Send a message")}
    description={at(
      "user_message_hint",
      {},
      "Messages with shortcodes, delivered to Telegram, email, and subscribed Web Push devices."
    )}
  />
  <div class="admin-user-action-sheet-body admin-user-message-body">
    <div class="admin-user-message-main">
      <div class="admin-field-label">
        <span>{at("broadcast_label_text", {}, "Message text")}</span>
        <MessageComposer
          value={text}
          onInput={(next) => (text = next)}
          {shortcodes}
          onRequestShortcodes={broadcastStore.loadShortcodes}
          {at}
          placeholder={at("user_placeholder_msg", {}, "Message text")}
        />
      </div>
      <div class="admin-field-label">
        <span>{at("broadcast_buttons_label", {}, "Buttons")}</span>
        <small class="admin-muted"
          >{at(
            "broadcast_buttons_hint",
            {},
            "Up to 4 buttons: inline buttons in Telegram, link buttons in email. Promo codes activate in one tap."
          )}</small
        >
        <MessageButtonsEditor
          {buttons}
          {at}
          max={MAX_BUTTONS}
          promoOptions={broadcastStore.broadcastPromoOptions}
          promoOptionsLoading={broadcastStore.broadcastPromoOptionsLoading}
          promoOptionsLoaded={broadcastStore.broadcastPromoOptionsLoaded}
          onAdd={addButton}
          onRemove={removeButton}
          onUpdate={updateButton}
          onReorder={moveButton}
          onRequestPromoOptions={broadcastStore.loadPromoOptions}
        />
      </div>
    </div>
    <div class="admin-user-message-options">
      <div class="admin-field-label">
        <span>{at("user_message_delivery", {}, "Delivery channels")}</span>
        <div class="admin-user-message-channels">
          <label class="admin-check" class:is-disabled={!hasTelegram}>
            <Checkbox
              id="user-message-channel-telegram"
              name="user-message-channel-telegram"
              ariaLabel={at("broadcast_channel_telegram", {}, "Telegram")}
              bind:checked={telegramEnabled}
              disabled={busy || !hasTelegram}
            />
            <span class="admin-check-copy">
              <span class="admin-check-title">
                {at("broadcast_channel_telegram", {}, "Telegram")}
              </span>
              {#if !hasTelegram}
                <small class="admin-muted">
                  {at("user_message_no_telegram", {}, "No linked account")}
                </small>
              {/if}
            </span>
          </label>
          <label class="admin-check" class:is-disabled={!hasEmail}>
            <Checkbox
              id="user-message-channel-email"
              name="user-message-channel-email"
              ariaLabel={at("broadcast_channel_email", {}, "Email")}
              bind:checked={emailEnabled}
              disabled={busy || !hasEmail}
            />
            <span class="admin-check-copy">
              <span class="admin-check-title">
                {at("broadcast_channel_email", {}, "Email")}
              </span>
              {#if !hasEmail}
                <small class="admin-muted">
                  {at("user_message_no_email", {}, "No linked address")}
                </small>
              {/if}
            </span>
          </label>
          {#if pushChannel}
            <label class="admin-check" class:is-disabled={!pushAvailable}>
              <Checkbox
                id="user-message-channel-push"
                name="user-message-channel-push"
                ariaLabel={at(pushChannel.labelKey, {}, pushChannel.fallbackLabel)}
                bind:checked={pushEnabled}
                disabled={busy || !pushAvailable}
              />
              <span class="admin-check-copy">
                <span class="admin-check-title">
                  {at(pushChannel.labelKey, {}, pushChannel.fallbackLabel)}
                </span>
                {#if !serverPushAvailable && pushChannel.reason}
                  <small class="admin-muted">{broadcastChannelReason(pushChannel.reason, at)}</small
                  >
                {:else if !userPushAvailable}
                  <small class="admin-muted">{userPushUnavailableLabel(userPushReason)}</small>
                {:else}
                  <small class="admin-muted">
                    {at(
                      "user_message_push_hint",
                      {},
                      "Plain text to subscribed devices; images and inline buttons are not displayed."
                    )}
                  </small>
                {/if}
              </span>
            </label>
          {/if}
        </div>
        {#if emailEnabled}
          <label class="admin-field-label admin-user-message-subject">
            <span>{at("broadcast_email_subject_label", {}, "Email subject")}</span>
            <Input
              class="input"
              type="text"
              value={emailSubject}
              placeholder={at("broadcast_email_subject_label", {}, "Email subject")}
              aria-label={at("broadcast_email_subject_label", {}, "Email subject")}
              oninput={(event) => (emailSubject = (event.currentTarget as HTMLInputElement).value)}
            />
          </label>
        {/if}
      </div>
      <div class="admin-field-label">
        <label class="admin-check" class:is-disabled={busy}>
          <Checkbox
            id="user-message-schedule"
            name="user-message-schedule"
            ariaLabel={at("broadcast_schedule_later", {}, "Schedule for later")}
            bind:checked={scheduleEnabled}
            disabled={busy}
          />
          <span class="admin-check-copy">
            <span class="admin-check-title">
              {at("broadcast_schedule_later", {}, "Schedule for later")}
            </span>
          </span>
        </label>
        {#if scheduleEnabled}
          <DateInput
            id="user-message-scheduled-at"
            withTime
            value={scheduledAt}
            min={minimumScheduledAt}
            disabled={busy}
            ariaLabel={at("broadcast_schedule_label", {}, "Send time")}
            invalid={scheduleInvalid}
            describedBy={scheduleInvalid ? "user-message-schedule-error" : undefined}
            locale={at("calendar_locale", {}, "en")}
            clearLabel={at("clear_date", {}, "Clear date")}
            onValueChange={(value) => (scheduledAt = value)}
          />
          {#if scheduleInvalid}
            <small id="user-message-schedule-error" class="admin-field-error" role="alert">
              {at("broadcast_schedule_future", {}, "The send time must be in the future")}
            </small>
          {/if}
        {/if}
      </div>
      <div class="admin-field-label">
        <span>{at("message_image_label", {}, "Image")}</span>
        <ImageAttachment
          bind:file={image}
          disabled={busy}
          labels={{
            drop: at("message_image_drop", {}, "Drop an image here or"),
            choose: at("message_image_choose", {}, "choose a file"),
            remove: at("message_image_remove", {}, "Remove image"),
            hint: at("message_image_hint", {}, "HEIC, HEIF, JPEG, PNG or WebP, up to 8 MB"),
            invalidType: at(
              "message_image_invalid_type",
              {},
              "Choose a HEIC, HEIF, JPEG, PNG or WebP image"
            ),
            tooLarge: at("message_image_too_large", {}, "The image must be no larger than 8 MB"),
            previewAlt: at("message_image_preview_alt", {}, "Image preview"),
          }}
        />
      </div>
    </div>
    <div class="admin-user-message-footer">
      <AdminButton
        variant="primary"
        data-admin-action="send-user-message"
        disabled={!canSend}
        onclick={() => void send()}
      >
        <Send size={14} />
        {#if scheduleEnabled}
          {busy
            ? at("user_message_scheduling", {}, "Scheduling…")
            : at("user_message_schedule", {}, "Schedule message")}
        {:else}
          {busy
            ? at("user_message_sending", {}, "Sending…")
            : at("btn_send_msg", {}, "Send message")}
        {/if}
      </AdminButton>
      {#if result}<p class={result.kind === "ok" ? "admin-success" : "admin-error"} role="status">
          {result.message}
        </p>{/if}
    </div>
  </div>
</section>

<style>
  .admin-user-action-sheet--message {
    margin: 0;
    border: 0;
    border-radius: 0;
    background: transparent;
    overflow: visible;
  }
  .admin-user-action-sheet--message :global(.admin-dashboard-section-head) {
    padding: 0 0 14px;
  }
  .admin-user-message-body {
    display: grid;
    min-width: 0;
    gap: 20px;
    padding: 16px 0 0;
  }
  .admin-user-message-main,
  .admin-user-message-options {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: 18px;
    min-width: 0;
  }
  .admin-user-action-sheet--message small {
    white-space: normal;
    overflow: visible;
    text-overflow: clip;
    overflow-wrap: break-word;
    line-height: 1.4;
  }
  .admin-user-action-sheet--message small.admin-field-error {
    color: var(--danger-text, var(--danger));
    font-size: 12px;
    font-weight: 400;
  }
  .admin-user-message-footer {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
    min-width: 0;
    padding-top: 16px;
    border-top: 1px solid var(--admin-border);
  }
  .admin-user-message-footer p {
    margin: 0;
  }
  .admin-user-message-channels {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
    min-width: 0;
  }
  .admin-check {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: start;
    gap: 10px;
    min-width: 0;
    cursor: pointer;
    user-select: none;
  }
  .admin-check.is-disabled {
    opacity: 0.6;
    cursor: not-allowed;
  }
  .admin-check-copy {
    display: grid;
    gap: 3px;
    min-width: 0;
  }
  .admin-check-title {
    color: var(--admin-text);
    font-size: 13px;
    font-weight: 500;
    line-height: 18px;
  }
  .admin-user-message-channels small {
    font-size: 12px;
    font-weight: 400;
  }
  .admin-user-message-subject {
    margin-top: 6px;
  }
  @container user-detail (min-width: 960px) {
    .admin-user-message-body {
      grid-template-columns: minmax(0, 1fr) minmax(260px, 320px);
      gap: 20px 28px;
    }
    .admin-user-message-options {
      border-left: 1px solid var(--admin-border);
      padding-left: 24px;
    }
    .admin-user-message-footer {
      grid-column: 1 / -1;
    }
  }
  @media (max-width: 640px) {
    .admin-user-message-footer :global(.admin-btn) {
      width: 100%;
    }
  }
</style>
