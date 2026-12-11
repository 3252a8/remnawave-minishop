<script lang="ts">
  import { onMount } from "svelte";
  import { getAdminApi } from "$lib/admin/context";
  import { registerSectionCreate } from "$lib/admin/sectionActions.svelte";
  import { fmtDateTime } from "$lib/admin/format.js";
  import BannerActionFields from "$lib/admin/components/BannerActionFields.svelte";
  import BannerAppearanceFields from "$lib/admin/components/BannerAppearanceFields.svelte";
  import {
    bannerActionBody,
    bannerActionDraft,
    bannerActionProblem,
    bannerPromoErrorKey,
    type BannerActionDraft,
  } from "$lib/admin/bannerAction";
  import ContentAudienceFields from "$lib/admin/components/ContentAudienceFields.svelte";
  import { openBannerPreview } from "$lib/webapp/bannerPreview";
  import { unwrap } from "$lib/webapp/publicApi";
  import type { components } from "$lib/api/openapi.generated";
  import type { Translate } from "$lib/webapp/types";
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminField,
    AdminFormGrid,
    AdminSelect,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import type { AdminBadgeVariant } from "$components/patterns/admin/types";
  import { Card, Checkbox, DateInput, Dialog, Input, Textarea } from "$components/ui";
  import { Tabs } from "$components/ui/primitives.js";
  import { Check, Eye, Pencil, Plus } from "$components/ui/icons.js";

  type Props = { at: Translate; currentLang: string; homeUrl: () => string };
  type Item = components["schemas"]["BannerAdminItem"];
  type Language = "ru" | "en";
  type Texts = Record<Language, { title: string; body: string; button: string }>;
  let { at, currentLang, homeUrl }: Props = $props();
  const api = getAdminApi();
  const LANGUAGES = ["ru", "en"] as const;
  const toneLabels = $derived({
    info: at("banners_info"),
    warning: at("banners_warning"),
    danger: at("banners_danger"),
    success: at("banners_success"),
  });
  const headers = $derived([
    at("banners_col_banner"),
    at("status"),
    at("banners_schedule"),
    at("content_audience_visibility"),
    at("actions"),
  ]);
  const tableLayout = {
    columnWidths: ["36%", "16%", "22%", "16%", "10%"],
    minWidth: "0",
  };
  let rows = $state<Item[] | null>(null),
    templates = $state<components["schemas"]["BannerAdminList"]["templates"]>({});
  let loadingError = $state(false),
    open = $state(false),
    busy = $state(false),
    error = $state("");
  let editing = $state<Item | null>(null),
    enabled = $state(false),
    tone = $state<Item["tone"]>("info");
  let visibility = $state<"all" | "selected">("all");
  let targets = $state<string[]>([]);
  const audienceValid = $derived(visibility === "all" || targets.length > 0);
  let start = $state(""),
    end = $state(""),
    language = $state<Language>("ru");
  let color = $state(""),
    icon = $state(""),
    customEmojiId = $state("");
  let action = $state<BannerActionDraft>(bannerActionDraft(null));
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  function localInput(iso: string | null | undefined) {
    if (!iso) return "";
    const date = new Date(iso);
    return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
  }
  function filledTexts(source: Item["texts"]) {
    return Object.fromEntries(Object.entries(source).filter(([, copy]) => copy.title.trim()));
  }
  function preview() {
    if (!texts.ru.title.trim() && !texts.en.title.trim()) {
      error = "banners_text_required";
      return;
    }
    openBannerPreview(
      homeUrl(),
      {
        id: editing?.id ?? 0,
        tone,
        color: color || null,
        icon: icon || null,
        icon_custom_emoji_id: customEmojiId || null,
        texts: filledTexts(texts),
        action: previewAction(bannerActionBody(action)),
      },
      language
    );
  }
  // The cabinet shows the button of a preview without checking the code for the admin.
  function previewAction(stored: ReturnType<typeof bannerActionBody> | undefined) {
    return stored ? { kind: stored.kind, promo_code: stored.promo_code, plan_id: null } : null;
  }
  function previewRow(row: Item) {
    const preferred = currentLang === "en" ? "en" : "ru";
    openBannerPreview(
      homeUrl(),
      {
        id: row.id,
        tone: row.tone,
        color: row.color,
        icon: row.icon,
        icon_custom_emoji_id: row.icon_custom_emoji_id,
        texts: row.texts,
        action: previewAction(row.action),
      },
      row.texts[preferred] ? preferred : Object.keys(row.texts)[0] || preferred
    );
  }
  const empty = (): Texts => ({
    ru: { title: "", body: "", button: "" },
    en: { title: "", body: "", button: "" },
  });
  let texts = $state<Texts>(empty());
  async function load() {
    loadingError = false;
    try {
      const result = unwrap(await api("/admin/home/banners"));
      rows = result.banners;
      templates = result.templates;
    } catch {
      loadingError = true;
    }
  }
  onMount(() => {
    void load();
  });
  // Appearance has no list of its own, so the page header creates a banner,
  // like every other section; it waits until the list and templates loaded.
  $effect(() => {
    if (rows !== null)
      return registerSectionCreate(
        "appearance",
        at("banners_new"),
        () => show(null),
        at("banners_new_short")
      );
  });
  function normalized(source: Item["texts"]): Texts {
    const next = empty();
    for (const lang of LANGUAGES) {
      const text = source[lang];
      if (text)
        next[lang] = { title: text.title, body: text.body || "", button: text.button || "" };
    }
    return next;
  }
  function rowTitle(row: Item) {
    return (row.texts[currentLang === "en" ? "en" : "ru"] || row.texts.en || row.texts.ru)?.title;
  }
  function rowLanguages(row: Item) {
    return LANGUAGES.filter((lang) => row.texts[lang]?.title.trim())
      .map((lang) => lang.toUpperCase())
      .join(" · ");
  }
  // What the cabinet does with the banner right now: off, waiting for its start, past its end, or showing.
  function statusBadge(row: Item): { label: string; variant: AdminBadgeVariant } {
    const now = Date.now();
    if (!row.enabled) return { label: at("banners_status_off"), variant: "muted" };
    if (row.ends_at && new Date(row.ends_at).getTime() <= now)
      return { label: at("banners_status_ended"), variant: "muted" };
    if (row.starts_at && new Date(row.starts_at).getTime() > now)
      return { label: at("banners_status_scheduled"), variant: "info" };
    return { label: at("banners_status_live"), variant: "success" };
  }
  function schedule(row: Item) {
    if (row.starts_at && row.ends_at)
      return at("banners_schedule_range", {
        start: fmtDateTime(row.starts_at),
        end: fmtDateTime(row.ends_at),
      });
    if (row.starts_at) return at("banners_schedule_from", { date: fmtDateTime(row.starts_at) });
    if (row.ends_at) return at("banners_schedule_until", { date: fmtDateTime(row.ends_at) });
    return at("banners_schedule_open");
  }
  function show(row: Item | null) {
    editing = row;
    enabled = row?.enabled ?? false;
    targets = [...(row?.audience_targets ?? [])];
    visibility = targets.length ? "selected" : "all";
    tone = row?.tone ?? "info";
    color = row?.color || "";
    icon = row?.icon || "";
    customEmojiId = row?.icon_custom_emoji_id || "";
    start = localInput(row?.starts_at);
    end = localInput(row?.ends_at);
    texts = normalized(row?.texts || {});
    action = bannerActionDraft(row?.action);
    const preferred = currentLang === "en" ? "en" : "ru";
    language = row && !row.texts[preferred] && row.texts.en ? "en" : preferred;
    error = "";
    open = true;
  }
  function template(name: string) {
    if (!templates[name]) return;
    texts = normalized(templates[name]);
    tone =
      name === "holiday" || name === "promo"
        ? "success"
        : name === "incident"
          ? "danger"
          : "warning";
    if (name === "promo") action = { ...action, kind: "checkout_promo" };
  }
  async function save() {
    if (busy || !audienceValid) return;
    if (!texts.ru.title.trim() && !texts.en.title.trim()) {
      error = "banners_text_required";
      return;
    }
    if (start && end && start >= end) {
      error = "banners_dates";
      return;
    }
    const actionProblem = bannerActionProblem(action, texts);
    if (actionProblem) {
      error = actionProblem;
      return;
    }
    busy = true;
    error = "";
    const body = {
      id: editing?.id ?? null,
      revision: editing?.revision ?? 0,
      tone,
      color: color || null,
      icon: icon || null,
      icon_custom_emoji_id: customEmojiId || null,
      enabled,
      audience_targets: visibility === "all" ? [] : targets,
      texts: filledTexts(texts),
      starts_at: start ? new Date(start).toISOString() : null,
      ends_at: end ? new Date(end).toISOString() : null,
      action: bannerActionBody(action),
    };
    try {
      const response = unwrap(
        await api("/admin/home/banners", { method: "POST" as const, body: JSON.stringify(body) })
      );
      rows = [response, ...(rows || []).filter((row) => row.id !== response.id)].sort(
        (a, b) => b.id - a.id
      );
      open = false;
    } catch (cause) {
      const code = cause && typeof cause === "object" && "error" in cause ? cause.error : undefined;
      const conflict =
        typeof cause === "object" &&
        cause !== null &&
        (code === "banner_changed" || ("status" in cause && cause.status === 409));
      error = conflict
        ? "banners_conflict"
        : code === "invalid_audience"
          ? "broadcast_target_unavailable"
          : bannerPromoErrorKey(code) || "banners_save_error";
      if (conflict) await load();
    } finally {
      busy = false;
    }
  }
</script>

<Card.Root>
  <Card.Header class="admin-cn-card-header--lead">
    <Card.Title class="admin-cn-card-title--section">{at("banners_title")}</Card.Title>
    <Card.Description>{at("banners_hint")}</Card.Description>
    {#if rows?.length}<Card.Action><AdminBadge>{rows.length}</AdminBadge></Card.Action>{/if}
  </Card.Header>
  <Card.Content class="admin-cn-card-content--flush">
    {#if loadingError}
      <AdminEmptyState role="alert" title={at("banners_load_error")}>
        {#snippet actions()}
          <AdminButton size="sm" onclick={load}>{at("retry")}</AdminButton>
        {/snippet}
      </AdminEmptyState>
    {:else if rows === null}
      <AdminTableSkeleton
        {headers}
        rows={3}
        rowHeight={56}
        actionColumn
        layout="fixed"
        {...tableLayout}
      />
    {:else if !rows.length}
      <AdminEmptyState title={at("banners_empty")} description={at("banners_empty_hint")}>
        {#snippet actions()}
          <AdminButton size="sm" variant="primary" onclick={() => show(null)}
            ><Plus size={14} />{at("banners_new")}</AdminButton
          >
        {/snippet}
      </AdminEmptyState>
    {:else}
      <AdminTable aria-label={at("banners_title")} layout="fixed" {...tableLayout}>
        <thead>
          <tr>
            {#each headers as header (header)}<th scope="col">{header}</th>{/each}
          </tr>
        </thead>
        <tbody>
          {#each rows as row (row.id)}
            {@const badge = statusBadge(row)}
            {@const title = rowTitle(row) || ""}
            <tr>
              <td class="admin-cell-primary" data-label={headers[0]}>
                <div class="banner-identity">
                  <strong>{title}</strong>
                  <small
                    >{toneLabels[row.tone]} · {rowLanguages(row)}{#if row.action}
                      · {at("banners_with_button")}{/if}</small
                  >
                </div>
              </td>
              <td data-label={headers[1]}>
                <AdminBadge variant={badge.variant} wrap>{badge.label}</AdminBadge>
              </td>
              <td class="admin-cell-wrap banner-schedule" data-label={headers[2]}>
                {schedule(row)}
              </td>
              <td class="admin-cell-wrap" data-label={headers[3]}>
                {at(
                  row.audience_targets.length ? "content_audience_selected" : "content_audience_all"
                )}
              </td>
              <td class="admin-cell-actions" data-label={headers[4]}>
                <div class="banner-row-actions">
                  <AdminButton
                    size="icon"
                    variant="ghost"
                    aria-label={at("banners_preview_named", { name: title })}
                    onclick={() => previewRow(row)}><Eye size={15} /></AdminButton
                  >
                  <AdminButton
                    size="icon"
                    variant="ghost"
                    aria-label={at("banners_edit_named", { name: title })}
                    onclick={() => show(row)}><Pencil size={15} /></AdminButton
                  >
                </div>
              </td>
            </tr>
          {/each}
        </tbody>
      </AdminTable>
    {/if}
  </Card.Content>
</Card.Root>
<Dialog
  {open}
  title={at(editing ? "banners_edit" : "banners_new")}
  class="admin-dialog"
  mobileFullscreen
  closeLabel={at("close")}
  showCloseButton={!busy}
  onclose={() => {
    if (!busy) open = false;
  }}
>
  <div class="banner-form">
    {#if !editing}
      <AdminField label={at("banners_template")}
        ><AdminSelect
          value=""
          placeholder={at("banners_blank")}
          ariaLabel={at("banners_template")}
          items={Object.keys(templates).map((value) => ({
            value,
            label: templates[value][currentLang]?.title || templates[value].en?.title || value,
          }))}
          onValueChange={template}
        /></AdminField
      >
    {/if}
    <div class="banner-texts">
      <Tabs.Root
        class="admin-tabs-root"
        value={language}
        onValueChange={(value) => (language = value === "en" ? "en" : "ru")}
      >
        <Tabs.List class="admin-tabs-list" aria-label={at("language")}>
          {#each LANGUAGES as lang (lang)}
            <Tabs.Trigger class="admin-tabs-trigger" value={lang}
              >{at(lang === "ru" ? "banners_ru" : "banners_en")}{#if texts[lang].title.trim()}<span
                  class="banner-lang-filled"
                  ><Check size={13} aria-hidden="true" /><span class="sr-only"
                    >{at("banners_language_filled")}</span
                  ></span
                >{/if}</Tabs.Trigger
            >
          {/each}
        </Tabs.List>
      </Tabs.Root>
      <AdminField label={at("banners_title_field")}
        ><Input
          bind:value={texts[language].title}
          maxlength={120}
          aria-label={at("banners_title_field")}
        /></AdminField
      >
      <AdminField label={at("banners_body")}
        ><Textarea
          bind:value={texts[language].body}
          maxlength={1200}
          rows={3}
          ariaLabel={at("banners_body")}
        /></AdminField
      >
      {#if action.kind}
        <AdminField label={at("banners_button_label")} hint={at("banners_button_hint")}
          ><Input
            bind:value={texts[language].button}
            maxlength={32}
            aria-label={at("banners_button_label")}
          /></AdminField
        >
      {/if}
    </div>
    <section class="banner-action-section" aria-label={at("banners_action_section")}>
      <h3>{at("banners_action_section")}</h3>
      <BannerActionFields {at} {action} disabled={busy} onchange={(next) => (action = next)} />
    </section>
    <BannerAppearanceFields
      {at}
      {tone}
      {color}
      {icon}
      {customEmojiId}
      onchange={(next) => {
        tone = next.tone;
        color = next.color;
        icon = next.icon;
        customEmojiId = next.customEmojiId;
      }}
    />
    <div class="banner-schedule-fields">
      <AdminFormGrid>
        <AdminField label={at("banners_start")}
          ><DateInput
            withTime
            bind:value={start}
            locale={currentLang}
            ariaLabel={at("banners_start")}
            clearLabel={at("clear")}
          /></AdminField
        >
        <AdminField label={at("banners_end")}
          ><DateInput
            withTime
            bind:value={end}
            locale={currentLang}
            ariaLabel={at("banners_end")}
            clearLabel={at("clear")}
          /></AdminField
        >
      </AdminFormGrid>
      <small>{at("banner_timezone", { zone })}</small>
    </div>
    <ContentAudienceFields
      {at}
      mode={visibility}
      {targets}
      disabled={busy}
      onmodechange={(value) => {
        if (value !== "invited") visibility = value;
      }}
      ontargetschange={(value) => (targets = value)}
    />
    <label class="banner-enabled"><Checkbox bind:checked={enabled} />{at("banners_enable")}</label>
    {#if error}<p class="banner-error" role="alert">{at(error)}</p>{/if}
  </div>
  {#snippet footer()}
    <div class="banner-dialog-actions">
      <AdminButton variant="ghost" class="banner-preview" onclick={preview}
        ><Eye size={15} />{at("banner_preview_home")}</AdminButton
      >
      <AdminButton disabled={busy} onclick={() => (open = false)}>{at("cancel")}</AdminButton>
      <AdminButton variant="primary" disabled={busy || !audienceValid} onclick={save}
        >{at("save")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<style>
  .banner-identity,
  .banner-form,
  .banner-texts,
  .banner-schedule-fields {
    display: grid;
    min-width: 0;
  }
  .banner-identity {
    gap: 2px;
  }
  .banner-identity strong {
    overflow-wrap: anywhere;
  }
  .banner-identity small,
  .banner-schedule-fields small {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .banner-schedule {
    font-variant-numeric: tabular-nums;
  }
  .banner-row-actions {
    display: flex;
    justify-content: flex-end;
    gap: 4px;
  }
  .banner-form {
    gap: 16px;
  }
  .banner-texts {
    gap: 12px;
  }
  .banner-lang-filled {
    display: inline-flex;
    margin-inline-start: 6px;
    vertical-align: -2px;
    color: var(--success);
  }
  .banner-schedule-fields {
    gap: 6px;
  }
  .banner-action-section {
    display: grid;
    gap: 12px;
    padding-block: 16px;
    border-block: 1px solid var(--admin-border, var(--border));
  }
  .banner-action-section h3 {
    margin: 0;
    font-size: 14px;
    font-weight: 600;
  }
  .banner-enabled {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .banner-error {
    margin: 0;
    color: var(--danger);
  }
  .banner-dialog-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
  .banner-dialog-actions :global(.banner-preview) {
    margin-inline-end: auto;
  }
  @media (max-width: 540px) {
    .banner-dialog-actions :global(.admin-btn) {
      flex: 1 1 0;
    }
    .banner-dialog-actions :global(.banner-preview) {
      flex-basis: 100%;
      margin-inline-end: 0;
    }
  }
</style>
