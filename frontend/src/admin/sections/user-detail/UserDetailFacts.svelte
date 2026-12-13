<script lang="ts">
  import ReferralRewardDialog from "$components/patterns/ReferralRewardDialog.svelte";
  import { AdminButton, AdminCopyableValue } from "$components/patterns/admin/index.js";
  import { ExternalLink, UsersRound } from "$components/ui/icons.js";
  import { openUserRelationshipsGraph } from "$lib/admin/userRelationships";
  import type { AdminUser } from "$lib/admin/stores/usersStore";
  import type { AdminUserDetail } from "$lib/admin/stores/usersStoreState";
  import type {
    DateFormatter,
    RelatedUserOpener,
    TranslateFn,
    UsersStoreBridge,
  } from "./userDetailTypes";
  let {
    at,
    usersStore,
    openedUser,
    openedUserDetail,
    userDisplayName,
    fmtDate,
    vpnLastConnectionLabel,
    referralInviter,
    referralInviteesTotal,
    openRelatedUser,
    onOpenPartnerCard,
    routePrefix,
  }: {
    at: TranslateFn;
    usersStore: UsersStoreBridge;
    openedUser: AdminUser;
    openedUserDetail: AdminUserDetail;
    userDisplayName: (user: AdminUser) => string;
    fmtDate: DateFormatter;
    vpnLastConnectionLabel: (detail: Record<string, unknown> | null | undefined) => string;
    referralInviter: AdminUser | null;
    referralInviteesTotal: number;
    openRelatedUser: RelatedUserOpener;
    onOpenPartnerCard: (partnerId: string) => void;
    routePrefix: string;
  } = $props();
  let editingRewardFor = $state<number | string | null>(null);
  const rewardChoice = $derived(openedUserDetail.referral?.reward_choice);
  const referralCode = $derived(
    openedUserDetail.referral?.code || openedUserDetail.user?.referral_code || ""
  );
  const partnerAttribution = $derived(openedUserDetail.partner_attribution);
  function copyLabel(value: unknown): string {
    return at("copy_value", { value }, "Copy {value}");
  }
  function copyValue(value: string): void {
    usersStore.copyToClipboard(value, at("value_copied", {}, "Value copied"));
  }
</script>

<ul class="admin-meta-list admin-user-facts">
  {#if openedUser.panel_username && openedUser.panel_username !== openedUser.minishop_id}
    <li>
      <span>{at("user_panel_username", {}, "Panel username")}</span>
      <strong>
        <AdminCopyableValue
          wrap
          value={openedUser.panel_username}
          copyLabel={copyLabel(openedUser.panel_username)}
          kind="username"
          oncopy={copyValue}
        />
      </strong>
    </li>
  {/if}
  <li>
    <span>{at("user_internal_id")}</span>
    <strong>
      <AdminCopyableValue
        wrap
        value={openedUser.user_id}
        copyLabel={copyLabel(openedUser.user_id)}
        oncopy={copyValue}
      />
    </strong>
  </li>
  <li>
    <span>{at("user_telegram_id", {}, "Telegram ID")}</span>
    <strong>
      {#if openedUser.telegram_id}
        <AdminCopyableValue
          wrap
          value={openedUser.telegram_id}
          copyLabel={copyLabel(openedUser.telegram_id)}
          kind="telegram-id"
          oncopy={copyValue}
        />
      {:else}
        —
      {/if}
    </strong>
  </li>

  <li>
    <span>{at("user_label_registration", {}, "Registration")}</span><strong
      >{fmtDate(openedUser.registration_date)}</strong
    >
  </li>

  <li>
    <span>{at("user_label_vpn_last_connected", {}, "Last VPN connection")}</span><strong
      >{vpnLastConnectionLabel(openedUserDetail)}</strong
    >
  </li>
  <li>
    <span>{at("user_label_ref_code", {}, "Referral Code")}</span>
    <strong>
      {#if referralCode}
        <AdminCopyableValue
          wrap
          value={referralCode}
          copyLabel={copyLabel(referralCode)}
          kind="referral-code"
          oncopy={copyValue}
        />
      {:else}
        —
      {/if}
    </strong>
  </li>
  {#if rewardChoice}
    <li class="admin-user-ref-row admin-user-reward-row">
      <span>{at("user_referral_reward_title")}</span>
      <strong
        >{rewardChoice === "balance"
          ? at("user_referral_reward_balance")
          : at("user_referral_reward_days")}</strong
      >
      <AdminButton size="sm" variant="ghost" onclick={() => (editingRewardFor = openedUser.user_id)}
        >{at("btn_edit")}</AdminButton
      >
    </li>
  {/if}
  <li class="admin-user-ref-row">
    <span>{at("user_label_invited_by", {}, "Invited by")}</span>
    <strong class="admin-user-ref-value">
      {#if referralInviter}
        <span>{userDisplayName(referralInviter)}</span>
        <small>ID {referralInviter.minishop_id || "—"}</small>
      {:else}
        <span>{at("user_invited_by_none", {}, "—")}</span>
      {/if}
    </strong>
    {#if referralInviter}
      <AdminButton
        size="icon"
        variant="icon"
        title={at("user_open_related", {}, "Open user card")}
        aria-label={at("user_open_related", {}, "Open user card")}
        onclick={() => openRelatedUser(referralInviter)}
      >
        <ExternalLink size={14} />
      </AdminButton>
    {/if}
  </li>
  {#if partnerAttribution}
    <li class="admin-user-ref-row">
      <span>{at("user_label_partner_attribution", {}, "Partner attribution")}</span>
      <strong class="admin-user-ref-value">
        <span>{partnerAttribution.display_label}</span>
        <small>
          ID {partnerAttribution.partner_id} · {at("user_partner_client_id", {}, "Client")}
          {partnerAttribution.public_client_id}
        </small>
      </strong>
      <AdminButton
        size="icon"
        variant="icon"
        title={at("user_open_partner", {}, "Open partner card")}
        aria-label={at("user_open_partner", {}, "Open partner card")}
        onclick={() => onOpenPartnerCard(String(partnerAttribution.partner_id))}
      >
        <ExternalLink size={14} />
      </AdminButton>
    </li>
  {/if}
  <li class="admin-user-ref-row">
    <span>{at("user_label_invited_users", {}, "Invited users")}</span>
    <strong>{referralInviteesTotal}</strong>
    <AdminButton
      data-admin-action="open-user-referrals"
      size="sm"
      variant="ghost"
      disabled={referralInviteesTotal <= 0}
      onclick={() => usersStore.openUserReferrals(0)}
    >
      <UsersRound size={14} />
      {at("user_invitees_open", {}, "Show")}
    </AdminButton>
  </li>
  {#if openedUserDetail.has_relationships}
    <li class="admin-user-ref-row">
      <span>{at("relationships_title", {}, "Referral and partner graph")}</span>
      <strong>
        <AdminButton
          data-admin-action="show-in-relationships-graph"
          size="sm"
          variant="ghost"
          style="max-width:100%;white-space:normal;height:auto;min-height:32px"
          onclick={() => openUserRelationshipsGraph(openedUser.user_id, routePrefix)}
        >
          <UsersRound size={14} />{at("relationships_show_user", {}, "Show in graph")}
        </AdminButton>
      </strong>
    </li>
  {/if}
</ul>
{#if rewardChoice && editingRewardFor === openedUser.user_id}
  <ReferralRewardDialog
    current={rewardChoice === "balance" ? "balance" : "days"}
    labels={{
      title: at("user_referral_reward_title"),
      description: at("user_referral_reward_hint"),
      days: at("user_referral_reward_days"),
      balance: at("user_referral_reward_balance"),
      confirm: at("user_referral_reward_confirm"),
      cancel: at("cancel"),
      error: at("user_referral_reward_failed"),
    }}
    onconfirm={usersStore.updateReferralRewardChoice}
    onclose={() => (editingRewardFor = null)}
  />
{/if}
