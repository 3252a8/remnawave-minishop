<script lang="ts">
  import ReferralRewardDialog from "$components/patterns/ReferralRewardDialog.svelte";
  import {
    AdminButton,
    AdminCopyableValue,
    AdminEntityLink,
  } from "$components/patterns/admin/index.js";
  import { ExternalLink, Pencil, UsersRound } from "$components/ui/icons.js";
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
  const panelId = $derived(openedUserDetail.user.panel_user_uuid?.trim());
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

  {#if panelId}
    <li class={{ "wide-panel-id": panelId.length > 16 }}>
      <span>{at("user_panel_id")}</span>
      <strong>
        <AdminCopyableValue
          wrap
          value={panelId}
          copyLabel={copyLabel(panelId)}
          kind="panel-id"
          oncopy={copyValue}
        />
      </strong>
    </li>
  {/if}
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
    <span>{at("user_label_registration", {}, "Registration")}</span><strong
      >{fmtDate(openedUser.registration_date)}</strong
    >
  </li>

  <li>
    <span>{at("user_label_vpn_last_connected", {}, "Last VPN connection")}</span><strong
      >{vpnLastConnectionLabel(openedUserDetail)}</strong
    >
  </li>
</ul>
<ul class="admin-meta-list admin-user-facts admin-user-referrals">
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
      <AdminButton
        size="icon"
        variant="ghost"
        aria-label={at("btn_edit") + " · " + at("user_referral_reward_title")}
        title={at("btn_edit")}
        onclick={() => (editingRewardFor = openedUser.user_id)}
      >
        <Pencil size={14} />
      </AdminButton>
    </li>
  {/if}
  {#if referralInviter}
    <li class="admin-user-ref-row">
      <span>{at("user_label_invited_by", {}, "Invited by")}</span>
      <strong class="admin-user-ref-value">
        <AdminEntityLink
          figure={false}
          label={userDisplayName(referralInviter)}
          title={at("user_open_related", {}, "Open user card")}
          onclick={() => openRelatedUser(referralInviter)}
        />
        <small>ID {referralInviter.minishop_id || "—"}</small>
      </strong>
      <AdminButton
        size="icon"
        variant="icon"
        title={at("user_open_related", {}, "Open user card")}
        aria-label={at("user_open_related", {}, "Open user card")}
        onclick={() => openRelatedUser(referralInviter)}
      >
        <ExternalLink size={14} />
      </AdminButton>
    </li>
  {/if}
  {#if partnerAttribution}
    <li class="admin-user-ref-row">
      <span>{at("user_label_partner_attribution", {}, "Partner attribution")}</span>
      <strong class="admin-user-ref-value">
        <AdminEntityLink
          kind="partner"
          figure={false}
          label={partnerAttribution.display_label}
          title={at("user_open_partner", {}, "Open partner card")}
          onclick={() => onOpenPartnerCard(String(partnerAttribution.partner_id))}
        />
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
    {#if referralInviteesTotal > 0}
      <AdminButton
        data-admin-action="open-user-referrals"
        size="sm"
        variant="ghost"
        onclick={() => usersStore.openUserReferrals(0)}
      >
        <UsersRound size={14} />
        {at("user_invitees_open", {}, "Show")}
      </AdminButton>
    {/if}
  </li>
  {#if openedUserDetail.has_relationships}
    <li class="admin-user-ref-row">
      <span>{at("relationships_title", {}, "Referral and partner graph")}</span>
      <strong class="admin-user-ref-action">
        <AdminButton
          data-admin-action="show-in-relationships-graph"
          size="sm"
          variant="ghost"
          title={at("relationships_show_user", {}, "Show in graph")}
          onclick={() => openUserRelationshipsGraph(openedUser.user_id, routePrefix)}
        >
          <UsersRound size={14} />
          {at("user_invitees_open", {}, "Show")}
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
