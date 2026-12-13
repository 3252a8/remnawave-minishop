import { getStatus } from "./api";
import type { DetailArea, Status } from "./api";
import {
  button,
  element,
  errorText,
  icon,
  language,
  reasonList,
  root,
  settingsLink,
  staleNote,
  translator,
  withIcon,
} from "./ui";
import type { IconName, Props, View } from "./ui";

function telegramId(view: DetailArea, props: Props): string | null {
  const value =
    view === "ticket"
      ? props.context?.ticket?.user?.telegram_id
      : (props.user?.telegram_id ?? props.userDetail?.user?.telegram_id);
  if (typeof value === "number" && Number.isSafeInteger(value) && value > 0) return String(value);
  if (typeof value === "string" && /^[1-9]\d*$/u.test(value)) return value;
  return null;
}

const BADGE_TTL = 60_000;
const badges = new Map<string, { at: number; value: Promise<"danger" | null> }>();

/**
 * Host contract: the ticket header button on phones shows a dot without mounting the view.
 * Cached per Telegram ID for a minute, so new messages in the ticket do not refetch it.
 */
export function ticketBadge(props: Props): Promise<"danger" | null> {
  const id = telegramId("ticket", props);
  if (!id) return Promise.resolve(null);
  const cached = badges.get(id);
  if (cached && Date.now() - cached.at < BADGE_TTL) return cached.value;
  const value = getStatus("ticket", id, new AbortController().signal).then(
    (result) => (result.enabled && result.status?.state === "match" ? "danger" : null),
    () => null
  );
  badges.set(id, { at: Date.now(), value });
  return value;
}

type Tone = "match" | "clear" | "muted" | "error";

function verdict(tone: Tone, iconName: IconName, title: string, hint: string): HTMLElement {
  const node = element("div", undefined, `blacklist-verdict is-${tone}`);
  const badge = element("span", undefined, "blacklist-verdict-icon");
  badge.append(icon(iconName, 18));
  const text = element("div", undefined, "blacklist-verdict-text");
  text.append(element("strong", title));
  if (hint) text.append(element("small", hint));
  node.append(badge, text);
  return node;
}

export class StatusView implements View {
  private readonly node: HTMLElement;
  private request: AbortController | null = null;
  private id: string | null = null;
  private enabled = false;
  private status: Status | null = null;
  private failed: { error: unknown } | null = null;

  constructor(
    target: HTMLElement,
    private props: Props,
    private readonly view: DetailArea
  ) {
    this.node = root(target);
    this.node.classList.add("blacklist-status");
    if (view === "ticket") this.node.classList.add("is-compact");
    if (props.active !== false) void this.load();
  }

  update(props: Props): void {
    const changed = language(props) !== language(this.props);
    const wasActive = this.props.active !== false;
    this.props = props;
    if (props.active === false) {
      this.request?.abort();
      this.request = null;
      this.node.replaceChildren();
    } else if (!wasActive || this.id !== telegramId(this.view, props)) {
      void this.load();
    } else if (changed) {
      this.render();
    }
  }

  destroy(): void {
    this.request?.abort();
    this.node.remove();
  }

  private async load(): Promise<void> {
    this.request?.abort();
    const controller = new AbortController();
    this.request = controller;
    this.id = telegramId(this.view, this.props);
    this.failed = null;
    this.status = null;
    this.enabled = false;
    this.render();
    try {
      const result = await getStatus(this.view, this.id, controller.signal);
      if (controller.signal.aborted) return;
      this.enabled = result.enabled;
      this.status = result.status;
    } catch (error) {
      if (!controller.signal.aborted) this.failed = { error };
    } finally {
      if (!controller.signal.aborted) {
        this.request = null;
        this.render();
      }
    }
  }

  private render(): void {
    const t = translator(this.props);
    this.node.replaceChildren();
    this.node.setAttribute("aria-busy", String(this.request !== null));
    this.node.dataset.state = "";
    if (this.request) {
      const skeleton = element("div", undefined, "blacklist-verdict-skeleton");
      skeleton.setAttribute("role", "status");
      skeleton.setAttribute("aria-label", t("loading"));
      skeleton.append(
        element("span", undefined, "admin-skeleton blacklist-skeleton-icon"),
        element("span", undefined, "admin-skeleton admin-skeleton-line")
      );
      this.node.append(skeleton);
      return;
    }
    if (this.failed) {
      const retry = withIcon(
        button(t("retry"), () => void this.load(), "default", "sm"),
        "refresh"
      );
      const box = verdict(
        "error",
        "alert",
        t("request_failed_title"),
        errorText(t, this.failed.error, "request_failed")
      );
      box.setAttribute("role", "alert");
      box.append(retry);
      this.node.append(box);
      return;
    }
    if (!this.enabled) {
      if (this.view === "userCard") {
        const box = verdict("muted", "eyeOff", t("user_status_disabled"), "");
        box.append(settingsLink(this.props, t));
        this.node.append(box);
      }
      return;
    }
    if (!this.status) {
      this.node.dataset.state = "unlinked";
      this.node.append(verdict("muted", "unlink", t("unlinked"), t("unlinked_hint")));
      return;
    }
    const { state, reasons, stale } = this.status;
    this.node.dataset.state = state;
    if (state === "clear") {
      this.node.append(
        verdict("clear", "shieldCheck", t("clear"), t("clear_hint", { id: this.id ?? "" }))
      );
      return;
    }
    if (state === "unknown") {
      this.node.append(verdict("muted", "clock", t("unknown"), t("unknown_hint")));
      return;
    }

    const box = verdict("match", "shieldX", t("match"), t("match_hint", { id: this.id ?? "" }));
    box.setAttribute("role", "status");
    const comments = reasonList(reasons, t);
    if (comments.childNodes.length) box.append(comments);
    if (stale) box.append(staleNote(t));
    this.node.append(box);
  }
}
