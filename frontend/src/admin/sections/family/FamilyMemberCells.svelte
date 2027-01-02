<script lang="ts">
  import { AdminBadge, AdminPersonCell } from "$components/patterns/admin/index.js";
  import { fmtDateShort } from "$lib/admin/format.js";
  import type { components } from "$lib/api/openapi.generated.js";

  // The cells of one person who has devices of somebody's subscription, for the list of the
  // section and for the card of the owner.
  type Member = components["schemas"]["AdminFamilyMemberOut"];
  let {
    member,
    at,
    onOpenUserCard,
  }: {
    member: Member;
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    onOpenUserCard: (id: number) => void;
  } = $props();

  const state = $derived.by(() => {
    if (member.status === "invited")
      return {
        variant: "muted" as const,
        label: at("family_status_invited"),
        note: at("family_until", { date: fmtDateShort(member.invite_expires_at) }),
      };
    if (member.paused)
      return { variant: "warning" as const, label: at("family_status_paused"), note: "" };
    if (member.closes_at)
      return {
        variant: "warning" as const,
        label: at("family_status_closing", { date: fmtDateShort(member.closes_at) }),
        note: at("family_no_room"),
      };
    return {
      variant: "success" as const,
      label: at("family_status_active"),
      note: member.joined_at ? at("family_since", { date: fmtDateShort(member.joined_at) }) : "",
    };
  });
</script>

<td data-label={at("family_person")}>
  {#if member.person}
    {const person = $derived(member.person)}
    <AdminPersonCell
      user={person}
      title={at("payments_open_user", {}, "Open user card")}
      onopen={() => onOpenUserCard(person.user_id)}
    />
    <small class="admin-muted">{at("family_named", { name: member.name })}</small>
  {:else}
    <!-- Invited: the owner's word for the person is all there is until they sign in. -->
    <AdminPersonCell fallbackName={member.name} />
    <small class="admin-muted">{at("family_not_joined")}</small>
  {/if}
</td>
<td data-label={at("family_devices")}>
  {member.devices || at("user_hwid_limit_unlimited")}
  {#if member.share_premium}<small class="admin-muted">{at("family_premium")}</small>{/if}
</td>
<td data-label={at("status")}>
  <AdminBadge variant={state.variant}>{state.label}</AdminBadge>
  {#if state.note}<small class="admin-muted">{state.note}</small>{/if}
</td>

<style>
  small {
    display: block;
    margin-top: 4px;
  }
</style>
