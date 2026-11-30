<script lang="ts">
  import { onMount, tick } from "svelte";
  import { registerSectionCreate } from "$lib/admin/sectionActions.svelte";
  import {
    AdminButton,
    AdminField,
    AdminFormGrid,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { Input } from "$components/ui/index.js";
  import { Plus, Trash2, ChevronDown, Eye, Copy, Pencil } from "$components/ui/icons.js";
  import BannerAppearanceFields from "$lib/admin/components/BannerAppearanceFields.svelte";
  import SurveyPreview from "./SurveyPreview.svelte";
  import { currencyDisplay } from "$lib/currency";
  import { getAdminApi } from "$lib/admin/context";
  import { unwrap, type GetResponse, type PostPayload } from "$lib/webapp/publicApi";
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
  let { at }: { at: TranslateFn } = $props();
  const api = getAdminApi();
  let surveys = $state<Item[]>([]),
    ready = $state(false),
    more = $state(false),
    loadingPage = $state(false),
    busy = $state(false),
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
  let resultsId = $state<number | null>(null);
  const included = $derived(format === "quick" ? questions.slice(0, 1) : questions);
  const amountMinor = $derived(
    mode === "instant" && balanceEnabled ? Math.round((amount || 0) * 10 ** scale) : 0
  );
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
  const valid = $derived(
    (format === "quick" || (title.trim() && included.length >= 2)) &&
      included.length &&
      included.every(
        (q) =>
          q.question.trim() &&
          q.options.every((s) => s.trim()) &&
          new Set(q.options.map((s) => s.trim().toLowerCase())).size === q.options.length
      ) &&
      (mode === "none" || days > 0 || regular > 0 || premium > 0 || amountMinor > 0)
  );
  let editorHeading = $state<HTMLHeadingElement>();
  $effect(() => {
    if (!composing) return registerSectionCreate("surveys", at("survey_new"), () => begin());
  });

  function closeComposer() {
    composing = false;
    void tick().then(() => {
      document.querySelector<HTMLButtonElement>('[data-admin-action="create-surveys"]')?.focus();
    });
  }

  function begin(item?: Item, copy = false) {
    format = "quick";
    title = "";
    questions = [newQuestion()];
    appearance = { ...appearanceDefaults };
    draftKey = crypto.randomUUID();
    mode = "none";
    days = regular = premium = 0;
    error = "";
    editing = item && !copy ? item : null;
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
      else if (item.amount_minor) error = at("survey_balance_reconfigure");
    }
    composing = true;
    void tick().then(() => editorHeading?.focus());
  }
  function showPreview(item?: Item) {
    preview = item
      ? {
          title: item.question,
          questions: item.questions,
          appearance: { ...appearanceDefaults, ...item.appearance },
          reward: benefit(
            item.mode,
            item.days,
            item.regular_gb,
            item.premium_gb,
            item.amount_minor ?? 0,
            item.currency ?? ""
          ),
        }
      : {
          title: (format === "series" ? title : included[0]?.question) || at("survey_question"),
          questions: included,
          appearance: { ...appearance },
          reward: benefit(mode, days, regular, premium, amountMinor, currency),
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
    } catch {
      if (request === catalogRequest) error = at("survey_error");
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
        targets: [],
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
            body: JSON.stringify({ ...payload, survey_id: editing.id, revision: editing.revision }),
          })
        );
      } else {
        unwrap(await api("/admin/surveys", { method: "POST", body: JSON.stringify(payload) }));
      }
      closeComposer();
      await refresh();
    } catch (failure) {
      const code =
        failure && typeof failure === "object" && "error" in failure ? String(failure.error) : "";
      if (code === "survey_in_use" || code === "survey_changed") await refresh();
      error = at(
        code === "survey_in_use" || code === "survey_changed"
          ? "survey_edit_conflict"
          : "survey_error"
      );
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
      await refresh();
    } catch {
      error = at("survey_error");
    } finally {
      busy = false;
    }
  }
</script>

{#if preview}<SurveyPreview {at} {...preview} onclose={() => (preview = null)} />{/if}
{#if error}<p role="alert">{error}</p>{/if}
{#if composing}
  <form
    class="survey-stack"
    onsubmit={(e) => {
      e.preventDefault();
      void publish();
    }}
  >
    <section class="admin-card">
      <header class="admin-card-head"
        ><h3 bind:this={editorHeading} tabindex="-1"
          >{at(editing ? "survey_edit" : "survey_new")}</h3
        ><AdminButton type="button" variant="ghost" onclick={() => showPreview()}
          ><Eye size={16} />{at("survey_preview")}</AdminButton
        ></header
      >
      <div class="admin-card-body survey-stack">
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
        {#each included as q, i (q.id)}
          <fieldset class="survey-question"
            ><legend>{at("survey_question_number", { n: i + 1 })}</legend>
            <AdminField label={at("survey_question")}
              ><Input maxlength={400} bind:value={q.question} required /></AdminField
            >
            {#each q.options as _, j (j)}
              <div class="option-edit"
                ><AdminField label={at("survey_option", { n: j + 1 })}
                  ><Input maxlength={64} bind:value={q.options[j]} required /></AdminField
                >
                {#if q.options.length > 2}<AdminButton
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={at("survey_remove_n", { n: j + 1 })}
                    onclick={() => q.options.splice(j, 1)}><Trash2 size={16} /></AdminButton
                  >{/if}
              </div>
            {/each}
            <div class="survey-actions"
              >{#if q.options.length < 4}<AdminButton
                  type="button"
                  size="sm"
                  onclick={() => q.options.push("")}
                  ><Plus size={15} />{at("survey_add_option")}</AdminButton
                >{/if}
              {#if format === "series" && questions.length > 2}<AdminButton
                  type="button"
                  size="sm"
                  variant="ghost"
                  onclick={() => questions.splice(i, 1)}>{at("survey_remove_question")}</AdminButton
                >{/if}
            </div>
          </fieldset>
        {/each}
        {#if format === "series" && questions.length < 20}<div
            ><AdminButton type="button" onclick={() => questions.push(newQuestion())}
              ><Plus size={16} />{at("survey_add_question")}</AdminButton
            ></div
          >{/if}
      </div>
    </section>
    <section class="admin-card"
      ><header class="admin-card-head"><h3>{at("survey_banner")}</h3></header>
      <div class="admin-card-body"
        ><BannerAppearanceFields {at} {...appearance} onchange={(v) => (appearance = v)} /></div
      ></section
    >
    <section class="admin-card"
      ><header class="admin-card-head"><h3>{at("survey_reward")}</h3></header><div
        class="admin-card-body survey-stack"
      >
        <AdminSelect
          ariaLabel={at("survey_reward")}
          value={mode}
          items={[
            { value: "none", label: at("survey_mode_none") },
            { value: "instant", label: at("survey_mode_instant") },
            { value: "promo", label: at("survey_mode_promo") },
          ]}
          onValueChange={(v) =>
            (mode = v === "promo" ? "promo" : v === "instant" ? "instant" : "none")}
        />
        {#if mode !== "none"}<AdminFormGrid columns={3}>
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
          </AdminFormGrid>{/if}
      </div></section
    >
    <div class="survey-actions"
      ><AdminButton type="submit" variant="primary" disabled={busy || !valid}
        >{at("survey_save")}</AdminButton
      ><AdminButton type="button" variant="ghost" onclick={closeComposer}
        >{at("cancel")}</AdminButton
      ></div
    >
  </form>
{:else}
  <section class="admin-card">
    <header class="admin-card-head"><h3>{at("survey_library")}</h3></header>
    <div class="admin-card-body survey-stack">
      {#each surveys as s (s.id)}
        <article class="survey-item">
          <div class="survey-row"
            ><div
              ><small
                >{at(
                  s.questions.length > 1 ? "survey_format_series" : "survey_format_quick"
                )}{s.closed ? " · " + at("survey_closed") : ""}</small
              >
              <h4>{s.question}</h4><small
                >{s.editable
                  ? at("survey_draft")
                  : at("survey_participation", {
                      votes: s.answers.reduce((a, b) => a + b, 0),
                      audience: s.sent,
                    })}</small
              ></div
            >
            <div class="survey-actions">
              <AdminButton size="sm" variant="ghost" onclick={() => showPreview(s)}
                ><Eye size={15} />{at("survey_preview")}</AdminButton
              >
              {#if s.editable}<AdminButton size="sm" variant="ghost" onclick={() => begin(s)}
                  ><Pencil size={15} />{at("survey_edit")}</AdminButton
                >
              {:else}<AdminButton size="sm" variant="ghost" onclick={() => begin(s, true)}
                  ><Copy size={15} />{at("survey_copy")}</AdminButton
                >{/if}
              {#if !s.editable}<AdminButton
                  type="button"
                  size="sm"
                  aria-expanded={resultsId === s.id}
                  onclick={() => (resultsId = resultsId === s.id ? null : s.id)}
                  >{at("survey_results")}<ChevronDown size={15} /></AdminButton
                >{/if}</div
            ></div
          >
          {#if resultsId === s.id}<div class="survey-stack survey-details">
              {#each s.questions as q, i (i)}<div
                  ><strong>{q.question}</strong>
                  {#each q.options as opt, j (j)}<div class="result"
                      ><span>{opt}</span><b>{s.results?.[i]?.[j] ?? 0}</b>
                      <progress
                        max={Math.max(1, s.sent)}
                        value={s.results?.[i]?.[j] ?? 0}
                        aria-label={opt}
                      ></progress></div
                    >{/each}</div
                >{/each}
              {#if !s.closed}<div
                  ><AdminButton
                    type="button"
                    variant="ghost"
                    disabled={busy}
                    onclick={() => closeSurvey(s.id)}>{at("survey_close")}</AdminButton
                  ></div
                >{/if}
            </div>{/if}
        </article>
      {:else}{#if ready}<p>{at("survey_empty")}</p>{/if}{/each}
      {#if more}<AdminButton type="button" disabled={loadingPage} onclick={() => refresh(true)}
          >{at("survey_load_more")}</AdminButton
        >{/if}
    </div>
  </section>
{/if}

<style>
  .survey-stack,
  .survey-question {
    display: grid;
    gap: 1rem;
    min-width: 0;
  }
  .survey-actions,
  .survey-row {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    flex-wrap: wrap;
  }
  .survey-row {
    justify-content: space-between;
  }
  .survey-item + .survey-item,
  .survey-details {
    border-top: 1px solid var(--admin-border);
    padding-top: 1rem;
  }
  .survey-details {
    margin-top: 1rem;
  }
  h4 {
    margin: 0.25rem 0;
    font-size: 1rem;
    overflow-wrap: anywhere;
  }
  small {
    color: var(--admin-muted);
  }
  .survey-question {
    margin: 0;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    padding: 1rem;
  }
  legend {
    font-weight: 600;
    padding: 0 0.4rem;
  }
  .option-edit {
    display: flex;
    align-items: end;
    gap: 0.5rem;
  }
  .option-edit > :global(:first-child) {
    flex: 1;
    min-width: 0;
  }
  .result {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 0.2rem 0.75rem;
    margin-top: 0.55rem;
  }
  .result progress {
    grid-column: 1/-1;
    width: 100%;
    height: 0.4rem;
    accent-color: var(--accent);
  }
</style>
