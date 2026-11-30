<script lang="ts">
  import { AdminBadge, AdminTable, AdminUserCell } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import type { PostResponse } from "$lib/webapp/publicApi";
  import { panelFilterOptions, premiumFilterOptions } from "$lib/admin/directoryFilterOptions";
  import { createGravatarCache, userAvatarUrl, userInitials } from "$lib/admin/users";
  import { deviceClientLabel } from "$lib/webapp/deviceClient";
  type Member = Extract<
    PostResponse<"/api/admin/audiences/members">,
    { ok: true }
  >["users"][number];
  type Props = {
    at: TranslateFn;
    currentLang: string;
    users: Member[];
    tariffs: Record<string, string>;
    rules: Record<string, string>;
    target: string;
    onopenuser?: (userId: number) => void;
  };
  let { at, currentLang, users, tariffs, rules, target, onopenuser }: Props = $props();
  const statuses = $derived([
    ...panelFilterOptions(at),
    { value: "banned", label: at("status_banned") },
    { value: "disabled", label: at("status_disabled") },
    { value: "bot_only", label: at("status_bot_only") },
  ]);
  const premiumStates = $derived(premiumFilterOptions(at));
  const deviceColumn = $derived(
    Boolean(
      rules.app ||
      rules.platform ||
      rules.device ||
      rules.client ||
      target.startsWith("platform:") ||
      target.startsWith("client:")
    )
  );
  const dates = $derived(
    new Intl.DateTimeFormat(currentLang, { dateStyle: "medium", timeZone: "UTC" })
  );
  const detailsTitle = $derived(
    at(deviceColumn ? "audience_matching_devices" : "audience_member_facts")
  );
  // The users table resolves avatars as cached Telegram photo, Telegram photo
  // URL, then Gravatar; the counter re-renders rows once a Gravatar hash is ready.
  let gravatarsReady = $state(0);
  const gravatars = createGravatarCache(() => gravatarsReady++);
  function avatarUrl(u: Member) {
    void gravatarsReady;
    return userAvatarUrl(u) || (u.email ? gravatars.gravatarUrl(u.email) : "");
  }
  function dateText(value: string | null) {
    return value ? dates.format(new Date(value)) : "—";
  }
  /**
   * The server falls back to the username or the Minishop id when a member has
   * no name; show those the way the users table does (`@username`, the id once).
   */
  function memberCell(u: Member) {
    const named = u.name && u.name !== u.username && u.name !== u.minishop_id ? u.name : "";
    const name = named || (u.username ? `@${u.username}` : u.name);
    return {
      name,
      secondary: named && u.username ? `@${u.username}` : "",
      idText: name === u.minishop_id ? "" : u.minishop_id,
      initials: userInitials({ first_name: name }),
    };
  }
</script>

<AdminTable
  aria-label={at("audience_members")}
  layout="fixed"
  minWidth="0"
  columnWidths={["27%", "21%", "21%", "31%"]}
>
  <thead
    ><tr
      ><th scope="col">{at("user")}</th><th scope="col">{at("status")}</th><th scope="col"
        >{at("audience_tariff")}</th
      ><th scope="col">{detailsTitle}</th></tr
    ></thead
  >
  <tbody>
    {#each users as u (u.user_id)}
      {@const status = u.is_banned ? "banned" : u.status}
      {@const cell = memberCell(u)}
      <tr>
        <td class="admin-cell-primary" data-label={at("user")}
          ><AdminUserCell
            name={cell.name}
            secondary={cell.secondary}
            idText={cell.idText}
            initials={cell.initials}
            avatarUrl={avatarUrl(u)}
            onopen={onopenuser ? () => onopenuser(u.user_id) : undefined}
          /></td
        >
        <td data-label={at("status")}
          ><AdminBadge
            variant={status === "active"
              ? "success"
              : status === "banned"
                ? "danger"
                : ["limited", "expired"].includes(status)
                  ? "warning"
                  : "muted"}
            >{statuses.find((item) => item.value === status)?.label ?? status}</AdminBadge
          ></td
        >
        <td data-label={at("audience_tariff")}
          ><div class="identity"
            ><span
              >{u.is_trial
                ? at("audience_tariff_trial")
                : u.tariff_key
                  ? tariffs[u.tariff_key] || u.tariff_key
                  : at(
                      u.expires_at ? "audience_tariff_no_tariff" : "audience_tariff_no_subscription"
                    )}</span
            >
            {#if u.expires_at}<small
                >{at("audience_expires", { date: dateText(u.expires_at) })}</small
              >{/if}</div
          ></td
        >
        <td data-label={detailsTitle}
          ><div class="facts">
            {#if deviceColumn}
              {#each u.devices as device, i (i)}
                <span
                  >{[
                    device.platform,
                    device.model,
                    deviceClientLabel(device.client) || device.client,
                  ]
                    .filter(Boolean)
                    .join(" · ")}</span
                >
              {:else}<span>—</span>{/each}
            {/if}
            {#if !deviceColumn || rules.payments}<span
                >{at("audience_payments_count", { count: u.payments_count })}</span
              >{/if}
            {#if (!deviceColumn && !rules.payments) || rules.registered_from || rules.registered_to}<small
                >{at("audience_registered", { date: dateText(u.registered_at) })}</small
              >{/if}
            {#if u.premium_state}<small
                >{premiumStates.find((item) => item.value === u.premium_state)?.label ??
                  u.premium_state}</small
              >{/if}
            {#if rules.filter === "tg_linked" || rules.filter === "no_tg"}<small
                >{at(u.has_telegram ? "filter_tg_linked" : "filter_no_tg")}</small
              >{/if}
            {#if rules.filter === "email_linked" || rules.filter === "no_email"}<small
                >{at(u.has_email ? "filter_email_linked" : "filter_no_email")}</small
              >{/if}
            {#if rules.filter === "referred" && u.has_referrer}<small>{at("filter_referred")}</small
              >{/if}
            {#if rules.squad}<small>{at("users_advanced_squad")} · {rules.squad}</small>{/if}
          </div></td
        >
      </tr>
    {/each}
  </tbody>
</AdminTable>

<style>
  .identity,
  .facts {
    display: grid;
    gap: 3px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  small {
    color: var(--admin-muted);
    line-height: 1.4;
  }
</style>
