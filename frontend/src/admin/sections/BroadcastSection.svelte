<script lang="ts">
  import {
    getAdminApiBlob,
    getAdminApi,
    getBroadcastStore,
    getTranslationsStore,
  } from "$lib/admin/context";
  import { channelLabel } from "$lib/admin/stores/broadcastChannels";
  import { Card, Checkbox, DateInput, ImageAttachment, Input } from "$components/ui/index.js";
  import {
    activeEmailSubject,
    draftTitle,
    emailSubjectUpdate,
    messageFingerprint,
  } from "$lib/admin/stores/broadcastEditor";
  import type { BroadcastHistoryItem } from "$lib/admin/stores/broadcastHistory";
  import { Plus, Save, Send, Trash2 } from "$components/ui/icons.js";
  import { onMount } from "svelte";
  import { Label } from "$components/ui/primitives.js";
  import { AdminButton, AdminSelect } from "$components/patterns/admin/index.js";
  import MessageButtonsEditor from "$lib/admin/components/MessageButtonsEditor.svelte";
  import MessageComposer from "$lib/admin/components/MessageComposer.svelte";
  import MessageLocaleTabs from "$lib/admin/components/MessageLocaleTabs.svelte";
  import MessageSurveyAttachment from "$lib/admin/components/MessageSurveyAttachment.svelte";
  import { escapeHtml } from "$lib/richtext/escape";
  import TelegramPreview from "$lib/richtext/TelegramPreview.svelte";
  import { unwrap, type GetResponse } from "$lib/webapp/publicApi";
  import BroadcastHistory from "./BroadcastHistory.svelte";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  type Props = {
    at: TranslateFn;
    currentLang?: string;
    onOpenUserCard: (userId: number) => void;
  };
  let { at, currentLang = "en", onOpenUserCard }: Props = $props();
  const api = getAdminApi();
  type Survey = Extract<GetResponse<"/api/admin/surveys/options">, { ok: true }>["surveys"][number];
  let surveys = $state<Survey[]>([]);
  let catalogError = $state(false);
  async function loadSurveys() {
    try {
      surveys = unwrap(await api("/admin/surveys/options")).surveys;
      catalogError = false;
    } catch {
      catalogError = true;
    }
  }
  const broadcastStore = getBroadcastStore();
  const translationsStore = getTranslationsStore();

  // The tab set is whatever the deployment has, so adding a language on the
  // translations screen adds a tab here without touching this file. The
  // request fires once and its guard is deliberately non-reactive: reading the
  // store's own state here would re-run on every mutation the load causes.
  let languagesRequested = false;
  $effect(() => {
    if (languagesRequested) return;
    languagesRequested = true;
    void translationsStore.loadTranslations();
  });
  const languages = $derived(translationsStore.translationLanguages ?? []);
  const activeLanguage = $derived(broadcastStore.broadcastLanguage || languages[0]?.code || "");
  const localizedTexts = $derived(broadcastStore.broadcastTexts ?? {});
  const activeText = $derived(
    activeLanguage ? (localizedTexts[activeLanguage] ?? "") : broadcastStore.broadcastText
  );
  const localizedEmailSubjects = $derived(broadcastStore.broadcastEmailSubjects ?? {});
  const emailSubject = $derived(activeEmailSubject(broadcastStore, activeLanguage));
  const writtenLanguages = $derived(
    Object.entries(localizedTexts)
      .filter(([, value]) => String(value ?? "").trim())
      .map(([code]) => code)
  );

  function setText(next: string): void {
    if (!activeLanguage) {
      broadcastStore.updateField({ broadcastText: next });
      return;
    }
    broadcastStore.updateField({
      broadcastTexts: { ...localizedTexts, [activeLanguage]: next },
    });
  }

  function setEmailSubject(next: string): void {
    broadcastStore.updateField(emailSubjectUpdate(broadcastStore, activeLanguage, next));
  }

  // Sample values for the client-side live preview only; the server preview
  // uses real recipient data.
  const PREVIEW_SAMPLES: Record<string, string> = {
    first_name: "Alex",
    last_name: "Petrov",
    username: "@alex",
    user_id: "100245",
    email: "alex@example.com",
    end_date: "2030-05-01",
    days_left: "42",
    subscription_status: "active",
    tariff_name: "Premium",
    tariff_price: "299 RUB",
    traffic_used: "30",
    traffic_limit: "100",
    traffic_left: "70",
    install_link: "https://app.example/s/demo",
    miniapp_link: "https://app.example/",
    gifts_link: "https://app.example/invite/gifts",
    gift_checkout_link: "https://app.example/invite/gifts/new",
    config_link: "happ://crypt4/demo",
    referral_code: "AB12CD",
    referral_bot_link: "https://t.me/demo_bot?start=ref_uAB12CD",
    referral_webapp_link: "https://app.example/?ref=uAB12CD",
  };

  const previewBusy = $derived(Boolean(broadcastStore.broadcastPreviewBusy));
  const previewResult = $derived(broadcastStore.broadcastPreviewResult);
  const selectedSurvey = $derived(surveys.find((s) => s.id === broadcastStore.broadcastSurveyId));
  const previewWire = $derived(
    [activeText.trim(), selectedSurvey && escapeHtml(selectedSurvey.question)]
      .filter(Boolean)
      .join("\n\n")
  );
  const previewText = $derived(previewResult?.renderedText || previewWire);

  const broadcastTargets = $derived(broadcastStore.broadcastTarget.split(",").filter(Boolean));
  const broadcastTargetError = $derived(broadcastStore.broadcastTargetError);
  const broadcastBusy = $derived(broadcastStore.broadcastBusy);
  const broadcastCounts = $derived(broadcastStore.broadcastCounts);
  const broadcastCountsLoading = $derived(Boolean(broadcastStore.broadcastCountsLoading));
  const selectedPlugins = $derived(broadcastStore.broadcastSelectedPlugins);
  const telegramEnabled = $derived(broadcastStore.broadcastTelegramEnabled);
  const emailEnabled = $derived(broadcastStore.broadcastEmailEnabled);
  const emailAvailable = $derived(broadcastStore.broadcastEmailAvailable);
  const emailAvailabilityKnown = $derived(broadcastStore.broadcastEmailAvailabilityKnown);
  const emailSelectable = $derived(!emailAvailabilityKnown || emailAvailable);
  const broadcastButtons = $derived(broadcastStore.broadcastButtons);
  const promoOptions = $derived(broadcastStore.broadcastPromoOptions);
  const promoOptionsLoading = $derived(Boolean(broadcastStore.broadcastPromoOptionsLoading));
  const promoOptionsLoaded = $derived(Boolean(broadcastStore.broadcastPromoOptionsLoaded));
  let scheduleNow = $state(Date.now());
  const scheduleEnabled = $derived(Boolean(broadcastStore.broadcastScheduleEnabled));
  const scheduledAt = $derived(broadcastStore.broadcastScheduledAt);
  const minimumScheduledAt = $derived(datetimeLocalValue(nextMinute(scheduleNow)));
  const scheduleInvalid = $derived.by(() => {
    if (!scheduleEnabled) return false;
    const date = new Date(scheduledAt);
    return !scheduledAt || Number.isNaN(date.getTime()) || date.getTime() <= scheduleNow;
  });
  const submitEnabled = $derived(!scheduleInvalid && broadcastStore.canSubmit());
  let hasChosenTarget = false;

  function handleTargetChange(values: string[]): void {
    // Selecting a specific group replaces the default "All active" selection.
    const targets =
      !hasChosenTarget && broadcastStore.broadcastTarget === "all" && values.length > 1
        ? values.filter((value) => value !== "all")
        : values;
    hasChosenTarget = true;
    const target = targets.join(",");
    const unavailable = targets.some(
      (name) => !targetOptions.some((option) => option.value === name && !option.disabled)
    );
    broadcastStore.updateField({
      broadcastTarget: target,
      broadcastTargetError: unavailable ? "broadcast_target_unavailable" : null,
    });
    writeTargetToRoute(target);
  }

  function routeTarget(): string {
    if (typeof window === "undefined") return "";
    return String(new URLSearchParams(window.location.search).get("broadcast_target") || "")
      .trim()
      .toLowerCase();
  }

  function writeTargetToRoute(target: string | null): void {
    if (typeof window === "undefined" || window.location.protocol === "file:") return;
    const query = new URLSearchParams(window.location.search);
    if (target) query.set("broadcast_target", target);
    else query.delete("broadcast_target");
    const search = query.toString();
    const nextUrl = `${window.location.pathname}${search ? `?${search}` : ""}${window.location.hash}`;
    const currentUrl = `${window.location.pathname}${window.location.search}${window.location.hash}`;
    if (nextUrl !== currentUrl) window.history.replaceState(window.history.state, "", nextUrl);
  }

  const broadcastTargetOptions = $derived(broadcastStore.BROADCAST_TARGET_OPTIONS);

  function datetimeLocalValue(timestamp: number): string {
    const date = new Date(timestamp);
    const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
    return local.toISOString().slice(0, 16);
  }

  function nextMinute(timestamp: number): number {
    return Math.ceil((timestamp + 1) / 60_000) * 60_000;
  }

  function defaultScheduledAt(timestamp: number): string {
    return datetimeLocalValue(timestamp + 60 * 60 * 1000);
  }

  function toggleSchedule(checked: boolean): void {
    const now = Date.now();
    scheduleNow = now;
    const existing = new Date(scheduledAt);
    const validExisting =
      scheduledAt && !Number.isNaN(existing.getTime()) && existing.getTime() > now;
    broadcastStore.updateField({
      broadcastScheduleEnabled: checked,
      broadcastScheduledAt: checked
        ? validExisting
          ? scheduledAt
          : defaultScheduledAt(now)
        : scheduledAt,
    });
  }

  // Append the resolved audience size to each option once counts are loaded.
  const targetOptions = $derived([
    ...broadcastTargets
      .filter((name) => /^user:-?\d+$/.test(name))
      .map((value) => ({
        value,
        label: `${at("broadcast_personal_target")} · ${value.slice(5)}`,
        disabled: false,
      })),
    ...broadcastTargetOptions.map((option) => {
      const count = broadcastCounts?.[option.value];
      if (count != null) return { ...option, label: `${option.label} (${count})` };
      if (broadcastCountsLoading) return { ...option, label: `${option.label} (...)` };
      return option;
    }),
  ]);

  const apiBlob = getAdminApiBlob();
  const draftId = $derived(broadcastStore.broadcastDraftId);
  const drafts = $derived(broadcastStore.broadcastDrafts);
  const hasContent = $derived(
    Boolean(
      broadcastStore.broadcastText ||
      writtenLanguages.length ||
      broadcastStore.broadcastImage ||
      broadcastStore.broadcastSurveyId ||
      broadcastButtons.length ||
      emailSubject.trim() ||
      Object.values(localizedEmailSubjects).some((value) => String(value ?? "").trim())
    )
  );
  let editorHeading = $state<HTMLHeadingElement>();
  let restoreError = $state(false);
  let savedContent = $state("");
  let savingDraft = $state(false);
  let submitting = $state(false);

  async function sendMessage() {
    submitting = true;
    try {
      await broadcastStore.runBroadcast();
    } finally {
      submitting = false;
    }
  }

  async function saveDraft() {
    const snapshot = messageFingerprint(broadcastStore);
    const revision = broadcastStore.broadcastDraftRevision;
    savingDraft = true;
    try {
      await broadcastStore.saveDraft();
    } finally {
      savingDraft = false;
    }
    if (revision !== broadcastStore.broadcastDraftRevision) savedContent = snapshot;
  }

  async function openMessage(item: BroadcastHistoryItem | null): Promise<boolean> {
    if (
      broadcastBusy ||
      (hasContent &&
        (!draftId || savedContent !== messageFingerprint(broadcastStore)) &&
        !window.confirm(at("broadcast_replace_confirm")))
    )
      return false;
    restoreError = false;
    broadcastStore.updateField({ broadcastBusy: true });
    try {
      let image: File | null = null;
      if (item?.imageId) {
        const blob = await apiBlob(`/admin/message-images/${encodeURIComponent(item.imageId)}`);
        image = new File([blob], `image.${blob.type.split("/")[1] || "webp"}`, { type: blob.type });
      }
      broadcastStore.openMessage(item, image);
      savedContent = messageFingerprint(broadcastStore);
      hasChosenTarget = Boolean(item);
      writeTargetToRoute(null);
      if (broadcastStore.broadcastButtons.some((b) => b.kind.startsWith("promo_")))
        void broadcastStore.loadPromoOptions();
      requestAnimationFrame(() => {
        editorHeading?.focus({ preventScroll: true });
        editorHeading?.scrollIntoView({ block: "start" });
      });
      return true;
    } catch {
      restoreError = true;
      return false;
    } finally {
      broadcastStore.updateField({ broadcastBusy: false });
    }
  }

  onMount(() => {
    void loadSurveys();
    const scheduleTimer = window.setInterval(() => {
      scheduleNow = Date.now();
    }, 15_000);
    const requestedTarget = routeTarget();
    if (requestedTarget) {
      hasChosenTarget = true;
      // Set before discovery completes so a plugin audience is retained when
      // the counts response supplies the dynamic target catalog.
      broadcastStore.updateField({ broadcastTarget: requestedTarget, broadcastTargetError: null });
    }
    void broadcastStore.loadCounts({ forSelection: true }).then(() => {
      if (!requestedTarget) return;
      if (broadcastStore.broadcastTarget !== requestedTarget) return;
      if (!broadcastStore.broadcastTargetError) return;
      broadcastStore.updateField({
        broadcastTarget: "",
        broadcastTargetError: "broadcast_target_unavailable",
      });
      writeTargetToRoute(null);
    });
    if (broadcastStore.broadcastButtons.some((button) => button.kind !== "url")) {
      broadcastStore.loadPromoOptions();
    }
    return () => window.clearInterval(scheduleTimer);
  });
</script>

<Card.Root>
  <Card.Header class="broadcast-editor-head">
    <h3 tabindex="-1" bind:this={editorHeading}
      >{draftId ? at("broadcast_draft_edit") : at("broadcast_title")}</h3
    >
    {#if drafts.length || draftId}
      <div class="broadcast-draft-tools">
        <AdminSelect
          value={draftId ? String(draftId) : ""}
          items={drafts.map((draft) => ({
            value: String(draft.broadcastId),
            label: draftTitle(draft),
          }))}
          placeholder={at("broadcast_drafts")}
          ariaLabel={at("broadcast_drafts")}
          disabled={broadcastBusy}
          onValueChange={(id) => {
            const item = drafts.find((d) => d.broadcastId === Number(id));
            if (item) void openMessage(item);
          }}
        />
        {#if draftId}
          <AdminButton
            size="icon"
            variant="ghost"
            aria-label={at("broadcast_draft_remove")}
            disabled={broadcastBusy}
            onclick={() => {
              if (draftId && window.confirm(at("broadcast_draft_remove_confirm")))
                void broadcastStore.deleteBroadcast(draftId);
            }}><Trash2 size={16} /></AdminButton
          >
          <AdminButton size="sm" disabled={broadcastBusy} onclick={() => openMessage(null)}>
            <Plus size={14} />{at("broadcast_title")}</AdminButton
          >
        {/if}
      </div>
    {/if}
  </Card.Header>
  {#if restoreError}<p class="admin-field-error" role="alert">{at("broadcast_restore_error")}</p
    >{/if}
  <Card.Content>
    <div class="admin-form">
      <div class="broadcast-setup-grid">
        <div class="admin-field-label broadcast-control-panel broadcast-audience-control">
          <span>{at("broadcast_label_audience", {}, "Audience")}</span>
          <AdminSelect
            multipleValues={broadcastTargets}
            items={targetOptions}
            ariaLabel={at("broadcast_label_audience", {}, "Audience")}
            placeholder={at("broadcast_select_audiences", {}, "Select audiences")}
            onOpen={() => void broadcastStore.loadCounts()}
            onMultipleValuesChange={handleTargetChange}
          />

          {#if broadcastTargetError}
            <small class="admin-field-error">
              {at("broadcast_target_unavailable", {}, "The requested audience is unavailable")}
            </small>
          {/if}
        </div>
        <div class="admin-field-label broadcast-control-panel">
          <span>{at("broadcast_channels_label", {}, "Delivery channels")}</span>
          <div class="broadcast-channels">
            <label class="broadcast-channel">
              <Checkbox
                checked={telegramEnabled}
                ariaLabel={at("broadcast_channel_telegram", {}, "Telegram")}
                onCheckedChange={(checked) =>
                  broadcastStore.updateField({ broadcastTelegramEnabled: checked })}
              />
              <span>{at("broadcast_channel_telegram", {}, "Telegram")}</span>
            </label>
            <label class="broadcast-channel">
              <Checkbox
                checked={emailEnabled && emailSelectable}
                disabled={emailAvailabilityKnown && !emailAvailable}
                ariaLabel={at("broadcast_channel_email", {}, "Email")}
                onCheckedChange={(checked) =>
                  broadcastStore.updateField({ broadcastEmailEnabled: checked })}
              />
              <span>{at("broadcast_channel_email", {}, "Email")}</span>
            </label>
            {#each broadcastStore.broadcastPlugins as plugin (plugin.key)}
              {const name = $derived(channelLabel(plugin.key, broadcastStore.broadcastPlugins, at))}
              <label class="broadcast-channel">
                <Checkbox
                  checked={selectedPlugins.includes(plugin.key)}
                  ariaLabel={name}
                  onCheckedChange={(checked) =>
                    broadcastStore.updateField({
                      broadcastSelectedPlugins: checked
                        ? [...selectedPlugins, plugin.key]
                        : selectedPlugins.filter((key) => key !== plugin.key),
                    })}
                />
                <span>{name}</span>
              </label>
            {/each}
          </div>
          {#if emailAvailabilityKnown && !emailAvailable}
            <small class="admin-muted"
              >{at(
                "broadcast_email_unavailable_hint",
                {},
                "Email channel unavailable: SMTP is not configured"
              )}</small
            >
          {/if}
        </div>
        <div class="admin-field-label broadcast-control-panel broadcast-language-control">
          <span>{at("broadcast_language_label", {}, "Language")}</span>
          <MessageLocaleTabs
            {languages}
            active={activeLanguage}
            written={writtenLanguages}
            {at}
            onSelect={(code) => broadcastStore.updateField({ broadcastLanguage: code })}
          />
        </div>
        <div
          class={[
            "admin-field-label broadcast-control-panel broadcast-schedule-control",
            { "is-invalid": scheduleInvalid },
          ]}
        >
          <span>{at("broadcast_schedule_label", {}, "Send time")}</span>
          <div class="broadcast-schedule-row">
            <label class="broadcast-channel broadcast-schedule-toggle">
              <Checkbox
                checked={scheduleEnabled}
                ariaLabel={at("broadcast_schedule_later", {}, "Schedule for later")}
                onCheckedChange={toggleSchedule}
              />
              {#if !scheduleEnabled}
                <span>{at("broadcast_schedule_later", {}, "Schedule for later")}</span>
              {/if}
            </label>
            {#if scheduleEnabled}
              <div class="broadcast-schedule-input">
                <DateInput
                  id="broadcast-scheduled-at"
                  withTime
                  value={scheduledAt}
                  min={minimumScheduledAt}
                  ariaLabel={at("broadcast_scheduled_at", {}, "Scheduled")}
                  invalid={scheduleInvalid}
                  describedBy={scheduleInvalid ? "broadcast-schedule-error" : undefined}
                  locale={at("calendar_locale", {}, "en")}
                  clearLabel={at("clear_date", {}, "Clear date")}
                  onValueChange={(value) =>
                    broadcastStore.updateField({ broadcastScheduledAt: value })}
                />
              </div>
            {/if}
          </div>
          {#if scheduleEnabled && scheduleInvalid}
            <small
              id="broadcast-schedule-error"
              class="admin-field-error broadcast-schedule-error"
              role="alert"
            >
              {at("broadcast_schedule_future", {}, "The send time must be in the future")}
            </small>
          {/if}
        </div>
      </div>
      {#if emailEnabled && emailSelectable}
        <Label.Root class="admin-field-label">
          <span>{at("broadcast_email_subject_label", {}, "Email subject")}</span>
          <Input
            value={emailSubject}
            placeholder={at(
              "broadcast_email_subject_placeholder",
              {},
              "Leave empty to use the default subject"
            )}
            oninput={(e) => setEmailSubject((e.currentTarget as HTMLInputElement).value)}
          />
        </Label.Root>
      {/if}
      <div class="admin-field-label">
        <span>{at("broadcast_label_text", {}, "Message Text")}</span>
        <small>{at("broadcast_hint_text", {}, "Telegram HTML formatting supported")}</small>
        <MessageComposer
          value={activeText}
          onInput={setText}
          shortcodes={broadcastStore.broadcastShortcodes}
          onRequestShortcodes={broadcastStore.loadShortcodes}
          {at}
          placeholder={at("broadcast_editor_placeholder", {}, "Broadcast text...")}
        />
      </div>

      <div class="admin-field-label">
        <span>{at("message_image_label", {}, "Image")}</span>
        <ImageAttachment
          bind:file={broadcastStore.broadcastImage}
          disabled={broadcastBusy}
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

      <div class="admin-field-label">
        <div class="broadcast-preview-head">
          <span>{at("broadcast_preview_title", {}, "Preview")}</span>
          <div class="broadcast-preview-actions">
            <AdminButton
              size="sm"
              variant="ghost"
              disabled={previewBusy || (!previewWire && !broadcastStore.broadcastImage)}
              onclick={() => broadcastStore.sendPreview("render")}
            >
              {at("broadcast_preview_render", {}, "Refresh with data")}
            </AdminButton>
            <AdminButton
              size="sm"
              variant="ghost"
              disabled={previewBusy || (!previewWire && !broadcastStore.broadcastImage)}
              onclick={() => broadcastStore.sendPreview("send_telegram")}
            >
              {at("broadcast_preview_send", {}, "Send to my Telegram")}
            </AdminButton>
          </div>
        </div>
        {#if previewText}
          <div class="broadcast-preview">
            <TelegramPreview
              wire={previewText}
              samples={previewResult?.renderedText ? undefined : PREVIEW_SAMPLES}
            />
            {#if selectedSurvey}<div class="survey-buttons">
                {#each selectedSurvey.multiple_questions ? [at("survey_start_button")] : selectedSurvey.options as label (label)}<span
                    >{label}</span
                  >{/each}
              </div>{/if}
          </div>
        {:else}
          <div class="broadcast-preview broadcast-preview-empty">
            {at("broadcast_preview_placeholder", {}, "The message preview will appear here")}
          </div>
        {/if}
        {#if previewResult}
          {#if previewResult.unknownShortcodes.length}
            <small class="admin-muted broadcast-preview-warn"
              >{at("broadcast_preview_unknown", {}, "Unknown shortcodes")}:
              {previewResult.unknownShortcodes.join(", ")}</small
            >
          {/if}
          <small class="admin-muted"
            >{at("broadcast_preview_length", {}, "Length")}: {previewResult.length}</small
          >
        {/if}
      </div>
      <section class="broadcast-extras" aria-label={at("survey_broadcast_extras")}>
        <h4>{at("survey_broadcast_extras")}</h4>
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
            language={activeLanguage}
            buttons={broadcastButtons}
            {at}
            max={broadcastStore.MAX_BROADCAST_BUTTONS}
            {promoOptions}
            {promoOptionsLoading}
            {promoOptionsLoaded}
            onAdd={broadcastStore.addButton}
            onRemove={broadcastStore.removeButton}
            onUpdate={broadcastStore.updateButton}
            onReorder={broadcastStore.moveButton}
            onRequestPromoOptions={broadcastStore.loadPromoOptions}
          />
        </div>
        <MessageSurveyAttachment
          {at}
          {surveys}
          error={catalogError}
          value={broadcastStore.broadcastSurveyId}
          onchange={(value) => broadcastStore.updateField({ broadcastSurveyId: value })}
          onload={() => void loadSurveys()}
        />
      </section>
      <div class="broadcast-send-actions">
        <AdminButton onclick={saveDraft} disabled={broadcastBusy || !hasContent}>
          <Save size={14} />{savingDraft ? at("saving") : at("broadcast_save_draft")}
        </AdminButton>
        <AdminButton variant="primary" onclick={sendMessage} disabled={!submitEnabled}>
          <Send size={14} />
          {submitting
            ? at("btn_sending", {}, "Sending...")
            : scheduleEnabled
              ? at("broadcast_schedule_action", {}, "Schedule broadcast")
              : at("btn_queue", {}, "Queue Message")}
        </AdminButton>
      </div>
    </div>
  </Card.Content>
</Card.Root>

<BroadcastHistory {at} {currentLang} {onOpenUserCard} onreuse={openMessage} />

<style>
  :global(.broadcast-editor-head),
  .broadcast-draft-tools,
  .broadcast-send-actions {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    min-width: 0;
  }
  :global(.broadcast-editor-head) {
    justify-content: space-between;
  }
  :global(.broadcast-editor-head) h3 {
    font-size: 16px;
    margin: 0;
    scroll-margin-top: 24px;
  }
  .broadcast-draft-tools :global(.admin-select-trigger) {
    max-width: min(320px, 100%);
    min-width: 0;
  }
  @media (max-width: 640px) {
    .broadcast-draft-tools,
    .broadcast-send-actions :global(button) {
      width: 100%;
    }
    .broadcast-draft-tools :global(.admin-select-trigger) {
      flex: 1 1 calc(100% - 48px);
      max-width: 100%;
    }
    .broadcast-draft-tools :global(.admin-btn-sm) {
      width: 100%;
    }
  }

  .broadcast-extras {
    display: grid;
    gap: 0.85rem;
    border-block: 1px solid var(--admin-border);
    padding-block: 1rem;
  }
  .broadcast-extras h4 {
    margin: 0;
  }
  .survey-buttons {
    display: grid;
    gap: 0.3rem;
    margin-top: 0.7rem;
  }
  .survey-buttons span {
    text-align: center;
    background: var(--admin-surface);
    border: 1px solid var(--admin-border);
    padding: 0.35rem 0.6rem;
    border-radius: 8px;
    overflow-wrap: anywhere;
  }
  .broadcast-setup-grid {
    display: grid;
    grid-template-columns: minmax(230px, 1.3fr) minmax(180px, 0.75fr) minmax(210px, 0.95fr) minmax(
        260px,
        1.15fr
      );
    gap: 10px;
    align-items: stretch;
  }

  .broadcast-control-panel {
    min-width: 0;
    padding: 10px 11px;
    border: 1px solid color-mix(in srgb, var(--admin-border) 82%, transparent);
    border-radius: 11px;
    background: var(--admin-surface-2);
    transition:
      border-color 0.16s ease,
      background 0.16s ease;
  }

  .broadcast-control-panel > span:first-child {
    color: var(--admin-muted);
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }

  .broadcast-language-control :global(.message-locale-tabs) {
    min-height: 36px;
    align-items: center;
    margin: 0;
  }

  .broadcast-channels {
    display: flex;
    gap: 16px;
    align-items: center;
    min-height: 36px;
    flex-wrap: wrap;
  }

  .broadcast-channel {
    display: inline-flex;
    min-width: 0;
    overflow-wrap: anywhere;
    gap: 8px;
    align-items: center;
    cursor: pointer;
  }

  .broadcast-schedule-row {
    display: flex;
    gap: 8px;
    align-items: center;
    min-width: 0;
    min-height: 36px;
  }

  .broadcast-schedule-toggle {
    flex: 0 0 auto;
  }

  .broadcast-schedule-input {
    display: flex;
    min-width: 0;
    flex: 1 1 auto;
    animation: broadcast-schedule-input-in 0.16s ease-out both;
  }

  .broadcast-schedule-input :global(.date-input-shell) {
    width: 100%;
  }

  .broadcast-schedule-input :global(.date-input) {
    width: auto;
    height: 36px;
    min-width: 0;
    min-height: 36px;
    flex: 1 1 0;
  }

  .broadcast-schedule-input :global(.input-error) {
    background: color-mix(in srgb, var(--danger) 8%, var(--admin-bg));
  }

  .broadcast-schedule-control.is-invalid {
    border-color: color-mix(in srgb, var(--danger) 68%, var(--admin-border));
    background: color-mix(in srgb, var(--danger) 5%, var(--admin-surface-2));
  }

  .broadcast-schedule-error {
    line-height: 1.35;
  }

  @keyframes broadcast-schedule-input-in {
    from {
      opacity: 0;
      transform: translateX(4px);
    }
    to {
      opacity: 1;
      transform: none;
    }
  }

  .broadcast-preview-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .broadcast-preview-actions {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .broadcast-preview {
    padding: 12px 14px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    background: var(--admin-surface-2);
    font-size: 14px;
    line-height: 1.55;
    white-space: pre-wrap;
    word-break: break-word;
  }

  .broadcast-preview-empty {
    color: var(--admin-dim);
  }

  .broadcast-preview :global(p) {
    margin: 0 0 8px 0;
  }

  .broadcast-preview :global(p:last-child) {
    margin-bottom: 0;
  }

  .broadcast-preview :global(pre) {
    padding: 8px 10px;
    border-radius: 8px;
    background: var(--admin-surface);
    font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 13px;
  }

  .broadcast-preview :global(blockquote) {
    margin: 0 0 8px 0;
    padding-left: 10px;
    border-left: 3px solid var(--admin-border);
    color: var(--admin-muted);
  }

  .broadcast-preview :global(.broadcast-preview-chip) {
    display: inline-block;
    padding: 1px 6px;
    border-radius: 6px;
    background: color-mix(in srgb, var(--accent) 18%, transparent);
    color: var(--accent);
    font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 12px;
  }

  .broadcast-preview-warn {
    color: #f4b740;
  }

  @media (max-width: 1180px) {
    .broadcast-setup-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (max-width: 680px) {
    .broadcast-setup-grid {
      grid-template-columns: minmax(0, 1fr);
    }

    .broadcast-control-panel {
      padding: 10px;
    }

    .broadcast-channels {
      gap: 12px;
      min-height: 46px;
    }

    .broadcast-audience-control :global(.admin-select-trigger),
    .broadcast-language-control :global(.message-locale-tabs),
    .broadcast-schedule-row {
      min-height: 46px;
    }

    .broadcast-audience-control :global(.admin-select-trigger) {
      height: 46px;
    }

    .broadcast-schedule-input :global(.date-input) {
      height: 46px;
      min-height: 46px;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .broadcast-control-panel {
      transition: none;
    }

    .broadcast-schedule-input {
      animation: none;
    }
  }
</style>
