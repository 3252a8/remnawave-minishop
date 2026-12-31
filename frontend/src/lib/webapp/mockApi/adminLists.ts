import { isPendingPayment } from "$lib/admin/format.js";
import { sortAdminRows, type AdminSortColumn } from "$lib/admin/tableSort.js";
import { paged } from "../demoMockRuntime.js";
import { withDemoAvatar } from "../demoAvatars.js";
import { DATASET, receiptNeedsReview, type DemoAdminUser, type DemoRecord } from "./dataset";
import { demoAdminUserById } from "./users.js";

/** The person fields the server sends with a list row. */
export function demoUserBrief(userId: unknown): DemoRecord | null {
  const found = userId ? demoAdminUserById(userId) : undefined;
  if (!found) return null;
  const user = withDemoAvatar(found) as DemoAdminUser;
  return {
    user_id: user.user_id,
    minishop_id: user.minishop_id || "",
    first_name: user.first_name ?? null,
    last_name: user.last_name ?? null,
    username: user.username ?? null,
    email: user.email ?? null,
    avatar_url: user.avatar_url ?? null,
    telegram_photo_url: user.telegram_photo_url ?? null,
  };
}

export function withDemoPayer(payment: DemoRecord): DemoRecord {
  return { ...payment, user: demoUserBrief(payment.user_id) };
}

function matchesUser(user: DemoAdminUser | undefined, query: string): boolean {
  if (!user) return false;
  return (
    [user.user_id, user.telegram_id, user.minishop_id].some((id) => String(id ?? "") === query) ||
    [user.username, user.email, [user.first_name, user.last_name].filter(Boolean).join(" ")].some(
      (value) =>
        String(value || "")
          .toLowerCase()
          .includes(query)
    )
  );
}

function searchText(params: URLSearchParams): string {
  return (params.get("search") || "")
    .trim()
    .replace(/^[@#]+/, "")
    .toLowerCase();
}

function paymentStatusGroup(status: unknown): string {
  const value = String(status || "").toLowerCase();
  if (value.startsWith("succeeded") || value === "paid") return "paid";
  if (value === "refunded" || value === "reversed") return "refunded";
  if (["canceled", "cancelled", "pre_cancelled", "expired"].includes(value)) return "canceled";
  if (isPendingPayment(value)) return "pending";
  return "failed";
}

export function demoPaymentsList(params: URLSearchParams): DemoRecord {
  const all = DATASET.adminPayments || [];
  const query = searchText(params);
  const status = params.get("status");
  const provider = params.get("provider");
  const start = Date.parse(params.get("start") || "");
  const end = Date.parse(params.get("end") || "");
  const payments = all.filter((payment) => {
    if (params.get("receipt") === "review" && !receiptNeedsReview(payment)) return false;
    if (status && paymentStatusGroup(payment.status) !== status) return false;
    if (provider && payment.provider !== provider) return false;
    const created = Date.parse(String(payment.created_at));
    if (created < start || created >= end) return false;
    if (!query) return true;
    return (
      matchesUser(demoAdminUserById(payment.user_id), query) ||
      (/^[0-9a-f]{8,64}$/.test(query) &&
        String(payment.transaction_id || "")
          .toLowerCase()
          .startsWith(query)) ||
      [payment.user_label, payment.user_minishop_id].some((value) =>
        String(value || "")
          .toLowerCase()
          .includes(query)
      )
    );
  });
  const amounts: Record<string, number> = {};
  for (const payment of payments) {
    if (!status && paymentStatusGroup(payment.status) !== "paid") continue;
    const currency = String(payment.currency || "").toUpperCase();
    amounts[currency] = (amounts[currency] || 0) + Number(payment.amount || 0);
  }
  const sort = params.get("sort") || "date_desc";
  const sorted = sortAdminRows(payments, sort, [
    {
      asc: "id_asc",
      desc: "id_desc",
      defaultDirection: "desc",
      value: (row) => row.payment_id as number,
    },
    {
      asc: "user_asc",
      desc: "user_desc",
      defaultDirection: "asc",
      value: (row) => row.user_label as string,
    },
    {
      asc: "user_id_asc",
      desc: "user_id_desc",
      defaultDirection: "desc",
      value: (row) => row.user_id as number,
    },
    {
      asc: "traffic_regular_asc",
      desc: "traffic_regular_desc",
      defaultDirection: "desc",
      value: (row) => row.traffic_regular_gb as number | null,
    },
    {
      asc: "traffic_premium_asc",
      desc: "traffic_premium_desc",
      defaultDirection: "desc",
      value: (row) => row.traffic_premium_gb as number | null,
    },
    {
      asc: "amount_asc",
      desc: "amount_desc",
      defaultDirection: "desc",
      value: (row) => row.amount as number,
    },
    {
      asc: "provider_asc",
      desc: "provider_desc",
      defaultDirection: "asc",
      value: (row) => row.provider as string,
    },
    {
      asc: "description_asc",
      desc: "description_desc",
      defaultDirection: "asc",
      value: (row) => row.description as string,
    },
    {
      asc: "status_asc",
      desc: "status_desc",
      defaultDirection: "asc",
      value: (row) => row.status as string,
    },
    {
      asc: "date_asc",
      desc: "date_desc",
      defaultDirection: "desc",
      value: (row) => row.created_at as string,
    },
  ] satisfies AdminSortColumn<DemoRecord>[]);
  const page = paged(sorted, params, 25);
  return {
    ok: true,
    payments: page.items.map(withDemoPayer),
    total: page.total,
    amounts,
    providers: [...new Set(all.map((payment) => String(payment.provider)))].sort(),
    page: page.page,
    page_size: page.pageSize,
  };
}

/** The same families the server filters by; see `db/dal/message_log_filters.py`. */
const LOG_GROUPS: Record<string, RegExp> = {
  bot: /^(command:|callback:|message)/,
  cabinet: /^webapp[:_]/,
  payments: /payment|balance|gift/,
  messages: /_sent$|_delivery$|message|broadcast/,
  support: /support/,
  admin: /^admin/,
  plugins: /^plugin:/,
};

export function demoLogsList(params: URLSearchParams): DemoRecord {
  const query = searchText(params);
  const userId = params.get("user_id");
  const group = LOG_GROUPS[params.get("group") || ""];
  const logs = ((DATASET.adminLogs || []) as DemoRecord[]).filter((item) => {
    const people = [item.user_id, item.target_user_id];
    if (userId && !people.some((id) => String(id || "") === userId)) return false;
    if (group && !group.test(String(item.event_type))) return false;
    return !query || people.some((id) => matchesUser(demoAdminUserById(id), query));
  });
  const sort = params.get("sort") || "date_desc";
  const sorted = sortAdminRows(logs, sort, [
    {
      asc: "date_asc",
      desc: "date_desc",
      defaultDirection: "desc",
      value: (row) => row.timestamp as string,
    },
    {
      asc: "event_asc",
      desc: "event_desc",
      defaultDirection: "asc",
      value: (row) => row.event_type as string,
    },
    {
      asc: "user_asc",
      desc: "user_desc",
      defaultDirection: "asc",
      value: (row) => (row.user_label || row.user_id) as string | number,
    },
    {
      asc: "target_asc",
      desc: "target_desc",
      defaultDirection: "asc",
      value: (row) => (row.target_user_label || row.target_user_id) as string | number,
    },
    {
      asc: "content_asc",
      desc: "content_desc",
      defaultDirection: "asc",
      value: (row) => row.content as string,
    },
  ] satisfies AdminSortColumn<DemoRecord>[]);
  const page = paged(sorted, params, 50);
  return {
    ok: true,
    logs: page.items.map((item) => ({
      ...item,
      user: demoUserBrief(item.user_id),
      target_user: demoUserBrief(item.target_user_id),
    })),
    total: page.total,
    page: page.page,
    page_size: page.pageSize,
  };
}
