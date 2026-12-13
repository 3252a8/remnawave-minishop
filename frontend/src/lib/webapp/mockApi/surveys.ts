import { DEV_MOCK } from "../previewMock.js";
import { currentDemoBalance, creditDemoBalance } from "./balance";
import { demoDismissedHomeBanners } from "./homeBanners";
type Question = { question: string; options: string[] };
type Survey = {
  id: number;
  question: string;
  options: string[];
  questions: Question[];
  appearance: { tone: string; color: string; icon: string; customEmojiId: string };
  amount_minor?: number;
  currency?: string;
  version?: number;
  attached?: boolean;
  mode: string;
  days: number;
  regular_gb: number;
  premium_gb: number;
  closed: boolean;
  hide_answered_banner?: boolean;
  choice: number | null;
  promo_code: string | null;
  progress: number[];
  sent: number;
  answers: number[];
  results: number[][];
  targets: string[];
  audience_targets?: string[] | null;
  request_key?: string;
  enrolled: boolean;
};
const STORE = "minishop-demo-surveys-v2";
const first = {
  question: "Как удобнее узнавать об обновлениях?",
  options: ["В Telegram", "В мини-приложении", "По электронной почте"],
};
const second = [
  {
    question: "На каком устройстве вы чаще подключаетесь?",
    options: ["Телефон", "Компьютер", "Телевизор"],
  },
  {
    question: "Что стоит улучшить в первую очередь?",
    options: ["Установку", "Выбор сервера", "Поддержку"],
  },
];
const appearance = { tone: "info", color: "", icon: "", customEmojiId: "" };
const samples: Survey[] = [
  {
    id: 1,
    ...first,
    questions: [first],
    appearance: { ...appearance, icon: "💬" },
    mode: "instant",
    days: 3,
    regular_gb: 0,
    premium_gb: 0,
    closed: false,
    choice: null,
    promo_code: null,
    progress: [],
    sent: 120,
    answers: [32, 24, 8],
    results: [[32, 24, 8]],
    targets: ["all"],
    enrolled: false,
  },
  {
    id: 2,
    question: "Ваш опыт использования сервиса",
    options: second[0].options,
    questions: second,
    appearance: { ...appearance, tone: "success", icon: "📝" },
    mode: "promo",
    days: 7,
    regular_gb: 0,
    premium_gb: 0,
    closed: false,
    choice: null,
    promo_code: null,
    progress: [],
    sent: 75,
    answers: [12, 8, 3],
    results: [
      [15, 10, 4],
      [8, 10, 5],
    ],
    targets: ["all"],
    enrolled: false,
  },
];
let cached: Survey[] | null = null;
function rows() {
  if (cached) return cached;
  try {
    const json = sessionStorage.getItem(STORE);
    if (json) cached = JSON.parse(json) as Survey[];
  } catch {
    /* In-memory demo still works. */
  }
  return (cached ??= structuredClone(samples));
}
function save() {
  try {
    sessionStorage.setItem(STORE, JSON.stringify(rows()));
  } catch {
    /* Storage is optional. */
  }
}
function available(s: Survey) {
  return (
    s.enrolled ||
    (s.audience_targets
      ? s.audience_targets.length === 0 || s.audience_targets.includes("active")
      : s.id <= 2 && new URLSearchParams(location.search).has("survey_preview"))
  );
}
const appliedRewards = new Set<number>();

export function restoreDemoSurveyBalance() {
  const wallet = currentDemoBalance();
  for (const item of rows()) {
    if (
      item.choice == null ||
      item.mode !== "instant" ||
      !item.amount_minor ||
      item.currency !== wallet.currency ||
      appliedRewards.has(item.id)
    )
      continue;
    creditDemoBalance(item.amount_minor, item.question);
    appliedRewards.add(item.id);
  }
  return appliedRewards.size ? wallet : null;
}

export function attachDemoSurvey(id: number, inAudience: boolean, count: number) {
  const item = rows().find((s) => s.id === id && !s.closed);
  if (!item) throw new Error("Survey unavailable");
  item.attached = true;
  item.enrolled ||= inAudience;
  item.sent = Math.max(item.sent, count);
  save();
}
export function demoSurveyTitle(id: number) {
  return rows().find((s) => s.id === id && !s.closed)?.question ?? "";
}
export function surveyMock(rawPath: string, options: RequestInit): unknown {
  const [path, query] = rawPath.split("?");
  if (path === "/admin/surveys/options")
    return {
      ok: true,
      surveys: rows()
        .filter((s) => !s.closed)
        .map((s) => ({
          id: s.id,
          question: s.question,
          options: s.questions[0].options,
          multiple_questions: s.questions.length > 1,
        })),
    };
  if (
    ![
      "/admin/surveys/edit",
      "/admin/surveys/audience",
      "/admin/surveys",
      "/admin/surveys/close",
      "/surveys",
      "/surveys/vote",
    ].includes(path)
  )
    return undefined;
  const list = rows();
  if (path === "/admin/surveys" && (!options.method || options.method === "GET")) {
    const params = new URLSearchParams(query);
    const status = params.get("status") || "all";
    const catalog = list
      .map((s) => ({
        ...s,
        hide_answered_banner: s.hide_answered_banner ?? false,
        audience_targets: s.audience_targets ?? null,
        sent: s.audience_targets == null ? s.sent : null,
        editable:
          !s.closed &&
          !s.attached &&
          !s.sent &&
          !s.enrolled &&
          s.audience_targets == null &&
          !s.progress.length,
        revision: String(s.version || 1).padStart(64, "0"),
      }))
      .sort((a, b) => b.id - a.id);
    const statusOf = (s: (typeof catalog)[number]) =>
      s.closed ? "closed" : s.editable ? "draft" : "active";
    const count = (value: string) => catalog.filter((s) => statusOf(s) === value).length;
    return {
      ok: true,
      balance_enabled: Boolean(DEV_MOCK.data.settings.user_balance_enabled),
      currency: currentDemoBalance().currency,
      currency_scale: currentDemoBalance().currency_scale,
      status_counts: {
        all: catalog.length,
        active: count("active"),
        draft: count("draft"),
        closed: count("closed"),
      },
      surveys: structuredClone(
        catalog
          .filter((s) => status === "all" || statusOf(s) === status)
          .filter((s) => s.id < (Number(params.get("before_id")) || Infinity))
          .slice(0, 100)
      ),
    };
  }
  if (path === "/surveys") {
    const id = new URLSearchParams(query).get("id");
    const visible = list.filter((s) => available(s) && (!id || s.id === Number(id)));
    if (id && visible[0]?.closed) return { ok: false, error: "survey_closed" };
    const dismissed = demoDismissedHomeBanners();
    return {
      ok: true,
      surveys: structuredClone(
        visible
          .filter(
            (s) =>
              !s.closed &&
              (id ||
                ((s.choice == null || !s.hide_answered_banner) &&
                  (s.appearance.tone === "danger" || !dismissed.includes(`survey:${s.id}`))))
          )
          .map((s) => ({
            ...s,
            hide_answered_banner: s.hide_answered_banner ?? false,
            reward_status: s.choice != null && s.mode === "instant" ? "applied" : null,
          }))
      ),
    };
  }
  const d = JSON.parse(String(options.body || "{}"));
  if (path === "/admin/surveys") {
    let item = list.find((s) => s.request_key === d.request_key);
    if (!item) {
      const qs: Question[] = d.questions?.length
        ? d.questions
        : [{ question: d.question, options: d.options }];
      item = {
        id: Math.max(0, ...list.map((s) => s.id)) + 1,
        question: d.question,
        options: qs[0].options,
        questions: qs,
        appearance: { ...appearance, ...d.appearance },
        mode: d.mode,
        days: d.days,
        amount_minor: d.amount_minor || 0,
        currency: d.currency || "",
        regular_gb: d.regular_gb,
        premium_gb: d.premium_gb,
        closed: false,
        hide_answered_banner: d.hide_answered_banner ?? true,
        choice: null,
        promo_code: null,
        progress: [],
        sent: 0,
        answers: qs[0].options.map(() => 0),
        results: qs.map((q) => q.options.map(() => 0)),
        targets: d.targets ?? [],
        audience_targets: d.audience_targets ?? null,
        request_key: d.request_key,
        enrolled: false,
      };
      list.unshift(item);
      save();
    }
    return { ok: true, survey_id: item.id };
  }
  const item = list.find((s) => s.id === d.survey_id);
  if (!item) throw new Error("Survey unavailable");
  if (path === "/admin/surveys/audience") {
    if (d.revision !== String(item.version || 1).padStart(64, "0"))
      return { ok: false, error: "survey_changed" };
    item.audience_targets = d.audience_targets;
    item.hide_answered_banner = d.hide_answered_banner ?? item.hide_answered_banner;
    item.version = (item.version || 1) + 1;
    save();
    return { ok: true, survey_id: item.id };
  }
  if (path === "/admin/surveys/edit") {
    if (
      item.closed ||
      item.sent ||
      item.attached ||
      item.enrolled ||
      item.audience_targets != null ||
      item.progress.length
    )
      return { ok: false, error: "survey_in_use" };
    if (d.revision !== String(item.version || 1).padStart(64, "0"))
      return { ok: false, error: "survey_changed" };
    const qs: Question[] = d.questions?.length
      ? d.questions
      : [{ question: d.question, options: d.options }];
    Object.assign(item, {
      question: d.question,
      options: qs[0].options,
      questions: qs,
      appearance: { ...appearance, ...d.appearance },
      audience_targets: d.audience_targets ?? null,
      hide_answered_banner: d.hide_answered_banner ?? item.hide_answered_banner,
      mode: d.mode,
      days: d.days,
      regular_gb: d.regular_gb,
      premium_gb: d.premium_gb,
      amount_minor: d.amount_minor || 0,
      currency: d.currency || "",
      answers: qs[0].options.map(() => 0),
      results: qs.map((q) => q.options.map(() => 0)),
      version: (item.version || 1) + 1,
    });
    save();
    return { ok: true, survey_id: item.id };
  }
  if (path === "/admin/surveys/close") {
    item.closed = true;
    save();
    return { ok: true, survey_id: item.id };
  }
  if (!available(item)) throw new Error("Survey unavailable");
  if (item.closed) return { ok: false, error: "survey_closed" };
  const step = Number(d.step ?? 0),
    choice = Number(d.choice);
  if (
    !Number.isInteger(step) ||
    !Number.isInteger(choice) ||
    item.questions[step]?.options[choice] === undefined ||
    step > item.progress.length
  )
    throw new Error("Invalid answer");
  if (step === item.progress.length) {
    if (
      step + 1 === item.questions.length &&
      item.amount_minor &&
      (!DEV_MOCK.data.settings.user_balance_enabled ||
        item.currency !== currentDemoBalance().currency)
    )
      return { ok: false, error: "survey_balance_unavailable" };
    item.progress.push(choice);
    item.results[step][choice]++;
    if (item.progress.length === item.questions.length) {
      item.choice = item.progress[0];
      item.answers[item.choice]++;
      if (item.mode === "instant" && item.amount_minor) restoreDemoSurveyBalance();
      if (item.mode === "promo") item.promo_code = "DEMO-SURVEY-" + item.id;
    }
    save();
  }
  return {
    ok: true,
    choice: item.progress[step],
    progress: [...item.progress],
    completed: item.choice !== null,
    amount_minor: item.choice !== null && item.mode === "instant" ? item.amount_minor : 0,
    currency: item.choice !== null && item.mode === "instant" ? item.currency : "",
    reward_status: item.choice !== null && item.mode === "instant" ? "applied" : null,
    promo_code: item.promo_code,
  };
}
