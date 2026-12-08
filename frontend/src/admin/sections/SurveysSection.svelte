<script lang="ts">
  import { onMount, tick } from "svelte";
  import { registerSectionCreate } from "$lib/admin/sectionActions.svelte";
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminField,
    AdminFormGrid,
    AdminSelect,
    AdminSortableHeader,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import type { AdminBadgeVariant, TranslateFn } from "$components/patterns/admin/types";
  import * as Card from "$components/ui/card/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { Switch } from "$components/ui/primitives.js";
  import { Input } from "$components/ui/index.js";
  import { ArrowLeft, Plus, Trash2, Eye, Copy, Pencil } from "$components/ui/icons.js";
  import BannerAppearanceFields from "$lib/admin/components/BannerAppearanceFields.svelte";
  import ContentAudienceFields from "$lib/admin/components/ContentAudienceFields.svelte";
  import SurveyPreview from "./SurveyPreview.svelte";
  import SurveyResults from "./surveys/SurveyResults.svelte";
  import { currencyDisplay } from "$lib/currency";
  import { sortAdminRows, type AdminSortColumn } from "$lib/admin/tableSort.js";
  import { getAdminApi } from "$lib/admin/context";
  import { unwrap, type GetResponse, type PostPayload } from "$lib/webapp/publicApi";
  import { surveyReward } from "$lib/webapp/userSurvey";
  type Item = Extract<GetResponse<"/api/admin/surveys">, { ok: true }>["surveys"][number];
  type Body = PostPayload<"/api/admin/surveys">;
  type Appearance = {
    tone: "info" | "success" | "warning" | "danger";
    color: string;
    icon: string;
    customEmojiId: string;
  };
  const appearanceDefaults: Appearance = { tone: "info", color: "", icon: "", customEmojiId: "" };
  const newQuestion = () => ({ id: crypto.randomUUID(), question: "", options: ["", ""] });
  let {
    at,
    t,
    currentLang = "en",
  }: { at: TranslateFn; t: TranslateFn; currentLang?: string } = $props();
  const api = getAdminApi();
  let surveys = $state<Item[]>([]),
    ready = $state(false),
    more = $state(false),
    loadingPage = $state(false),
    busy = $state(false),
    listError = $state(""),
    error = $state("");
  let composing = $state(false),
    format = $state<"quick" | "series">("quick"),
    title = $state(""),
    draftKey = "";
  let questions = $state<ReturnType<typeof newQuestion>[]>([]),
    appearance = $state<Appearance>({ ...appearanceDefaults });
  let mode = $state<"none" | "instant" | "promo">("none"),
    days = $state(0),
    regular = $state(0),
    premium = $state(0);
  let editing = $state<Item | null>(null);
  let hideAnsweredBanner = $state(true);
  let closing = $state<Item | null>(null);
  let visibility = $state<"all" | "selected" | "invited">("invited");
  let targets = $state<string[]>([]);
  const audienceOnly = $derived(editing !== null && !editing.editable);
  const audienceTargets = $derived(
    visibility === "invited" ? null : visibility === "all" ? [] : targets
  );
  let preview = $state<{
    title: string;
    questions: { question: string; options: string[] }[];
    appearance: Appearance;
    reward: string;
  } | null>(null);
  let balanceEnabled = $state(false),
    currency = $state(""),
    scale = $state(2),
    amount = $state(0);
  const resultsItem = $derived(editing && (surveys.find((s) => s.id === editing?.id) ?? editing));
  const included = $derived(format === "quick" ? questions.slice(0, 1) : questions);
  const amountMinor = $derived(
    mode === "instant" && balanceEnabled ? Math.round((amount || 0) * 10 ** scale) : 0
  );
  const draftBenefit = $derived(benefit(mode, days, regular, premium, amountMinor, currency));
  const tableLayout = {
    columnWidths: [
      "var(--survey-title-width, 34%)",
      "16%",
      "var(--survey-responses-width, 16%)",
      "var(--survey-reward-width, 14%)",
      "var(--survey-actions-width, 20%)",
    ],
    minWidth: "0",
  };
  // Without a choice the list keeps the server order: newest first, older pages appended.
  let sort = $state("");
  const STATUS_RANK = { active: 0, draft: 1, closed: 2 };
  const sortColumns = [
    { asc: "title_asc", desc: "title_desc", defaultDirection: "asc", value: (s) => s.question },
    {
      asc: "status_asc",
      desc: "status_desc",
      defaultDirection: "asc",
      value: (s) => STATUS_RANK[s.editable ? "draft" : s.closed ? "closed" : "active"],
    },
    {
      asc: "responses_asc",
      desc: "responses_desc",
      defaultDirection: "desc",
      value: (s) => (s.editable || !s.sent ? null : votes(s) / s.sent),
    },
  ] satisfies AdminSortColumn<Item>[];
  const rows = $derived(sortAdminRows(surveys, sort, sortColumns));
  const headers = $derived([
    at("survey_col_title"),
    at("status"),
    at("survey_col_responses"),
    at("survey_col_reward"),
    at("actions"),
  ]);
  function benefit(
    rewardMode: string,
    dayCount: number,
    regularGb: number,
    premiumGb: number,
    minor: number,
    code: string
  ) {
    if (rewardMode === "none") return "";
    return [
      dayCount && at("survey_days") + ": " + dayCount,
      regularGb && at("reward_regular_gb") + ": " + regularGb,
      premiumGb && at("reward_premium_gb") + ": " + premiumGb,
      minor && currencyDisplay(code).minor(minor),
    ]
      .filter(Boolean)
      .join(" · ");
  }
  function itemBenefit(item: Item) {
    return benefit(
      item.mode,
      item.days,
      item.regular_gb,
      item.premium_gb,
      item.amount_minor ?? 0,
      item.currency ?? ""
    );
  }
  function votes(item: Item) {
    return item.answers.reduce((a, b) => a + b, 0);
  }
  function resultsLabel(item: Item) {
    return item.sent === null
      ? at("survey_answers_count", { count: votes(item) })
      : at("survey_participation", { votes: votes(item), audience: item.sent });
  }
  function statusBadge(item: Item): { label: string; variant: AdminBadgeVariant } {
    if (item.editable) return { label: at("survey_status_draft"), variant: "muted" };
    if (item.closed) return { label: at("survey_status_closed"), variant: "muted" };
    return { label: at("survey_status_active"), variant: "success" };
  }
  const valid = $derived(
    (visibility !== "selected" || targets.length > 0) &&
      (audienceOnly ||
        ((format === "quick" || (title.trim() && included.length >= 2)) &&
          included.length &&
          included.every(
            (q) =>
              q.question.trim() &&
              q.options.every((s) => s.trim()) &&
              new Set(q.options.map((s) => s.trim().toLowerCase())).size === q.options.length
          ) &&
          (mode === "none" || days > 0 || regular > 0 || premium > 0 || amountMinor > 0)))
  );
  let editorHeading = $state<HTMLHeadingElement>();
  let editorResults = $state<HTMLElement>();
  $effect(() => {
    if (!composing) return registerSectionCreate("surveys", at("survey_new"), () => begin());
  });

  function closeComposer() {
    composing = false;
    error = "";
    void tick().then(() => {
      document.querySelector<HTMLButtonElement>('[data-admin-action="create-surveys"]')?.focus();
    });
  }

  function begin(item?: Item, copy = false, focus: "settings" | "results" = "settings") {
    format = "quick";
    title = "";
    questions = [newQuestion()];
    appearance = { ...appearanceDefaults };
    draftKey = crypto.randomUUID();
    mode = "none";
    days = regular = premium = 0;
    error = "";
    editing = item && !copy ? item : null;
    hideAnsweredBanner = item?.hide_answered_banner ?? true;
    targets = copy ? [] : [...(item?.audience_targets ?? [])];
    visibility =
      copy || item?.audience_targets == null ? "invited" : targets.length ? "selected" : "all";
    amount = 0;
    if (item) {
      format = item.questions.length > 1 ? "series" : "quick";
      title = item.question;
      questions = item.questions.map((q) => ({
        ...newQuestion(),
        question: q.question,
        options: [...q.options],
      }));
      appearance = { ...appearanceDefaults, ...item.appearance };
      mode = item.mode === "promo" ? "promo" : item.mode === "instant" ? "instant" : "none";
      days = item.days;
      regular = item.regular_gb;
      premium = item.premium_gb;
      if (item.amount_minor && item.currency === currency && balanceEnabled)
        amount = item.amount_minor / 10 ** scale;
      else if (item.amount_minor && !audienceOnly) error = at("survey_balance_reconfigure");
    }
    composing = true;
    void tick().then(() => {
      if (focus === "results") {
        editorResults?.scrollIntoView({ block: "start" });
        editorResults?.focus({ preventScroll: true });
      } else editorHeading?.focus();
    });
  }
  function showPreview(item?: Item) {
    preview = item
      ? {
          title: item.question,
          questions: item.questions,
          appearance: { ...appearanceDefaults, ...item.appearance },
          reward: surveyReward(item, t, currentLang),
        }
      : {
          title: (format === "series" ? title : included[0]?.question) || at("survey_question"),
          questions: included,
          appearance: { ...appearance },
          reward: surveyReward(
            {
              mode,
              days,
              regular_gb: regular,
              premium_gb: premium,
              amount_minor: amountMinor,
              currency,
            },
            t,
            currentLang
          ),
        };
  }
  function chooseFormat(value: string) {
    format = value === "series" ? "series" : "quick";
    if (format === "series" && questions.length === 1) questions.push(newQuestion());
  }
  let catalogRequest = 0;
  async function refresh(append = false) {
    if (append && loadingPage) return;
    const request = ++catalogRequest;
    loadingPage = true;
    try {
      const id = append ? surveys.at(-1)?.id : null;
      const catalog = unwrap(await api(id ? `/admin/surveys?before_id=${id}` : "/admin/surveys"));
      const page = catalog.surveys;
      if (request !== catalogRequest) return;
      balanceEnabled = catalog.balance_enabled;
      currency = catalog.currency;
      scale = catalog.currency_scale;
      surveys = append ? [...surveys, ...page] : page;
      more = page.length === 100;
      ready = true;
      listError = "";
    } catch {
      if (request === catalogRequest) listError = at("survey_error");
    } finally {
      if (request === catalogRequest) loadingPage = false;
    }
  }
  onMount(() => {
    void refresh();
  });
  async function publish() {
    if (!valid || busy) return;
    busy = true;
    error = "";
    try {
      if (editing && audienceOnly) {
        unwrap(
          await api("/admin/surveys/audience", {
            method: "POST",
            body: JSON.stringify({
              survey_id: editing.id,
              revision: editing.revision,
              audience_targets: audienceTargets,
              hide_answered_banner: hideAnsweredBanner,
            }),
          })
        );
      } else {
        const entries = included.map((q) => ({
          question: q.question.trim(),
          options: q.options.map((s) => s.trim()),
        }));
        const payload = {
          request_key: draftKey,
          question: format === "series" ? title.trim() : entries[0].question,
          options: entries[0].options,
          questions: entries,
          appearance: { ...appearance },
          audience_targets: audienceTargets,
          hide_answered_banner: hideAnsweredBanner,
          amount_minor: amountMinor,
          currency: amountMinor ? currency : "",
          mode,
          days: mode === "none" ? 0 : days,
          regular_gb: mode === "none" ? 0 : regular,
          premium_gb: mode === "none" ? 0 : premium,
        } satisfies Body;
        if (editing) {
          unwrap(
            await api("/admin/surveys/edit", {
              method: "POST",
              body: JSON.stringify({
                ...payload,
                survey_id: editing.id,
                revision: editing.revision,
              }),
            })
          );
        } else {
          unwrap(await api("/admin/surveys", { method: "POST", body: JSON.stringify(payload) }));
        }
      }
      await refresh();
      closeComposer();
    } catch (failure) {
      const code =
        failure && typeof failure === "object" && "error" in failure ? String(failure.error) : "";
      if (code === "survey_in_use" || code === "survey_changed") await refresh();
      if (code === "invalid_audience") error = at("broadcast_target_unavailable");
      else if (code === "survey_in_use" || code === "survey_changed")
        error = at("survey_edit_conflict");
      else error = at("survey_error");
    } finally {
      busy = false;
    }
  }
  async function closeSurvey(id: number) {
    if (busy) return;
    busy = true;
    error = "";
    try {
      unwrap(
        await api("/admin/surveys/close", {
          method: "POST",
          body: JSON.stringify({ survey_id: id }),
        })
      );
      closing = null;
      surveys = surveys.map((item) =>
        item.id === id ? { ...item, closed: true, editable: false } : item
      );
      if (editing?.id === id) editing = { ...editing, closed: true, editable: false };
      await refresh();
    } catch {
      error = at("survey_error");
    } finally {
      busy = false;
    }
  }

  function confirmClose(item: Item) {
    error = "";
    closing = item;
  }
</script>

{#if preview}<SurveyPreview {at} {...preview} onclose={() => (preview = null)} />{/if}
{#if closing}
  {#snippet confirmActions()}
    <div class="survey-actions">
      <AdminButton disabled={busy} onclick={() => (closing = null)}>{at("cancel")}</AdminButton>
      <AdminButton
        variant="dangerSoft"
        disabled={busy}
        onclick={() => closing && closeSurvey(closing.id)}>{at("survey_close")}</AdminButton
      >
    </div>
  {/snippet}
  <Dialog
    open
    portal
    class="admin-dialog"
    title={at("survey_close_confirm")}
    description={at("survey_close_description", { name: closing.question })}
    closeLabel={at("close")}
    onclose={() => {
      if (!busy) closing = null;
    }}
    footer={confirmActions}
  >
    {#if error}<p class="survey-error" role="alert">{error}</p>{/if}
  </Dialog>
{/if}
{#if composing}
  <form
    class="survey-editor"
    aria-labelledby="survey-editor-title"
    onsubmit={(e) => {
      e.preventDefault();
      void publish();
    }}
  >
    <header class="survey-editor-header">
      <AdminButton
        type="button"
        variant="icon"
        size="icon"
        aria-label={at("survey_back")}
        title={at("survey_back")}
        onclick={closeComposer}><ArrowLeft size={18} /></AdminButton
      >
      <div class="survey-editor-heading">
        <h2 id="survey-editor-title" bind:this={editorHeading} tabindex="-1">
          {at(audienceOnly ? "survey_settings" : editing ? "survey_edit" : "survey_new")}
        </h2>
        {#if editing}<p>{editing.question}</p>{/if}
      </div>
      <div class="survey-actions">
        {#if !audienceOnly}<AdminButton type="button" variant="ghost" onclick={() => showPreview()}
            ><Eye size={15} />{at("survey_preview")}</AdminButton
          >{/if}
        <AdminButton type="submit" variant="primary" disabled={busy || !valid}
          >{at("survey_save")}</AdminButton
        >
      </div>
    </header>
    {#if error}<p class="survey-error" role="alert">{error}</p>{/if}
    {#snippet audience()}
      <Card.Root>
        <Card.Header class="admin-cn-card-header--lead">
          <Card.Title class="admin-cn-card-title--section"
            >{at("broadcast_label_audience")}</Card.Title
          >
        </Card.Header>
        <Card.Content>
          <ContentAudienceFields
            {at}
            mode={visibility}
            {targets}
            columns={audienceOnly ? 2 : 1}
            allowInvitation
            disabled={busy}
            onmodechange={(value) => (visibility = value)}
            ontargetschange={(value) => (targets = value)}
          />
        </Card.Content>
      </Card.Root>
    {/snippet}
    {#snippet hideBannerSetting()}
      <div class="survey-banner-setting">
        <div>
          <strong id="survey-hide-banner-label">{at("survey_hide_answered_banner")}</strong>
          <p id="survey-hide-banner-hint">{at("survey_hide_answered_banner_hint")}</p>
        </div>
        <Switch.Root
          type="button"
          class="admin-switch-root"
          aria-labelledby="survey-hide-banner-label"
          aria-describedby="survey-hide-banner-hint"
          bind:checked={hideAnsweredBanner}
          disabled={busy}
        >
          <Switch.Thumb class="admin-switch-thumb" />
        </Switch.Root>
      </div>
    {/snippet}
    {#if audienceOnly}
      <div class="survey-settings">
        {@render audience()}
        <Card.Root>
          <Card.Header class="admin-cn-card-header--lead">
            <Card.Title class="admin-cn-card-title--section">{at("survey_banner")}</Card.Title>
          </Card.Header>
          <Card.Content>{@render hideBannerSetting()}</Card.Content>
        </Card.Root>
      </div>
    {:else}
      <div class="survey-editor-layout">
        <Card.Root>
          <Card.Header class="admin-cn-card-header--lead">
            <Card.Title class="admin-cn-card-title--section">{at("survey_questions")}</Card.Title>
          </Card.Header>
          <Card.Content class="survey-card-body">
            <AdminFormGrid columns={2}>
              <AdminField label={at("survey_format")}
                ><AdminSelect
                  value={format}
                  ariaLabel={at("survey_format")}
                  items={[
                    { value: "quick", label: at("survey_format_quick") },
                    { value: "series", label: at("survey_format_series") },
                  ]}
                  onValueChange={chooseFormat}
                /></AdminField
              >
              {#if format === "series"}<AdminField label={at("survey_title")}
                  ><Input maxlength={400} bind:value={title} required /></AdminField
                >{/if}
            </AdminFormGrid>
            {#each included as q, i (q.id)}
              <section
                class="survey-question"
                aria-label={at("survey_question_number", { n: i + 1 })}
              >
                <div class="survey-field-with-action">
                  <AdminField
                    label={format === "series"
                      ? at("survey_question_number", { n: i + 1 })
                      : at("survey_question")}
                  >
                    <Input maxlength={400} bind:value={q.question} required />
                  </AdminField>
                  {#if format === "series" && questions.length > 2}
                    <AdminButton
                      type="button"
                      variant="icon"
                      size="icon"
                      aria-label={at("survey_remove_question")}
                      title={at("survey_remove_question")}
                      onclick={() => questions.splice(i, 1)}><Trash2 size={16} /></AdminButton
                    >
                  {/if}
                </div>
                <AdminFormGrid columns={2} minWidth="0px">
                  {#each q.options as _, j (j)}
                    <div class="survey-field-with-action">
                      <AdminField label={at("survey_option", { n: j + 1 })}
                        ><Input maxlength={64} bind:value={q.options[j]} required /></AdminField
                      >
                      {#if q.options.length > 2}<AdminButton
                          type="button"
                          variant="icon"
                          size="icon"
                          aria-label={at("survey_remove_n", { n: j + 1 })}
                          onclick={() => q.options.splice(j, 1)}><Trash2 size={16} /></AdminButton
                        >{/if}
                    </div>
                  {/each}
                </AdminFormGrid>
                {#if q.options.length < 4}<div>
                    <AdminButton type="button" size="sm" onclick={() => q.options.push("")}
                      ><Plus size={15} />{at("survey_add_option")}</AdminButton
                    >
                  </div>{/if}
              </section>
            {/each}
            {#if format === "series" && questions.length < 20}<div>
                <AdminButton type="button" onclick={() => questions.push(newQuestion())}
                  ><Plus size={16} />{at("survey_add_question")}</AdminButton
                >
              </div>{/if}
          </Card.Content>
        </Card.Root>
        <div class="survey-settings">
          {@render audience()}
          <Card.Root>
            <Card.Header class="admin-cn-card-header--lead">
              <Card.Title class="admin-cn-card-title--section">{at("survey_reward")}</Card.Title>
            </Card.Header>
            <Card.Content class="survey-card-body">
              <AdminFormGrid columns={1}>
                <AdminField label={at("survey_reward_mode")}
                  ><AdminSelect
                    ariaLabel={at("survey_reward_mode")}
                    value={mode}
                    items={[
                      { value: "none", label: at("survey_mode_none") },
                      { value: "instant", label: at("survey_mode_instant") },
                      { value: "promo", label: at("survey_mode_promo") },
                    ]}
                    onValueChange={(v) =>
                      (mode = v === "promo" ? "promo" : v === "instant" ? "instant" : "none")}
                  /></AdminField
                >
              </AdminFormGrid>
              {#if mode !== "none"}<AdminFormGrid columns={2} minWidth="0px">
                  <AdminField label={at("survey_days")}
                    ><Input type="number" min="0" max="36500" bind:value={days} /></AdminField
                  >
                  <AdminField label={at("reward_regular_gb")}
                    ><Input
                      type="number"
                      min="0"
                      max="1000000"
                      step="0.001"
                      bind:value={regular}
                    /></AdminField
                  >
                  <AdminField label={at("reward_premium_gb")}
                    ><Input
                      type="number"
                      min="0"
                      max="1000000"
                      step="0.001"
                      bind:value={premium}
                    /></AdminField
                  >
                  {#if mode === "instant" && balanceEnabled}<AdminField
                      label={at("survey_balance", { currency })}
                    >
                      <Input
                        type="number"
                        min="0"
                        max={10 ** (15 - scale)}
                        step={10 ** -scale}
                        bind:value={amount}
                      />
                    </AdminField>{/if}
                </AdminFormGrid>
                <div class="survey-reward-summary">
                  <AdminBadge variant={draftBenefit ? "success" : "muted"}>
                    {draftBenefit
                      ? at("survey_reward_after_final_answer")
                      : at("survey_reward_add_terms")}
                  </AdminBadge>
                  {#if draftBenefit}<strong>{draftBenefit}</strong>{/if}
                </div>
              {/if}
            </Card.Content>
          </Card.Root>
          <Card.Root>
            <Card.Header class="admin-cn-card-header--lead">
              <Card.Title class="admin-cn-card-title--section">{at("survey_banner")}</Card.Title>
            </Card.Header>
            <Card.Content class="survey-card-body">
              <BannerAppearanceFields {at} {...appearance} onchange={(v) => (appearance = v)} />
              {@render hideBannerSetting()}
            </Card.Content>
          </Card.Root>
        </div>
      </div>
    {/if}
    {#if resultsItem}
      <section
        class="survey-editor-results"
        aria-label={at("survey_results")}
        tabindex="-1"
        bind:this={editorResults}
      >
        <SurveyResults
          {at}
          questions={resultsItem.questions}
          results={resultsItem.results ?? []}
          votes={votes(resultsItem)}
          sent={resultsItem.sent}
          closed={resultsItem.closed}
          {busy}
          onclosesurvey={() => resultsItem && confirmClose(resultsItem)}
        />
      </section>
    {/if}
  </form>
{:else}
  <div class="survey-catalog">
    {#if error}<p class="survey-error" role="alert">{error}</p>{/if}
    {#if listError && !ready}
      <AdminEmptyState tone="card" role="alert">
        <span>{listError}</span>
        <AdminButton size="sm" onclick={() => refresh()}>{at("retry")}</AdminButton>
      </AdminEmptyState>
    {:else if !ready}
      <AdminTableSkeleton
        {headers}
        rows={4}
        rowHeight={64}
        actionColumn
        layout="fixed"
        {...tableLayout}
      />
    {:else if !surveys.length}
      <AdminEmptyState tone="card" title={at("survey_empty")} description={at("survey_empty_hint")}>
        {#snippet actions()}
          <AdminButton size="sm" variant="primary" onclick={() => begin()}
            ><Plus size={14} />{at("survey_new")}</AdminButton
          >
        {/snippet}
      </AdminEmptyState>
    {:else}
      <Card.Root>
        <Card.Header class="admin-cn-card-header--lead">
          <Card.Title class="admin-cn-card-title--section">{at("survey_library")}</Card.Title>
          <Card.Action><AdminBadge>{surveys.length}</AdminBadge></Card.Action>
        </Card.Header>
        <Card.Content class="admin-cn-card-content--flush">
          <AdminTable aria-label={at("survey_library")} layout="fixed" {...tableLayout}>
            <thead>
              <tr>
                {#each sortColumns as column, index (column.asc)}
                  <AdminSortableHeader
                    label={headers[index]}
                    {column}
                    currentSort={sort}
                    {at}
                    onSort={(next) => (sort = next)}
                  />
                {/each}
                <th scope="col">{headers[3]}</th>
                <th scope="col">{headers[4]}</th>
              </tr>
            </thead>
            <tbody>
              {#each rows as s (s.id)}
                {@const badge = statusBadge(s)}
                {@const reward = itemBenefit(s)}
                <tr>
                  <td class="admin-cell-primary" data-label={headers[0]}>
                    <div class="survey-identity">
                      <strong>{s.question}</strong>
                      <small
                        >{at(
                          s.questions.length > 1 ? "survey_format_series" : "survey_format_quick"
                        )}{s.questions.length > 1
                          ? " · " + at("survey_questions_count", { count: s.questions.length })
                          : ""}</small
                      >
                      <small
                        >{at(
                          s.audience_targets === null
                            ? "survey_audience_recipients"
                            : s.audience_targets.length
                              ? "content_audience_selected"
                              : "content_audience_all"
                        )}</small
                      >
                    </div>
                  </td>
                  <td data-label={headers[1]}>
                    <AdminBadge variant={badge.variant} wrap>{badge.label}</AdminBadge>
                  </td>
                  <td class="survey-number" data-label={headers[2]}>
                    {#if s.editable}
                      <span class="admin-muted">{at("survey_not_sent")}</span>
                    {:else}
                      <AdminButton
                        type="button"
                        size="sm"
                        variant="ghost"
                        class="survey-results-link"
                        aria-label={`${at("survey_results")} · ${resultsLabel(s)}`}
                        title={resultsLabel(s)}
                        onclick={() => begin(s, false, "results")}
                      >
                        <span class="survey-result-count">{votes(s)}/{s.sent ?? "—"}</span>
                      </AdminButton>
                    {/if}
                  </td>
                  <td class="admin-cell-wrap" data-label={headers[3]}>
                    {#if reward}
                      <div class="survey-identity">
                        <span>{at(`survey_mode_${s.mode}`, {}, s.mode)}</span>
                        <small>{reward}</small>
                      </div>
                    {:else}
                      <span class="admin-muted">—</span>
                    {/if}
                  </td>
                  <td class="admin-cell-actions" data-label={headers[4]}>
                    <div class="survey-row-actions">
                      <AdminButton
                        size="icon"
                        variant="ghost"
                        aria-label={at("survey_preview_named", { name: s.question })}
                        onclick={() => showPreview(s)}><Eye size={15} /></AdminButton
                      >
                      {#if s.editable}<AdminButton
                          size="icon"
                          variant="ghost"
                          aria-label={at("survey_edit_named", { name: s.question })}
                          onclick={() => begin(s)}><Pencil size={15} /></AdminButton
                        >
                      {:else}
                        <AdminButton
                          size="icon"
                          variant="ghost"
                          aria-label={at("survey_settings_named", { name: s.question })}
                          onclick={() => begin(s)}><Pencil size={15} /></AdminButton
                        >
                        <AdminButton
                          size="icon"
                          variant="ghost"
                          aria-label={at("survey_copy_named", { name: s.question })}
                          onclick={() => begin(s, true)}><Copy size={15} /></AdminButton
                        >{/if}
                    </div>
                  </td>
                </tr>
              {/each}
            </tbody>
          </AdminTable>
          {#if more}<div class="survey-more">
              <AdminButton type="button" disabled={loadingPage} onclick={() => refresh(true)}
                >{at("survey_load_more")}</AdminButton
              >
            </div>{/if}
        </Card.Content>
      </Card.Root>
    {/if}
  </div>
{/if}

<style>
  .survey-banner-setting {
    display: flex;
    align-items: start;
    justify-content: space-between;
    gap: 12px;
    font-size: 13px;
  }
  .survey-banner-setting p {
    margin: 4px 0 0;
    color: var(--admin-muted);
  }
  .survey-banner-setting :global([role="switch"]) {
    flex-shrink: 0;
  }
  .survey-reward-summary {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px 12px;
    overflow-wrap: anywhere;
  }
  .survey-catalog,
  .survey-editor,
  .survey-editor-layout,
  .survey-settings {
    display: grid;
    gap: 16px;
    min-width: 0;
  }
  .survey-editor-layout {
    align-items: start;
  }
  .survey-editor-header {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .survey-editor-header h2 {
    flex: 1;
    min-width: 0;
    margin: 0;
    font-size: 20px;
    overflow-wrap: anywhere;
  }
  .survey-editor-header h2:focus {
    outline: none;
  }
  .survey-editor-heading {
    min-width: 0;
  }
  .survey-editor-heading p {
    margin: 4px 0 0;
    color: var(--admin-muted);
    overflow-wrap: anywhere;
  }
  .survey-editor-results {
    min-width: 0;
    scroll-margin-block-start: 16px;
  }
  .survey-row-actions {
    display: flex;
    align-items: center;
    justify-content: flex-start;
    gap: 6px;
  }
  .survey-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    justify-content: flex-end;
  }
  .survey-editor :global(.survey-card-body) {
    display: grid;
    gap: 16px;
    min-width: 0;
  }
  .survey-question {
    display: grid;
    gap: 12px;
    min-width: 0;
    padding-top: 16px;
    border-top: 1px solid var(--admin-border);
  }
  .survey-field-with-action {
    display: flex;
    align-items: end;
    gap: 8px;
    min-width: 0;
  }
  .survey-field-with-action > :global(.admin-field) {
    flex: 1;
    min-width: 0;
  }
  .survey-identity {
    display: grid;
    gap: 3px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .survey-identity strong {
    font-weight: 650;
  }
  .survey-identity small {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .survey-number {
    font-variant-numeric: tabular-nums;
  }
  .survey-number :global(.survey-results-link) {
    text-align: start;
    color: var(--accent);
    max-width: 100%;
    padding-inline: 8px;
  }
  .survey-result-count {
    display: block;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .survey-more {
    display: flex;
    justify-content: center;
    padding-top: 12px;
  }
  .survey-error {
    margin: 0;
    color: var(--danger);
  }
  @media (min-width: 1200px) {
    .survey-editor-layout {
      grid-template-columns: minmax(0, 1fr) minmax(416px, 0.6fr);
    }
  }
  @media (721px <= width < 1280px) {
    .survey-catalog {
      --survey-title-width: 29%;
      --survey-responses-width: 14%;
      --survey-reward-width: 18%;
      --survey-actions-width: 23%;
    }
  }
  @media (max-width: 720px) {
    .survey-editor-header {
      flex-wrap: wrap;
    }
    .survey-actions {
      width: 100%;
    }
    .survey-actions :global(.admin-btn) {
      flex: 1 1 0;
      white-space: normal;
    }
  }
</style>
