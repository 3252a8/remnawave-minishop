<script lang="ts">
  import { AdminUserCell } from "$components/patterns/admin/index.js";
  import type { AdminUser } from "$lib/admin/stores/usersStore";
  import type { TranslateFn } from "$lib/admin/stores/usersStoreState";
  import { formatMoney } from "$lib/webapp/formatters.js";

  let {
    user,
    at,
    resolvedAvatarUrl,
    userDisplayName,
    userInitials,
    expanded = false,
    onopen,
  }: {
    user: AdminUser;
    at: TranslateFn;
    resolvedAvatarUrl: (user: AdminUser) => string;
    userDisplayName: (user: AdminUser) => string;
    userInitials: (user: AdminUser) => string;
    expanded?: boolean;
    onopen?: () => void;
  } = $props();

  const fields = $derived([
    [at("relationships_ms_uuid", {}, "MS UUID"), user.minishop_id],
    [at("user_telegram_id", {}, "Telegram ID"), user.telegram_id],
    [at("relationships_username", {}, "TG username"), user.username ? `@${user.username}` : null],
    [at("relationships_email", {}, "Email"), user.email],
    [
      at("relationships_subscription"),
      user.subscription_active == null
        ? null
        : user.subscription_active
          ? at("relationships_subscription_active")
          : at("relationships_subscription_inactive"),
    ],
    [at("relationships_tariff"), user.current_tariff_key],
    [
      at("relationships_revenue"),
      user.revenue_by_currency
        ? Object.entries(user.revenue_by_currency)
            .map(([currency, amount]) => formatMoney(amount, currency))
            .join(" · ") || "0"
        : null,
    ],
  ]);
</script>

<div class={["relationship-user", { expanded }]}>
  <AdminUserCell
    name={userDisplayName(user)}
    initials={userInitials(user)}
    avatarUrl={resolvedAvatarUrl(user)}
    title={onopen ? at("user_open_related", {}, "Open user card") : ""}
    {onopen}
  >
    {#snippet details()}
      <dl>
        {#each fields as [label, value] (label)}
          <div>
            <dt>{label}</dt>
            <dd title={String(value ?? "—")}>{value ?? "—"}</dd>
          </div>
        {/each}
      </dl>
    {/snippet}
  </AdminUserCell>
</div>

<style>
  .relationship-user {
    min-width: 0;
    width: 100%;
    text-align: left;
  }
  dl {
    display: grid;
    gap: 3px;
    margin: 5px 0 0;
  }
  dl > div {
    display: grid;
    grid-template-columns: 68px minmax(0, 1fr);
    gap: 6px;
  }
  dt {
    color: var(--admin-muted);
    font-size: 10px;
    line-height: 13px;
  }
  dd {
    margin: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 10px;
    line-height: 13px;
    font-family: var(--font-mono);
  }
  .expanded dd {
    white-space: normal;
    overflow-wrap: anywhere;
    font-size: 12px;
    line-height: 16px;
  }
  .expanded dt {
    font-size: 11px;
    line-height: 16px;
  }
  .expanded dl {
    gap: 5px;
    margin-top: 8px;
  }
  .expanded dl > div {
    grid-template-columns: 80px minmax(0, 1fr);
  }
  .expanded :global(.admin-user-cell-name) {
    white-space: normal;
    overflow-wrap: anywhere;
  }
</style>
