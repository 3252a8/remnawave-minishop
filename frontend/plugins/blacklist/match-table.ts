import type { MatchPage, MatchProfile, MatchRow, TariffOption } from "./api";
import { nativeTranslator } from "./match-copy";
import type { NativeKey, NativeTranslate } from "./match-copy";
import { element, language, reasonList, translator } from "./ui";
import type { Props, Translate } from "./ui";

type Badge = "danger" | "success" | "warning" | "muted";

export interface MatchProps extends Props {
  onOpenUserCard?: (identifier: MatchProfile | string) => void;
  resolvedAvatarUrl?: (profile: MatchProfile) => string;
  userDisplayName?: (profile: MatchProfile) => string;
  userSecondaryName?: (profile: MatchProfile) => string;
  userInitials?: (profile: MatchProfile) => string;
  panelStatusBadge?: (profile: MatchProfile) => { label: string; variant: Badge };
  fmtDateShort?: (date: string | null) => string;
  fmtMoney?: (number: number, currency: string) => string;
}

type Column = {
  key: string;
  label: string;
  content: (row: MatchRow) => Node;
  sort?: { key: string; first: "asc" | "desc" };
};

function badge(text: string, variant: Badge): HTMLElement {
  return element("span", text, `admin-badge admin-badge-${variant}`);
}

function profileIdentity(row: MatchRow, props: MatchProps, t: Translate): HTMLElement {
  const profile = row.profile;
  const username = row.username ? `@${row.username}` : "";
  const name =
    (profile && props.userDisplayName?.(profile)) ||
    row.name ||
    username ||
    profile?.email ||
    row.userId;
  const secondary =
    (profile && props.userSecondaryName?.(profile)) ||
    (username && name !== username ? username : "");
  const avatarUrl =
    profile &&
    (props.resolvedAvatarUrl?.(profile) || profile.avatar_url || profile.telegram_photo_url);
  const initials =
    (profile && props.userInitials?.(profile)) ||
    name
      .split(/\s+/u)
      .slice(0, 2)
      .map((part) => part[0])
      .join("")
      .toUpperCase() ||
    "U";
  const avatar = element("span", undefined, "admin-avatar admin-avatar-sm");
  if (avatarUrl) {
    const image = element("img");
    image.src = avatarUrl;
    image.alt = "";
    image.loading = "lazy";
    image.referrerPolicy = "no-referrer";
    image.addEventListener("error", () => avatar.replaceChildren(element("span", initials)));
    avatar.append(image);
  } else {
    avatar.append(element("span", initials));
  }
  const link = element("a", name, "admin-user-cell-name");
  link.title = name;
  const prefix = (props.routePrefix ?? "").replace(/\/+$/u, "");
  link.href = `${prefix}/admin/users/${encodeURIComponent(row.userId)}`;
  link.addEventListener("click", (event) => {
    if (!plainClick(event) || !props.onOpenUserCard) return;
    event.preventDefault();
    props.onOpenUserCard(profile ?? row.userId);
  });
  const details = element("div", undefined, "admin-user-cell-text");
  details.append(link);
  if (secondary) {
    const line = element("span", secondary, "admin-user-cell-secondary");
    line.title = secondary;
    details.append(line);
  }
  const telegram = element("span", `TG ${row.telegramId}`, "admin-user-cell-id");
  telegram.setAttribute("aria-label", `${t("telegram_id")} ${row.telegramId}`);
  details.append(telegram);
  const cell = element("div", undefined, "admin-user-cell");
  cell.append(avatar, details);
  return cell;
}

function plainClick(event: MouseEvent): boolean {
  return (
    event.button === 0 &&
    !event.defaultPrevented &&
    !event.altKey &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.shiftKey
  );
}

function clickableRow(node: HTMLElement): void {
  node.classList.add("is-clickable");
  node.addEventListener("click", (event) => {
    const target = event.target as Element | null;
    if (plainClick(event) && !target?.closest("a, button, input, select")) {
      node.querySelector<HTMLAnchorElement>(".admin-user-cell-name")?.click();
    }
  });
}

export function tariffName(tariff: TariffOption, lang: string): string {
  const names = tariff.tariff_names;
  return (
    names[lang] ||
    names.en ||
    names.ru ||
    Object.values(names).find(Boolean) ||
    tariff.tariff_key ||
    "—"
  );
}

function dateText(value: string | null, props: MatchProps): string {
  if (!value) return "—";
  return props.fmtDateShort?.(value) ?? new Date(value).toLocaleDateString(language(props));
}

function subscriptionPlan(
  profile: MatchProfile | null,
  props: MatchProps,
  t: NativeTranslate,
  tt: Translate
): Node {
  const plan = profile?.subscription_plan;
  const value = element("span", undefined, "admin-subscription-plan-name");
  const node = element("div", undefined, "admin-subscription-plan");
  node.append(value);
  if (!plan) {
    node.classList.add("is-empty");
    value.textContent = t("users_tariff_no_subscription");
    return node;
  }
  const metadata = element("span", undefined, "admin-subscription-plan-meta");
  if (plan.kind === "tariff") {
    value.textContent = tariffName(plan, language(props));
    value.title = plan.tariff_key || value.textContent;
    if (!plan.is_configured) metadata.append(element("span", t("users_tariff_deleted")));
    else if (plan.is_enabled === false)
      metadata.append(element("span", t("users_tariff_disabled")));
  } else {
    value.append(
      badge(t(plan.kind === "trial" ? "users_tariff_trial" : "users_tariff_unassigned"), "warning")
    );
  }
  const expires = profile?.subscription_expires_at ?? null;
  if (!plan.is_active) metadata.append(element("span", t("users_tariff_inactive")));
  else if (expires)
    metadata.append(element("span", tt("expires_on", { date: dateText(expires, props) })));
  if (metadata.childNodes.length) node.append(metadata);
  return node;
}

function paidTotal(profile: MatchProfile | null, props: MatchProps, tt: Translate): Node {
  const count = profile?.payments_count ?? 0;
  if (!profile || count <= 0) return element("span", "—", "blacklist-dim");
  const currency = profile.payments_currency || "RUB";
  const amount =
    props.fmtMoney?.(profile.payments_total_amount, currency) ??
    new Intl.NumberFormat(language(props), { style: "currency", currency }).format(
      profile.payments_total_amount
    );
  const node = element("div", undefined, "blacklist-paid");
  node.append(
    element("span", amount, "admin-user-balance-value"),
    element("span", tt("payments_count", { count }), "blacklist-paid-count")
  );
  return node;
}

function profileStatus(profile: MatchProfile | null, props: MatchProps, t: NativeTranslate): Node {
  if (!profile) return badge("—", "muted");
  const native = props.panelStatusBadge?.(profile);
  if (native) return badge(native.label, native.variant);
  if (profile.is_banned) return badge(t("status_banned"), "danger");
  switch (profile.panel_status) {
    case "active":
      return badge(t("status_active"), "success");
    case "expired":
      return badge(t("status_expired"), "warning");
    case "limited":
      return badge(t("status_limited"), "warning");
    case "disabled":
      return badge(t("status_disabled"), "muted");
    case "bot_only":
      return badge(t("status_bot_only"), "muted");
    default:
      return badge(profile.panel_status || "—", "muted");
  }
}

function reasonCell(row: MatchRow, props: MatchProps): Node {
  const t = translator(props);
  const box = element("div", undefined, "blacklist-match-reasons");
  const comments = reasonList(row.reasons, t);
  if (comments.childNodes.length) box.append(comments);
  if (row.stale) {
    const stale = badge(t("stale_badge"), "warning");
    stale.title = t("stale");
    box.append(stale);
  }
  if (!box.childNodes.length) box.append(element("span", "—", "blacklist-dim"));
  return box;
}

function columns(props: MatchProps, t: NativeTranslate): Column[] {
  const tt = translator(props);
  const col = (
    key: string,
    name: NativeKey,
    content: Column["content"],
    sort?: Column["sort"]
  ): Column => ({ key, label: t(name), content, ...(sort && { sort }) });
  return [
    col("user", "user", (row) => profileIdentity(row, props, tt), { key: "name", first: "asc" }),
    { key: "reasons", label: tt("reason_column"), content: (row) => reasonCell(row, props) },
    col("tariff", "users_col_tariff", (row) => subscriptionPlan(row.profile, props, t, tt)),
    {
      key: "paid",
      label: tt("col_paid"),
      content: (row) => paidTotal(row.profile, props, tt),
      sort: { key: "payments_total", first: "desc" },
    },
    col("status", "status", (row) => profileStatus(row.profile, props, t), {
      key: "status",
      first: "asc",
    }),
    col(
      "registration",
      "users_col_registration",
      (row) => element("span", dateText(row.profile?.registration_date ?? null, props)),
      { key: "registered", first: "desc" }
    ),
  ];
}

function tableHeader(
  column: Column,
  sort: string,
  t: NativeTranslate,
  setSort: (value: string) => void
): HTMLElement {
  const cell = element("th", undefined, `blacklist-col-${column.key}`);
  cell.scope = "col";
  if (!column.sort) {
    cell.textContent = column.label;
    return cell;
  }
  const { key, first } = column.sort;
  const direction =
    sort === `${key}_asc` ? "ascending" : sort === `${key}_desc` ? "descending" : "none";
  const second = first === "asc" ? "desc" : "asc";
  cell.setAttribute("aria-sort", direction);
  const control = element("button", undefined, "admin-sort-header");
  control.type = "button";
  control.name = `sort-${key}`;
  control.title = t(
    direction === "ascending"
      ? "sort_ascending"
      : direction === "descending"
        ? "sort_descending"
        : "sort_off"
  );
  const arrow = element(
    "span",
    direction === "ascending" ? "↑" : direction === "descending" ? "↓" : "↕",
    "admin-sort-state"
  );
  arrow.setAttribute("aria-hidden", "true");
  arrow.dataset.state = direction;
  control.append(element("span", column.label), arrow);
  control.addEventListener("click", () =>
    setSort(
      direction === "none"
        ? `${key}_${first}`
        : sort === `${key}_${first}`
          ? `${key}_${second}`
          : ""
    )
  );
  cell.append(control);
  return cell;
}

function mobileFact(column: Column, row: MatchRow): HTMLElement {
  const box = element("div", undefined, `blacklist-fact blacklist-fact-${column.key}`);
  const value = element("dd");
  value.append(column.content(row));
  box.append(element("dt", column.label), value);
  return box;
}

export function matchesTable(
  page: MatchPage,
  props: MatchProps,
  sort: string,
  setSort: (value: string) => void
): HTMLElement {
  const t = nativeTranslator(props);
  const tt = translator(props);
  const fields = columns(props, t);
  const wrapper = element("div", undefined, "blacklist-matches");
  const tableWrap = element("div", undefined, "admin-table-wrap");
  const table = element("table", undefined, "admin-table blacklist-match-table");
  table.setAttribute("aria-label", tt("title"));
  const header = element("tr");
  header.append(...fields.map((column) => tableHeader(column, sort, t, setSort)));
  const thead = element("thead");
  thead.append(header);
  const tbody = element("tbody");
  const mobile = element("ul", undefined, "blacklist-match-cards");
  const facts = fields.filter((field) => ["tariff", "paid", "registration"].includes(field.key));
  for (const row of page.rows) {
    const desktop = element("tr");
    desktop.dataset.userId = String(row.profile?.user_id ?? row.userId);
    clickableRow(desktop);
    for (const field of fields) {
      const td = element("td", undefined, `blacklist-col-${field.key}`);
      td.dataset.label = field.label;
      td.append(field.content(row));
      desktop.append(td);
    }
    tbody.append(desktop);

    const card = element("div", undefined, "blacklist-match-card");
    card.dataset.mobileUserId = desktop.dataset.userId;
    clickableRow(card);
    const head = element("div", undefined, "blacklist-match-card-head");
    head.append(profileIdentity(row, props, tt), profileStatus(row.profile, props, t));
    const list = element("dl", undefined, "blacklist-match-card-facts");
    list.append(...facts.map((field) => mobileFact(field, row)));
    card.append(head, reasonCell(row, props), list);
    const item = element("li");
    item.append(card);
    mobile.append(item);
  }
  table.append(thead, tbody);
  tableWrap.append(table);
  wrapper.append(tableWrap, mobile);
  return wrapper;
}
