import type { TranslateFn } from "$components/patterns/admin/types";

export function directoryFilterOptions(at: TranslateFn) {
  return [
    { value: "all", label: at("filter_all", {}, "All") },
    { value: "active", label: at("filter_not_banned", {}, "Not banned") },
    { value: "banned", label: at("filter_banned", {}, "Banned") },
    { value: "active_today", label: at("filter_active_today", {}, "Registered today") },
    { value: "referred", label: at("filter_referred", {}, "Referred users") },
    {
      value: "active_subscription",
      label: at("filter_active_subscription", {}, "With active subscription"),
    },
    { value: "paid", label: at("stats_label_paid_subs", {}, "Paid users") },
    { value: "free", label: at("stats_label_free_users", {}, "With free subscription") },
    { value: "trial", label: at("stats_label_trial_users", {}, "With trial subscription") },
    {
      value: "inactive_subscription",
      label: at("filter_inactive_subscription", {}, "Without active subscription"),
    },
    {
      value: "expired_subscription",
      label: at("filter_expired_subscription", {}, "With expired subscription"),
    },
    {
      value: "unmapped_tariff",
      label: at("filter_unmapped_tariff", {}, "Active subscription without tariff"),
    },
    { value: "tg_linked", label: at("filter_tg_linked", {}, "With Telegram") },
    { value: "no_tg", label: at("filter_no_tg", {}, "No Telegram") },
    { value: "email_linked", label: at("filter_email_linked", {}, "With email") },
    { value: "no_email", label: at("filter_no_email", {}, "No email") },
    { value: "panel_linked", label: at("filter_panel_linked", {}, "With panel") },
  ];
}

export function panelFilterOptions(at: TranslateFn) {
  return [
    { value: "all", label: at("panel_status_all", {}, "All statuses") },
    { value: "active", label: at("status_active", {}, "active") },
    { value: "expired", label: at("status_expired", {}, "expired") },
    { value: "limited", label: at("status_limited", {}, "limited") },
  ];
}

export function premiumFilterOptions(at: TranslateFn) {
  return [
    { value: "all", label: at("premium_traffic_filter_all", {}, "All") },
    { value: "none", label: at("premium_traffic_filter_none", {}, "No tariff limit") },
    {
      value: "unlimited",
      label: at("premium_traffic_filter_unlimited", {}, "Unlimited (override)"),
    },
    { value: "good", label: at("premium_traffic_filter_good", {}, "Premium: OK") },
    { value: "warn", label: at("premium_traffic_filter_warn", {}, "Premium: low") },
    { value: "critical", label: at("premium_traffic_filter_critical", {}, "Premium: depleted") },
  ];
}
