type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

export type BroadcastCounts = Record<string, number | null>;
export type BroadcastTargetOption = {
  value: string;
  label: string;
  disabled?: boolean;
  locked?: boolean;
  group?: string;
  icon?: string;
};
export type BroadcastAudienceDescriptor = {
  target: string;
  labelKey: string;
  fallbackLabel: string;
  order: number;
  available: boolean;
  groupLabelKey: string | null;
  groupFallbackLabel: string | null;
  icon: string | null;
};

export function asBroadcastCounts(value: unknown): BroadcastCounts | null {
  if (!value || typeof value !== "object") return null;
  return Object.fromEntries(
    Object.entries(value).map(([key, count]) => {
      return [key, typeof count === "number" && Number.isFinite(count) ? count : null];
    })
  );
}

export function asBroadcastAudiences(value: unknown): BroadcastAudienceDescriptor[] {
  if (!Array.isArray(value)) return [];
  const seen = new Set<string>();
  return value
    .map((item) => {
      const raw = item && typeof item === "object" ? (item as Record<string, unknown>) : {};
      return {
        target: String(raw.target || "")
          .trim()
          .toLowerCase(),
        labelKey: String(raw.label_key || raw.labelKey || "").trim(),
        fallbackLabel: String(raw.fallback_label || raw.fallbackLabel || "").trim(),
        order: Number.isFinite(Number(raw.order)) ? Number(raw.order) : 100,
        available: raw.available !== false,
        groupLabelKey: String(raw.group_label_key || raw.groupLabelKey || "").trim() || null,
        groupFallbackLabel:
          String(raw.group_fallback_label || raw.groupFallbackLabel || "").trim() || null,
        icon: String(raw.icon || "").trim() || null,
      };
    })
    .filter((item) => {
      if (!item.target || !item.labelKey || !item.fallbackLabel || seen.has(item.target)) {
        return false;
      }
      seen.add(item.target);
      return true;
    })
    .sort((left, right) => left.order - right.order || left.target.localeCompare(right.target));
}

export function broadcastAudienceOptions(at: TranslateFn) {
  const subscriptionGroup = () =>
    at("broadcast_audience_group_subscription", {}, "Subscription status");
  const rolesGroup = () => at("broadcast_audience_group_roles", {}, "Roles");

  const CORE_BROADCAST_TARGET_OPTIONS: BroadcastTargetOption[] = [
    {
      value: "all",
      label: at("broadcast_target_all", {}, "All active"),
      group: subscriptionGroup(),
      icon: "users",
    },
    {
      value: "active",
      label: at("broadcast_target_active", {}, "With subscription"),
      group: subscriptionGroup(),
      icon: "shield-check",
    },
    {
      value: "inactive",
      label: at("broadcast_target_inactive", {}, "No subscription"),
      group: subscriptionGroup(),
      icon: "user",
    },
    {
      value: "expired",
      label: at("broadcast_target_expired", {}, "Expired subscription"),
      group: subscriptionGroup(),
      icon: "calendar-days",
    },
    {
      value: "active_never_connected",
      label: at(
        "broadcast_target_active_never_connected",
        {},
        "With subscription, no VPN connections"
      ),
      group: subscriptionGroup(),
      icon: "shield",
    },
    {
      value: "never",
      label: at("broadcast_target_never", {}, "No subscription, no history"),
      group: subscriptionGroup(),
      icon: "moon",
    },
    {
      value: "admins",
      label: at("broadcast_target_admins", {}, "Administrators (broadcast test)"),
      group: rolesGroup(),
      icon: "crown",
    },
  ];

  function targetOptions(audiences: BroadcastAudienceDescriptor[]): BroadcastTargetOption[] {
    const reserved = new Set(CORE_BROADCAST_TARGET_OPTIONS.map((option) => option.value));
    return [
      ...CORE_BROADCAST_TARGET_OPTIONS,
      ...audiences
        .filter((audience) => !reserved.has(audience.target))
        .map((audience) => {
          const group =
            audience.groupLabelKey && audience.groupFallbackLabel
              ? at(audience.groupLabelKey, {}, audience.groupFallbackLabel)
              : undefined;
          return {
            value: audience.target,
            label: at(audience.labelKey, {}, audience.fallbackLabel),
            ...(group ? { group } : {}),
            ...(audience.icon ? { icon: audience.icon } : {}),
            ...(!audience.available ? { disabled: true, locked: true } : {}),
          };
        }),
    ];
  }

  return { targetOptions, coreOptions: CORE_BROADCAST_TARGET_OPTIONS };
}
