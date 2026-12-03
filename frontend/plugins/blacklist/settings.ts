import { AREAS, EVENTS, getSettings, putSettings, startSourceRefresh } from "./api";
import type { Settings, SettingsData } from "./api";
import {
  button,
  element,
  emptyState,
  errorState,
  errorText,
  icon,
  language,
  root,
  settingError,
  stateMessage,
  translator,
  withIcon,
} from "./ui";
import type { Props, SettingError, Translate, View } from "./ui";

const displayLabels = {
  usersTable: "display_users_table",
  users: "display_users",
  userCard: "display_user_card",
  ticket: "display_ticket",
} as const;

const sourceErrors = [
  "source_too_large",
  "source_invalid_encoding",
  "source_invalid_format",
  "source_redirect_blocked",
  "source_http_error",
  "source_timeout",
  "source_address_blocked",
  "source_unavailable",
] as const;

/** Which control a rejected save points at. */
const errorFields: Partial<Record<SettingError, string>> = {
  invalid_sources: "sources",
  invalid_refresh_hours: "refreshHours",
  invalid_chat_id: "chatId",
  chat_required: "chatId",
  invalid_topic_id: "topicId",
};

interface Draft {
  sources: string;
  refreshHours: string;
  display: Settings["display"];
  chatId: string;
  topicId: string;
  events: Set<Settings["events"][number]>;
}

function draftFrom(settings: Settings): Draft {
  return {
    sources: settings.sources.join("\n"),
    refreshHours: String(settings.refreshHours),
    display: { ...settings.display },
    chatId: settings.chatId ?? "",
    topicId: settings.topicId ?? "",
    events: new Set(settings.events),
  };
}

function payload(draft: Draft): Settings {
  return {
    sources: draft.sources
      .split(/\r?\n/u)
      .map((value) => value.trim())
      .filter(Boolean),
    refreshHours: Number(draft.refreshHours),
    display: draft.display,
    chatId: draft.chatId.trim() || null,
    topicId: draft.topicId.trim() || null,
    events: EVENTS.filter((event) => draft.events.has(event)),
  };
}

function sameSettings(left: Settings, right: Settings): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

function card(title: string, description: string, action?: HTMLElement): HTMLElement {
  const node = element("section", undefined, "admin-card blacklist-card");
  const head = element("div", undefined, "admin-card-head");
  const text = element("div", undefined, "blacklist-card-title");
  text.append(element("h3", title), element("small", description));
  head.append(text);
  if (action) head.append(action);
  node.append(head);
  return node;
}

function field(label: string, control: HTMLElement, hint?: string): HTMLLabelElement {
  const node = element("label", undefined, "blacklist-field");
  node.append(element("span", label, "blacklist-field-label"), control);
  if (hint) node.append(element("small", hint, "blacklist-field-hint"));
  return node;
}

function input(name: string, value: string, onInput: (value: string) => void): HTMLInputElement {
  // Host `Input controlSize="md"`: 36px fields, 44px on phones.
  const control = element("input", undefined, "input ui-control ui-control-md");
  control.dataset.controlSize = "md";
  control.name = name;
  control.value = value;
  control.addEventListener("input", () => onInput(control.value));
  return control;
}

/** Host `Switch` look (`.admin-switch-root` is styled by the admin stylesheet). */
function switchControl(id: string, checked: boolean, change: (value: boolean) => void) {
  const control = element("button", undefined, "admin-switch-root");
  const thumb = element("span", undefined, "admin-switch-thumb");
  control.type = "button";
  control.id = id;
  control.name = id;
  control.setAttribute("role", "switch");
  control.append(thumb);
  let value = checked;
  const sync = () => {
    const state = value ? "checked" : "unchecked";
    control.dataset.state = state;
    thumb.dataset.state = state;
    control.setAttribute("aria-checked", String(value));
  };
  control.addEventListener("click", () => {
    value = !value;
    sync();
    change(value);
  });
  sync();
  return control;
}

/** Host `Checkbox` look (`.ui-checkbox` is styled by the admin stylesheet). */
function checkbox(name: string): {
  control: HTMLButtonElement;
  set: (state: boolean | "mixed") => void;
} {
  const control = element("button", undefined, "ui-checkbox");
  control.type = "button";
  control.name = name;
  control.setAttribute("role", "checkbox");
  const set = (state: boolean | "mixed") => {
    control.dataset.state = state === "mixed" ? "indeterminate" : state ? "checked" : "unchecked";
    control.setAttribute("aria-checked", String(state));
    control.replaceChildren();
    if (state === "mixed") control.append(icon("minus", 13, 3));
    else if (state) control.append(icon("check", 13, 3));
  };
  return { control, set };
}

function checkLabel(text: string, control: HTMLElement): HTMLLabelElement {
  const label = element("label", undefined, "blacklist-check");
  label.append(control, element("span", text));
  return label;
}

export class SettingsView implements View {
  private readonly node: HTMLElement;
  private readonly sourceSection = element("div", undefined, "blacklist-sources");
  private readonly controller = new AbortController();
  private data: SettingsData | null = null;
  private draft: Draft | null = null;
  private operation: "load" | "refresh" | "save" | null = null;
  private feedback: { operation: "load" | "refresh" | "save"; error: unknown } | null = null;
  private refreshTimer: ReturnType<typeof setTimeout> | null = null;
  private refreshRead: AbortController | null = null;
  private refreshFeedback: { error: unknown } | null = null;
  private refreshFinished = false;
  private saved = false;
  private saveBar: HTMLElement | null = null;

  constructor(
    target: HTMLElement,
    private props: Props
  ) {
    this.node = root(target);
    this.node.classList.add("blacklist-settings");
    void this.load();
  }

  update(props: Props): void {
    const changed = language(props) !== language(this.props);
    this.props = props;
    if (changed) this.render();
  }

  destroy(): void {
    this.controller.abort();
    this.stopPolling();
    this.node.remove();
  }

  private async load(): Promise<void> {
    await this.run("load", async () => {
      const data = await getSettings(this.controller.signal);
      this.draft = draftFrom(data.settings);
      this.data = data;
    });
  }

  private async refreshSources(): Promise<void> {
    await this.run("refresh", async () => {
      const data = await startSourceRefresh(this.controller.signal);
      this.data = data;
      this.finishRefresh(data.refreshPending);
    });
  }

  /** A finished refresh is a passing event: a host toast when available, else a line. */
  private finishRefresh(pending: boolean): void {
    const toast = this.props.ui?.toast;
    this.refreshFinished = !pending && !toast;
    if (!pending && toast) toast(translator(this.props)("sources_refresh_finished"));
  }

  private stopPolling(): void {
    if (this.refreshTimer !== null) clearTimeout(this.refreshTimer);
    this.refreshTimer = null;
    this.refreshRead?.abort();
    this.refreshRead = null;
  }

  private schedulePoll(): void {
    if (!this.data?.refreshPending || this.operation || this.controller.signal.aborted) return;
    this.refreshTimer = setTimeout(
      () => {
        this.refreshTimer = null;
        void this.pollRefresh();
      },
      this.refreshFeedback ? 10_000 : 3_000
    );
  }

  private async pollRefresh(): Promise<void> {
    const request = new AbortController();
    this.refreshRead = request;
    try {
      const data = await getSettings(request.signal);
      if (request.signal.aborted) return;
      this.data = data;
      this.finishRefresh(data.refreshPending);
      this.refreshFeedback = null;
    } catch (error) {
      if (!request.signal.aborted) this.refreshFeedback = { error };
    } finally {
      if (this.refreshRead === request) {
        this.refreshRead = null;
        if (this.data) this.renderSourceList(this.data, translator(this.props));
        this.schedulePoll();
      }
    }
  }

  private dirty(): boolean {
    return Boolean(
      this.data && this.draft && !sameSettings(payload(this.draft), this.data.settings)
    );
  }

  private async save(draft: Draft): Promise<void> {
    const previous = this.data?.settings.display;
    await this.run("save", async () => {
      const data = await putSettings(payload(draft), this.controller.signal);
      this.data = data;
      this.draft = draftFrom(data.settings);
      this.saved = true;
    });
    const display = this.data?.settings.display;
    if (!this.saved || !display || this.controller.signal.aborted) return;
    if (
      // Minishop can reuse a cached list when returning to /admin/users.
      (this.data?.supportsUsersTable && display.usersTable !== previous?.usersTable) ||
      // The sidebar entry comes from the plugin runtime list, read when the admin loads.
      display.users !== previous?.users
    ) {
      window.location.reload();
    }
  }

  private async run(
    operation: "load" | "refresh" | "save",
    action: () => Promise<void>
  ): Promise<void> {
    if (this.operation || this.controller.signal.aborted) return;
    this.stopPolling();
    this.operation = operation;
    this.feedback = null;
    this.refreshFeedback = null;
    this.refreshFinished = false;
    this.saved = false;
    const focus = this.node.contains(document.activeElement);
    this.render();
    try {
      await action();
    } catch (error) {
      this.feedback = { operation, error };
    } finally {
      this.operation = null;
      if (!this.controller.signal.aborted) {
        this.render();
        this.schedulePoll();
        if (focus && document.activeElement === document.body) {
          const control = operation === "save" ? "save" : "sourceRefresh";
          this.node.querySelector<HTMLButtonElement>(`button[name="${control}"]`)?.focus();
        }
      }
    }
  }

  /** Re-render only the save bar while typing, so focus stays in the field. */
  private changed(): void {
    this.saved = false;
    if (this.feedback?.operation === "save") {
      this.feedback = null;
      for (const node of this.node.querySelectorAll("[aria-invalid=true]")) {
        node.removeAttribute("aria-invalid");
      }
    }
    this.renderSaveBar(translator(this.props));
  }

  private sourcesCard(draft: Draft, t: Translate): HTMLElement {
    const node = card(t("sources_title"), t("sources_description"));
    const body = element("div", undefined, "admin-card-body");
    const sources = element("textarea", undefined, "textarea blacklist-sources-input");
    sources.name = "sources";
    // One URL per line: keep each on its own line instead of breaking it mid-word.
    sources.wrap = "off";
    sources.rows = Math.min(8, Math.max(3, draft.sources.split(/\r?\n/u).length + 1));
    sources.spellcheck = false;
    sources.value = draft.sources;
    sources.addEventListener("input", () => {
      draft.sources = sources.value;
      this.changed();
    });
    const interval = input("refreshHours", draft.refreshHours, (value) => {
      draft.refreshHours = value;
      this.changed();
    });
    interval.type = "number";
    interval.min = "1";
    interval.max = "8760";
    interval.step = "1";
    interval.required = true;
    interval.inputMode = "numeric";
    interval.classList.add("blacklist-hours-input");
    body.append(
      field(t("sources"), sources, t("sources_hint")),
      field(t("refresh_hours"), interval),
      this.sourceSection
    );
    node.append(body);
    return node;
  }

  private displayCard(draft: Draft, t: Translate): HTMLElement {
    const node = card(t("display"), t("display_description"));
    const rows = element("div", undefined, "blacklist-setting-rows");
    for (const area of AREAS) {
      if (area === "usersTable" && !this.data?.supportsUsersTable) continue;
      const id = `blacklist-display-${area}`;
      const row = element("div", undefined, "admin-setting");
      const meta = element("label", undefined, "admin-setting-meta");
      meta.htmlFor = id;
      meta.append(element("strong", t(displayLabels[area])));
      const control = element("div", undefined, "admin-setting-control");
      control.append(
        switchControl(id, draft.display[area], (value) => {
          draft.display[area] = value;
          this.changed();
        })
      );
      row.append(meta, control);
      rows.append(row);
    }
    node.append(rows);
    return node;
  }

  private alertsCard(draft: Draft, t: Translate): HTMLElement {
    const node = card(t("alerts"), t("alerts_description"));
    const body = element("div", undefined, "admin-card-body");
    const destination = element("div", undefined, "blacklist-fields-grid");
    const chatId = input("chatId", draft.chatId, (value) => {
      draft.chatId = value;
      this.changed();
    });
    chatId.inputMode = "numeric";
    chatId.placeholder = "-1001234567890";
    const topicId = input("topicId", draft.topicId, (value) => {
      draft.topicId = value;
      this.changed();
    });
    topicId.inputMode = "numeric";
    destination.append(field(t("chat_id"), chatId), field(t("topic_id"), topicId, t("topic_hint")));

    const events = element("fieldset", undefined, "blacklist-events");
    events.append(element("legend", t("events"), "blacklist-field-label"));
    const all = checkbox("allEvents");
    const controls = EVENTS.map((event) => {
      const box = checkbox(event);
      box.set(draft.events.has(event));
      box.control.addEventListener("click", () => {
        if (draft.events.has(event)) draft.events.delete(event);
        else draft.events.add(event);
        box.set(draft.events.has(event));
        syncAll();
        this.changed();
      });
      return box;
    });
    const syncAll = (): void => {
      const size = draft.events.size;
      all.set(size === EVENTS.length ? true : size > 0 ? "mixed" : false);
    };
    all.control.addEventListener("click", () => {
      draft.events = new Set(draft.events.size === EVENTS.length ? [] : EVENTS);
      for (const [index, event] of EVENTS.entries()) controls[index]?.set(draft.events.has(event));
      syncAll();
      this.changed();
    });
    syncAll();
    const options = element("div", undefined, "blacklist-event-options");
    options.append(checkLabel(t("all_events"), all.control));
    for (const [index, event] of EVENTS.entries()) {
      const box = controls[index];
      if (box) options.append(checkLabel(t(event), box.control));
    }
    events.append(options);
    body.append(destination, events);
    node.append(body);
    return node;
  }

  private renderSaveBar(t: Translate): void {
    const bar = this.saveBar;
    if (!bar) return;
    bar.replaceChildren();
    const dirty = this.dirty();
    const saving = this.operation === "save";
    const submit = button(t(saving ? "saving" : "save"), undefined, "primary");
    submit.type = "submit";
    submit.name = "save";
    submit.disabled = saving || this.operation !== null || !dirty;
    bar.append(submit);
    if (this.feedback?.operation === "save") {
      const message = stateMessage(errorText(t, this.feedback.error, "save_failed"), "alert");
      bar.append(message);
    } else if (this.saved && !dirty) {
      const message = element("p", undefined, "blacklist-saved");
      message.setAttribute("role", "status");
      message.append(icon("check", 14), element("span", t("saved")));
      bar.append(message);
    } else if (dirty && !saving) {
      bar.append(element("p", t("unsaved"), "blacklist-muted"));
    }
  }

  private form(draft: Draft, t: Translate): HTMLFormElement {
    const form = element("form", undefined, "blacklist-settings-form");
    const fields = element("fieldset", undefined, "blacklist-config");
    fields.disabled = this.operation !== null && this.operation !== "refresh";
    fields.append(
      this.sourcesCard(draft, t),
      this.displayCard(draft, t),
      this.alertsCard(draft, t)
    );
    this.saveBar = element("div", undefined, "blacklist-save-bar");
    form.append(fields, this.saveBar);
    this.renderSaveBar(t);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (this.dirty()) void this.save(draft);
    });
    const rejected = settingError(this.feedback?.operation === "save" ? this.feedback.error : null);
    const target = rejected ? errorFields[rejected] : undefined;
    if (target) form.querySelector(`[name="${target}"]`)?.setAttribute("aria-invalid", "true");
    return form;
  }

  private renderSourceList(data: SettingsData, t: Translate): void {
    const section = this.sourceSection;
    section.replaceChildren();
    const pending = data.refreshPending || this.operation === "refresh";
    const head = element("div", undefined, "blacklist-sources-head");
    const refresh = withIcon(
      button(
        t(pending ? "sources_refreshing" : "refresh_sources"),
        () => {
          void this.refreshSources();
        },
        "ghost",
        "sm"
      ),
      "refresh"
    );
    refresh.name = "sourceRefresh";
    refresh.classList.toggle("is-spinning", pending);
    refresh.disabled = pending || this.operation !== null || !data.sourceStatuses.length;
    head.append(element("span", t("source_statuses"), "blacklist-field-label"), refresh);
    section.append(head);
    if (this.refreshFeedback || this.feedback?.operation === "refresh") {
      const error = this.refreshFeedback?.error ?? this.feedback?.error;
      section.append(stateMessage(errorText(t, error, "request_failed"), "alert"));
    }
    if (this.refreshFinished) section.append(stateMessage(t("sources_refresh_finished")));
    if (!data.sourceStatuses.length) {
      section.append(stateMessage(t("source_none")));
      return;
    }

    const date = new Intl.DateTimeFormat(language(this.props), {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
    const number = new Intl.NumberFormat(language(this.props));
    const stamp = (value: string | null): string | null => {
      const time = value ? Date.parse(value) : NaN;
      return Number.isFinite(time) ? date.format(time) : null;
    };
    const list = element("ul", undefined, "blacklist-source-statuses");
    for (const source of data.sourceStatuses) {
      const item = element("li");
      const lastSuccess = stamp(source.lastSuccessAt);
      const state = source.lastError ? "failed" : lastSuccess ? "ok" : "pending";
      const variant = state === "failed" ? "danger" : state === "ok" ? "success" : "muted";
      const top = element("div", undefined, "blacklist-source-top");
      const url = element("span", source.url, "blacklist-source-url");
      url.title = source.url;
      top.append(
        element("span", t(`source_state_${state}`), `admin-badge admin-badge-${variant}`),
        url
      );
      item.append(top);
      const facts: string[] = [];
      if (lastSuccess) facts.push(t("source_last_success", { date: lastSuccess }));
      if (source.count !== null)
        facts.push(t("source_count", { count: number.format(source.count) }));
      if (source.invalidLines) {
        facts.push(t("source_invalid_lines", { count: number.format(source.invalidLines) }));
      }
      if (!lastSuccess && !source.lastError) facts.push(t("source_pending"));
      if (facts.length) item.append(element("p", facts.join(" · "), "blacklist-source-meta"));
      if (source.lastError) {
        const code = sourceErrors.find((value) => value === source.lastError);
        const attempt = stamp(source.lastAttemptAt);
        const reason = code ? t(`source_error_${code}`) : source.lastError;
        const text = [
          `${t("source_failed")}: ${reason}`,
          attempt ? t("source_failed_at", { date: attempt }) : "",
        ]
          .filter(Boolean)
          .join(" · ");
        const error = element("p", undefined, "blacklist-source-error");
        error.append(icon("alert", 13), element("span", text));
        item.append(error);
      }
      list.append(item);
    }
    section.append(list);
  }

  private render(): void {
    const t = translator(this.props);
    this.node.replaceChildren();
    this.node.setAttribute("aria-busy", String(this.operation !== null));
    this.saveBar = null;
    if (!this.data || !this.draft) {
      if (this.feedback) {
        this.node.append(
          errorState(t, this.feedback.error, () => {
            void this.load();
          })
        );
      } else {
        const loading = element("div", undefined, "blacklist-settings-skeleton");
        loading.setAttribute("role", "status");
        loading.setAttribute("aria-label", t("loading"));
        for (let index = 0; index < 3; index += 1) {
          const block = element("div", undefined, "admin-card blacklist-skeleton-card");
          block.append(
            element(
              "span",
              undefined,
              "admin-skeleton admin-skeleton-line admin-skeleton-line-strong"
            ),
            element("span", undefined, "admin-skeleton admin-skeleton-line"),
            element(
              "span",
              undefined,
              "admin-skeleton admin-skeleton-line admin-skeleton-line-short"
            )
          );
          loading.append(block);
        }
        this.node.append(loading);
      }
      return;
    }
    if (this.feedback?.operation === "load") {
      this.node.append(
        emptyState(
          "alert",
          t("request_failed_title"),
          errorText(t, this.feedback.error, "request_failed"),
          [],
          "alert"
        )
      );
    }
    this.renderSourceList(this.data, t);
    this.node.append(this.form(this.draft, t));
  }
}
