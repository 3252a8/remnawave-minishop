import { getMatches } from "./api";
import type { MatchFilters, MatchPage } from "./api";
import {
  listAddress,
  MATCH_FILTERS,
  MATCH_PAGE_SIZE,
  matchesPagination,
  matchesToolbar,
  replaceListAddress,
} from "./match-controls";
import { matchesTable } from "./match-table";
import type { MatchProps } from "./match-table";
import {
  button,
  element,
  emptyState,
  errorState,
  language,
  root,
  settingsLink,
  translator,
  withIcon,
} from "./ui";
import type { HostControl, View } from "./ui";
import "./matches.css";

let returnPosition: { href: string; top: number } | null = null;

function skeleton(label: string): HTMLElement {
  const shell = element("div", undefined, "admin-table-wrap blacklist-skeleton");
  shell.setAttribute("role", "status");
  shell.setAttribute("aria-label", label);
  shell.append(element("div", undefined, "blacklist-skeleton-head"));
  for (let index = 0; index < 6; index += 1) {
    const row = element("div", undefined, "blacklist-skeleton-row");
    const user = element("div", undefined, "blacklist-skeleton-user");
    const lines = element("div", undefined, "blacklist-skeleton-lines");
    lines.append(
      element("span", undefined, "admin-skeleton admin-skeleton-line admin-skeleton-line-strong"),
      element("span", undefined, "admin-skeleton admin-skeleton-line admin-skeleton-line-short")
    );
    user.append(element("span", undefined, "admin-skeleton admin-skeleton-avatar"), lines);
    const reason = element("div", undefined, "blacklist-skeleton-lines");
    reason.append(
      element("span", undefined, "admin-skeleton admin-skeleton-line"),
      element("span", undefined, "admin-skeleton admin-skeleton-line admin-skeleton-line-short")
    );
    row.append(
      user,
      reason,
      element("span", undefined, "admin-skeleton admin-skeleton-line admin-skeleton-line-short"),
      element("span", undefined, "admin-skeleton admin-skeleton-badge")
    );
    row.setAttribute("aria-hidden", "true");
    shell.append(row);
  }
  return shell;
}

export class MatchesView implements View {
  private readonly node: HTMLElement;
  private request: AbortController | null = null;
  private page: MatchPage | null = null;
  private offset: number;
  private filters: MatchFilters;
  private queryDraft: string;
  private failed: { offset: number; error: unknown } | null = null;
  private controls: HostControl[] = [];

  constructor(
    target: HTMLElement,
    private props: MatchProps
  ) {
    const address = listAddress();
    this.offset = address.offset;
    this.filters = address.filters;
    this.queryDraft = this.filters.q;
    this.node = root(target);
    this.node.classList.add("blacklist-native-users");
    void this.load(this.offset);
  }

  update(props: MatchProps): void {
    const changed =
      language(props) !== language(this.props) ||
      props.routePrefix !== this.props.routePrefix ||
      props.onOpenUserCard !== this.props.onOpenUserCard;
    this.props = props;
    if (changed) this.render();
  }

  destroy(): void {
    this.request?.abort();
    this.releaseControls();
    this.node.remove();
  }

  private releaseControls(): void {
    for (const control of this.controls.splice(0)) control.destroy();
  }

  private changeFilters(patch: Partial<MatchFilters>): void {
    this.filters = { ...this.filters, ...patch };
    if ("q" in patch) this.queryDraft = this.filters.q;
    void this.load(0);
  }

  private filtered(): boolean {
    return (Object.keys(MATCH_FILTERS) as (keyof MatchFilters)[]).some(
      (key) => key !== "sort" && this.filters[key] !== MATCH_FILTERS[key]
    );
  }

  private async load(offset: number): Promise<void> {
    this.request?.abort();
    const request = new AbortController();
    const { signal } = request;
    this.request = request;
    this.failed = null;
    const active = document.activeElement;
    const focusName = active && this.node.contains(active) ? active.getAttribute("name") : null;
    const filters = this.filters;
    this.render();
    try {
      let page = await getMatches(MATCH_PAGE_SIZE, offset, signal, filters);
      if (signal.aborted) return;
      if (page.enabled && offset > 0 && offset >= page.total) {
        offset = Math.max(0, Math.floor((page.total - 1) / MATCH_PAGE_SIZE) * MATCH_PAGE_SIZE);
        page = await getMatches(MATCH_PAGE_SIZE, offset, signal, filters);
      }
      if (signal.aborted) return;
      this.offset = offset;
      this.page = page;
      replaceListAddress(offset, filters);
    } catch (error) {
      if (!signal.aborted) this.failed = { offset, error };
    } finally {
      if (!signal.aborted) {
        this.request = null;
        this.render();
        this.restoreReturnPosition();
        if (focusName && document.activeElement === document.body) {
          const controls = this.node.querySelectorAll<HTMLElement>("[name]:not(:disabled)");
          const replacement = Array.from(controls).find(
            (control) => control.getAttribute("name") === focusName
          );
          (replacement || this.node.querySelector<HTMLElement>("[aria-current=page]"))?.focus();
        }
      }
    }
  }

  private restoreReturnPosition(): void {
    if (
      this.failed ||
      !returnPosition ||
      typeof window === "undefined" ||
      returnPosition.href !== window.location.href
    )
      return;
    const contents = this.node.closest<HTMLElement>(".admin-main");
    if (contents) contents.scrollTop = returnPosition.top;
    returnPosition = null;
  }

  private tableProps(): MatchProps {
    const open = this.props.onOpenUserCard;
    if (!open) return this.props;
    return {
      ...this.props,
      onOpenUserCard: (user) => {
        const contents = this.node.closest<HTMLElement>(".admin-main");
        if (contents && typeof window !== "undefined") {
          returnPosition = { href: window.location.href, top: contents.scrollTop };
        }
        open(user);
      },
    };
  }

  private content(page: MatchPage): HTMLElement[] {
    const t = translator(this.props);
    if (!page.enabled) {
      return [
        emptyState("eyeOff", t("users_disabled_title"), t("users_disabled"), [
          settingsLink(this.props, t),
        ]),
      ];
    }
    const nodes: HTMLElement[] = [];
    if (page.rows.length) {
      nodes.push(
        matchesTable(page, this.tableProps(), this.filters.sort, (sort) =>
          this.changeFilters({ sort })
        )
      );
    } else if (this.filtered()) {
      const reset = withIcon(
        button(t("reset_filters"), () => this.changeFilters({ ...MATCH_FILTERS })),
        "close"
      );
      nodes.push(
        emptyState("searchX", t("users_no_results_title"), t("users_no_results"), [reset])
      );
    } else {
      nodes.push(
        emptyState("shieldCheck", t("users_empty_title"), t("users_empty"), [
          settingsLink(this.props, t),
        ])
      );
    }
    const pagination = matchesPagination(
      this.offset,
      page.total,
      page.rows.length,
      this.props,
      (offset) => {
        void this.load(offset);
      }
    );
    if (pagination) nodes.push(pagination);
    return nodes;
  }

  private render(): void {
    const t = translator(this.props);
    this.releaseControls();
    this.node.replaceChildren();
    this.node.setAttribute("aria-busy", String(this.request !== null));
    const page = this.page;
    if (page?.enabled) {
      this.node.append(
        matchesToolbar(
          page,
          this.filters,
          this.queryDraft,
          this.props,
          (text) => {
            this.queryDraft = text;
          },
          (patch) => this.changeFilters(patch),
          (control) => this.controls.push(control)
        )
      );
    }
    if (this.failed) {
      const { error, offset } = this.failed;
      this.node.append(
        errorState(t, error, () => {
          void this.load(offset);
        })
      );
      return;
    }
    if (!page) {
      if (this.request) this.node.append(skeleton(t("loading")));
      return;
    }
    // A refetch keeps the previous rows in place, dimmed, so nothing jumps.
    const body = element("div", undefined, "blacklist-list-body");
    body.classList.toggle("is-refreshing", this.request !== null);
    body.append(...this.content(page));
    this.node.append(body);
  }
}
