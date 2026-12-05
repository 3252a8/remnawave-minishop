<script lang="ts">
  import { onMount } from "svelte";
  import { getAdminApi } from "$lib/admin/context";
  import BannerAppearanceFields from "$lib/admin/components/BannerAppearanceFields.svelte";
  import ContentAudienceFields from "$lib/admin/components/ContentAudienceFields.svelte";
  import { openBannerPreview } from "$lib/webapp/bannerPreview";
  import { unwrap } from "$lib/webapp/publicApi";
  import type { components } from "$lib/api/openapi.generated";
  import type { Translate } from "$lib/webapp/types";
  import {
    AdminButton,
    AdminField,
    AdminFormGrid,
    AdminSelect,
    AdminEmptyState,
  } from "$components/patterns/admin/index.js";
  import { Card, Checkbox, DateInput, Dialog, Input, Textarea } from "$components/ui";
  import { Megaphone, Pencil, Plus } from "$components/ui/icons.js";

  type Props = { at: Translate; currentLang: string; homeUrl: () => string };
  type Item = components["schemas"]["BannerAdminItem"];
  type Language = "ru" | "en";
  type Texts = Record<Language, { title: string; body: string }>;
  let { at, currentLang, homeUrl }: Props = $props();
  const api = getAdminApi();
  const toneLabels = $derived({
    info: at("banners_info"),
    warning: at("banners_warning"),
    danger: at("banners_danger"),
    success: at("banners_success"),
  });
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
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  function localInput(iso: string | null | undefined) {
    if (!iso) return "";
    const date = new Date(iso);
    return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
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
        texts: Object.fromEntries(Object.entries(texts).filter(([, v]) => v.title.trim())),
      },
      language
    );
  }
  const empty = (): Texts => ({ ru: { title: "", body: "" }, en: { title: "", body: "" } });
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
  function normalized(source: Item["texts"]): Texts {
    const next = empty();
    for (const lang of ["ru", "en"] as const) {
      const text = source[lang];
      if (text) next[lang] = { title: text.title, body: text.body || "" };
    }
    return next;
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
    language = currentLang === "en" ? "en" : "ru";
    error = "";
    open = true;
  }
  function template(name: string) {
    if (!templates[name]) return;
    texts = normalized(templates[name]);
    tone = name === "holiday" ? "success" : name === "incident" ? "danger" : "warning";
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
      texts: Object.fromEntries(Object.entries(texts).filter(([, copy]) => copy.title.trim())),
      starts_at: start ? new Date(start).toISOString() : null,
      ends_at: end ? new Date(end).toISOString() : null,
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
          : "banners_save_error";
      if (conflict) await load();
    } finally {
      busy = false;
    }
  }
</script>

<Card.Root class="admin-card">
  <Card.Header
    ><div class="panel-heading"
      ><h2><Megaphone size={18} />{at("banners_title")}</h2>
      <AdminButton variant="primary" disabled={rows === null} onclick={() => show(null)}
        ><Plus size={15} />{at("banners_new")}</AdminButton
      ></div
    ></Card.Header
  >
  <Card.Content>
    {#if loadingError}<div role="alert"
        >{at("banners_load_error")} <AdminButton onclick={load}>{at("retry")}</AdminButton></div
      >
    {:else if rows === null}<AdminEmptyState>{at("loading")}</AdminEmptyState>
    {:else if !rows.length}<AdminEmptyState>{at("banners_empty")}</AdminEmptyState>
    {:else}<ul
        >{#each rows as row (row.id)}
          <li
            ><div
              ><strong
                >{(row.texts[currentLang === "en" ? "en" : "ru"] || row.texts.en || row.texts.ru)
                  ?.title}</strong
              ><small
                >{toneLabels[row.tone]} · {at(row.enabled ? "enabled" : "disabled")} · {at(
                  row.audience_targets.length ? "content_audience_selected" : "content_audience_all"
                )}</small
              ></div
            ><AdminButton variant="ghost" onclick={() => show(row)}
              ><Pencil size={14} />{at("banners_edit")}</AdminButton
            ></li
          >
        {/each}</ul
      >{/if}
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
    <AdminFormGrid>
      <AdminField label={at("language")}
        ><AdminSelect
          value={language}
          ariaLabel={at("language")}
          items={["ru", "en"].map((value) => ({
            value,
            label: value === "ru" ? at("banners_ru") : at("banners_en"),
          }))}
          onValueChange={(value) => (language = value === "en" ? "en" : "ru")}
        /></AdminField
      >
    </AdminFormGrid>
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
    <label class="enabled"><Checkbox bind:checked={enabled} />{at("banners_enable")}</label>
    {#if error}<p role="alert">{at(error)}</p>{/if}
  </div>
  {#snippet footer()}<AdminButton variant="ghost" onclick={preview}
      >{at("banner_preview_home")}</AdminButton
    ><AdminButton variant="ghost" disabled={busy} onclick={() => (open = false)}
      >{at("cancel")}</AdminButton
    ><AdminButton variant="primary" disabled={busy || !audienceValid} onclick={save}
      >{at("save")}</AdminButton
    >{/snippet}
</Dialog>

<style>
  h2,
  .panel-heading,
  li,
  .enabled {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  h2 {
    font-size: 1rem;
    margin: 0;
  }
  .panel-heading,
  li {
    justify-content: space-between;
    flex-wrap: wrap;
  }
  .banner-form,
  ul {
    display: grid;
    gap: 12px;
    min-width: 0;
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li > div {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  small {
    display: block;
    color: var(--admin-muted);
  }
  @media (max-width: 540px) {
    .panel-heading {
      align-items: stretch;
      flex-direction: column;
    }
  }
</style>
