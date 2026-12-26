<script lang="ts">
  import { getAdminApi, getAdminSupportStore, getBroadcastStore } from "$lib/admin/context";
  import { createAdminEmojiPicker } from "$lib/admin/emojiPicker.svelte";
  import { adminRichTextLabels } from "$lib/admin/richTextLabels.js";
  import { buttonsForPayload } from "$lib/admin/stores/broadcastStore.svelte";
  import type { BroadcastButtonDraft } from "$lib/admin/stores/broadcastStore.svelte";
  import type { AdminSupportTicketsCreateResult } from "$lib/admin/stores/supportStore";
  import type { AdminUser } from "$lib/admin/stores/usersStoreState.js";
  import {
    userAvatarUrl,
    userDisplayName,
    userInitials,
    userSecondaryName,
  } from "$lib/admin/users.js";
  import MessageButtonsEditor from "$lib/admin/components/MessageButtonsEditor.svelte";
  import RichTextEditor from "$lib/richtext/RichTextEditor.svelte";
  import { wireTextLength } from "$lib/richtext/telegramHtml";
  import type { RichTextQuickInsert } from "$lib/richtext/types";
  import EmojiPicker from "$lib/telegramEmoji/EmojiPicker.svelte";
  import {
    AdminButton,
    AdminField,
    AdminFormGrid,
    AdminSelect,
    AdminUserCell,
  } from "$components/patterns/admin/index.js";
  import AdminUserPicker from "$components/patterns/admin/AdminUserPicker.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import { Plus, Send, User, Users, X } from "$components/ui/icons.js";
  import { ImageAttachment, Input, Spinner } from "$components/ui/index.js";
  import { Tabs } from "$components/ui/primitives.js";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type CategoryOption = { value: string; label: string };
  type PriorityValue = "low" | "normal" | "high" | "urgent";

  let {
    open = false,
    at = (key) => key,
    categoryOptions = [],
    maxBodyLength = 4000,
    maxSubjectLength = 160,
    onclose,
    oncreated,
  }: {
    open?: boolean;
    at?: TranslateFn;
    categoryOptions?: CategoryOption[];
    maxBodyLength?: number;
    maxSubjectLength?: number;
    onclose: () => void;
    oncreated: (result: AdminSupportTicketsCreateResult) => void;
  } = $props();

  const MAX_BUTTONS = 4;
  const api = getAdminApi();
  const supportStore = getAdminSupportStore();
  const broadcastStore = getBroadcastStore();
  const emojiPicker = createAdminEmojiPicker();

  let recipientMode = $state<"user" | "group">("user");
  let selectedUsers = $state<AdminUser[]>([]);
  let pickerExpanded = $state(true);
  let selectedTargets = $state<string[]>([]);
  let subject = $state("");
  let category = $state("other");
  let priority = $state<PriorityValue>("normal");
  let body = $state("");
  let images = $state<File[]>([]);
  let buttons = $state<BroadcastButtonDraft[]>([]);
  let pasteTarget = $state<HTMLElement | null>(null);
  let wasOpen = false;

  const creating = $derived(Boolean(supportStore.creating));
  const selectedUserIds = $derived(new Set(selectedUsers.map((user) => Number(user.user_id))));
  const broadcastCounts = $derived(broadcastStore.broadcastCounts);
  const broadcastCountsLoading = $derived(Boolean(broadcastStore.broadcastCountsLoading));
  const broadcastTargetOptions = $derived(broadcastStore.BROADCAST_TARGET_OPTIONS);
  const audienceOptions = $derived(
    broadcastTargetOptions.map((option) => {
      const count = broadcastCounts?.[option.value];
      if (count != null) return { ...option, label: `${option.label} (${count})` };
      if (broadcastCountsLoading) return { ...option, label: `${option.label} (...)` };
      return option;
    })
  );
  const priorityOptions = $derived([
    { value: "low", label: at("support_priority_low", {}, "Low") },
    { value: "normal", label: at("support_priority_normal", {}, "Normal") },
    { value: "high", label: at("support_priority_high", {}, "High") },
    { value: "urgent", label: at("support_priority_urgent", {}, "Urgent") },
  ]);
  const labels = $derived(
    adminRichTextLabels(at, { linkPlaceholder: at("support_link_placeholder", {}, "https://...") })
  );
  const quickInserts: RichTextQuickInsert[] = $derived([
    {
      id: "config_link",
      label: at("support_insert_subscription_external", {}, "Subscription link"),
      description: at(
        "support_insert_subscription_external_hint",
        {},
        "The link the customer imports into their app"
      ),
      badge: at("broadcast_shortcode_panel_badge", {}, "panel"),
      content: { kind: "shortcode", name: "config_link" },
    },
    {
      id: "miniapp_link",
      label: at("support_insert_subscription_internal", {}, "Mini App link"),
      description: at(
        "support_insert_subscription_internal_hint",
        {},
        "Opens the customer's account in the Mini App"
      ),
      content: { kind: "shortcode", name: "miniapp_link" },
    },
    {
      id: "install_link",
      label: at("support_insert_install", {}, "Install guide"),
      description: at(
        "support_insert_install_hint",
        {},
        "Personal setup page for the customer's devices"
      ),
      content: { kind: "shortcode", name: "install_link" },
    },
  ]);

  const bodyLength = $derived(wireTextLength(body, "html"));
  const overLimit = $derived(bodyLength > maxBodyLength);
  const bodyEmpty = $derived(bodyLength === 0);

  function buttonTarget(button: BroadcastButtonDraft): string {
    if (button.kind === "url") return button.url.trim();
    if (button.kind === "webapp_section") return button.section.trim();
    return button.promoCode.trim();
  }

  const buttonsValid = $derived(buttons.every((button) => Boolean(buttonTarget(button))));
  const hasRecipients = $derived(
    recipientMode === "user" ? selectedUsers.length > 0 : selectedTargets.length > 0
  );
  const isGroupSubmit = $derived(recipientMode === "group" || selectedUsers.length > 1);
  const canSubmit = $derived(
    !creating &&
      hasRecipients &&
      subject.trim().length > 0 &&
      (!bodyEmpty || images.length > 0) &&
      !overLimit &&
      buttonsValid
  );

  function resetDraft(): void {
    recipientMode = "user";
    selectedUsers = [];
    pickerExpanded = true;
    selectedTargets = [];
    subject = "";
    category = "other";
    priority = "normal";
    body = "";
    images = [];
    buttons = [];
  }

  $effect(() => {
    if (open && !wasOpen) {
      wasOpen = true;
      resetDraft();
    } else if (!open && wasOpen) {
      wasOpen = false;
    }
  });

  $effect(() => {
    if (open && recipientMode === "group") {
      void broadcastStore.loadCounts({ forSelection: true });
    }
  });

  function selectUser(user: AdminUser): void {
    const id = Number(user.user_id);
    if (selectedUserIds.has(id)) return;
    selectedUsers = [...selectedUsers, user];
    pickerExpanded = false;
  }

  function removeUser(userId: number): void {
    selectedUsers = selectedUsers.filter((user) => Number(user.user_id) !== userId);
    if (!selectedUsers.length) pickerExpanded = true;
  }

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

  function close(): void {
    if (!creating) onclose();
  }

  async function submit(): Promise<void> {
    if (!canSubmit) return;
    const result = await supportStore.createTickets({
      user_ids: recipientMode === "user" ? selectedUsers.map((user) => Number(user.user_id)) : [],
      targets: recipientMode === "group" ? selectedTargets : [],
      subject: subject.trim(),
      category,
      priority,
      body,
      bodyFormat: "html",
      buttons: buttonsForPayload(buttons),
      image: images,
    });
    if (result) oncreated(result);
  }
</script>

<Dialog
  {open}
  title={at("support_create_title", {}, "New support ticket")}
  description={at(
    "support_create_description",
    {},
    "Choose a user or a group — each recipient will receive a separate ticket and notification."
  )}
  closeLabel={at("close", {}, "Close")}
  showCloseButton={!creating}
  onclose={close}
  class="admin-dialog support-create-dialog"
>
  <div class="support-create-body" bind:this={pasteTarget}>
    <section class="support-create-section">
      <Tabs.Root
        class="admin-tabs-root"
        value={recipientMode}
        onValueChange={(value) => {
          if (value === "user" || value === "group") recipientMode = value;
        }}
      >
        <Tabs.List
          class="admin-tabs-list"
          aria-label={at("support_create_recipients", {}, "Recipients")}
        >
          <Tabs.Trigger class="admin-tabs-trigger" value="user">
            <User size={14} aria-hidden="true" />
            <span>{at("support_create_mode_user", {}, "User")}</span>
          </Tabs.Trigger>
          <Tabs.Trigger class="admin-tabs-trigger" value="group">
            <Users size={14} aria-hidden="true" />
            <span>{at("support_create_mode_group", {}, "User group")}</span>
          </Tabs.Trigger>
        </Tabs.List>
      </Tabs.Root>

      {#if recipientMode === "user"}
        {#if selectedUsers.length}
          <ul class="support-create-selected-users">
            {#each selectedUsers as user (user.user_id)}
              <li class="support-create-selected-row">
                <AdminUserCell
                  name={userDisplayName(user)}
                  secondary={userSecondaryName(user)}
                  idText={user.minishop_id || String(user.user_id)}
                  initials={userInitials(user)}
                  avatarUrl={userAvatarUrl(user)}
                />
                <AdminButton
                  size="icon"
                  variant="ghost"
                  disabled={creating}
                  aria-label={at(
                    "support_create_remove_recipient",
                    { name: userDisplayName(user) },
                    "Remove recipient {name}"
                  )}
                  onclick={() => removeUser(Number(user.user_id))}
                >
                  <X size={15} />
                </AdminButton>
              </li>
            {/each}
          </ul>
          <div class="support-create-picker-toggle">
            <AdminButton
              variant="ghost"
              size="sm"
              disabled={creating}
              onclick={() => (pickerExpanded = !pickerExpanded)}
            >
              <Plus size={14} aria-hidden="true" />
              {pickerExpanded
                ? at("support_create_hide_picker", {}, "Hide search")
                : at("support_create_add_another", {}, "Add another")}
            </AdminButton>
          </div>
        {/if}

        {#if pickerExpanded || !selectedUsers.length}
          <AdminUserPicker
            {at}
            selectedIds={selectedUserIds}
            searchLabel={at("support_create_user_search", {}, "Find a user")}
            selectedBadgeLabel={at("support_create_selected_badge", {}, "Selected")}
            disabled={creating}
            onselect={selectUser}
          />
        {/if}
      {:else}
        <AdminField
          label={at("broadcast_label_audience", {}, "Audience")}
          hint={at(
            "support_create_group_hint",
            {},
            "A separate support ticket will be created for each member of the selected groups."
          )}
        >
          <AdminSelect
            multipleValues={selectedTargets}
            items={audienceOptions}
            ariaLabel={at("broadcast_label_audience", {}, "Audience")}
            placeholder={at("broadcast_select_audiences", {}, "Select audiences")}
            disabled={creating}
            onOpen={() => void broadcastStore.loadCounts({ forSelection: true })}
            onMultipleValuesChange={(values) => {
              if (values.length <= 30) selectedTargets = values;
            }}
          />
        </AdminField>
      {/if}
    </section>

    <AdminField label={at("support_create_subject", {}, "Subject")}>
      <Input
        class="input"
        type="text"
        bind:value={subject}
        maxlength={maxSubjectLength}
        disabled={creating}
        aria-label={at("support_create_subject", {}, "Subject")}
        placeholder={at("support_create_subject_placeholder", {}, "Enter a short subject")}
      />
    </AdminField>

    <AdminFormGrid columns={2}>
      <AdminField label={at("support_category", {}, "Category")}>
        <AdminSelect
          value={category}
          items={categoryOptions}
          ariaLabel={at("support_category", {}, "Category")}
          disabled={creating}
          onValueChange={(value) => {
            if (value) category = value;
          }}
        />
      </AdminField>
      <AdminField label={at("support_priority", {}, "Priority")}>
        <AdminSelect
          value={priority}
          items={priorityOptions}
          ariaLabel={at("support_priority", {}, "Priority")}
          disabled={creating}
          onValueChange={(value) => {
            if (value === "low" || value === "normal" || value === "high" || value === "urgent") {
              priority = value;
            }
          }}
        />
      </AdminField>
    </AdminFormGrid>

    <div class="support-create-editor-wrap">
      <span class="admin-field-label">{at("support_create_message", {}, "Message")}</span>
      <div class="support-create-editor">
        <RichTextEditor
          value={body}
          onInput={(next) => (body = next)}
          {labels}
          shortcodes={broadcastStore.broadcastShortcodes}
          onRequestShortcodes={broadcastStore.loadShortcodes}
          {quickInserts}
          selectCustomEmoji={emojiPicker.select}
          loadCustomEmojiMedia={emojiPicker.loadMedia}
          placeholder={at("support_create_message_placeholder", {}, "Write the opening message")}
          minHeight="120px"
          showToolbar
          autolink
          showSource
          onSubmit={submit}
        />
        <small class={["support-create-counter", { "is-over": overLimit }]}>
          {bodyLength}/{maxBodyLength}
        </small>
      </div>
    </div>

    <div class="support-create-buttons">
      <span class="admin-field-label">
        <span>{at("support_reply_buttons", {}, "Buttons")}</span>
        <small class="admin-muted">
          {at(
            "support_reply_buttons_hint",
            {},
            "Shown under the message in the chat and in the Telegram notification. A promo code activates in one tap."
          )}
        </small>
      </span>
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

    <ImageAttachment
      bind:files={images}
      multiple
      {pasteTarget}
      disabled={creating}
      compact
      labels={{
        drop: at("message_image_drop", {}, "Drop an image here or"),
        choose: at("message_image_choose", {}, "choose a file"),
        upload: at("message_image_upload", {}, "Upload file"),
        remove: at("message_image_remove", {}, "Remove image"),
        hint: at("message_image_hint", {}, "HEIC, HEIF, JPEG, PNG or WebP, up to 8 MB"),
        invalidType: at(
          "message_image_invalid_type",
          {},
          "Choose a HEIC, HEIF, JPEG, PNG or WebP image"
        ),
        tooLarge: at("message_image_too_large", {}, "The image must be no larger than 8 MB"),
        previewAlt: at("message_image_preview_alt", {}, "Image preview"),
        tooMany: at("support_images_too_many"),
        totalTooLarge: at("support_images_too_large"),
        paste: at("support_images_paste_hint"),
      }}
    />
  </div>

  {#snippet footer()}
    <div class="support-create-footer">
      <AdminButton onclick={close} disabled={creating}>
        {at("cancel", {}, "Cancel")}
      </AdminButton>
      <AdminButton variant="primary" disabled={!canSubmit} onclick={submit}>
        {#if creating}
          <Spinner size="sm" />
          {at("support_creating", {}, "Creating…")}
        {:else}
          <Send size={14} aria-hidden="true" />
          {isGroupSubmit
            ? at("support_create_submit_group", {}, "Create tickets")
            : at("support_create_submit", {}, "Create ticket")}
        {/if}
      </AdminButton>
    </div>
  {/snippet}
</Dialog>

<EmojiPicker
  open={emojiPicker.open}
  onOpenChange={emojiPicker.onOpenChange}
  onSelect={emojiPicker.onSelect}
  {at}
  {api}
/>

<style>
  :global(.support-create-dialog) {
    width: min(100%, 720px);
  }

  .support-create-body {
    display: grid;
    gap: 16px;
    min-width: 0;
  }

  .support-create-section {
    display: grid;
    gap: 12px;
    min-width: 0;
  }

  .support-create-selected-users {
    display: grid;
    gap: 8px;
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .support-create-selected-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 10px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    background: var(--admin-surface-2);
  }

  .support-create-picker-toggle {
    display: flex;
    justify-content: flex-start;
  }

  .support-create-editor-wrap,
  .support-create-buttons {
    display: grid;
    gap: 6px;
    min-width: 0;
  }

  .support-create-editor {
    position: relative;
    min-width: 0;
  }

  .support-create-editor :global(.rt-surface),
  .support-create-editor :global(.rt-source) {
    padding-bottom: 26px;
  }

  .support-create-counter {
    position: absolute;
    right: 10px;
    bottom: 8px;
    z-index: 1;
    font-size: 11px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    color: var(--admin-muted);
    pointer-events: none;
  }

  .support-create-counter.is-over {
    color: var(--danger);
  }

  .support-create-footer {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }

  @media (max-width: 520px) {
    .support-create-footer {
      flex-direction: column-reverse;
      align-items: stretch;
    }
  }
</style>
