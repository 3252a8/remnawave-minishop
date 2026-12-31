<script lang="ts">
  import { AdminBadge, AdminButton } from "$components/patterns/admin/index.js";
  import { User } from "$components/ui/icons.js";
  import type {
    SupportTicketLike,
    SupportUserLike,
    SupportUserSnapshotLike,
    TranslateFn,
  } from "./types";

  type Props = {
    ticket: SupportTicketLike | null;
    snapshot?: SupportUserSnapshotLike;
    statusLabel?: string;
    at?: TranslateFn;
    onOpenUser?: (userId: number | string) => void;
  };

  let {
    ticket,
    snapshot = {},
    statusLabel,
    at = (key) => key,
    onOpenUser = () => {},
  }: Props = $props();

  const user = $derived(ticket?.user || {});
  const displayName = $derived(
    snapshot?.name || user.username || user.email || user.user_id || "—"
  );
  const avatarUrl = $derived(user?.avatar_url || user?.photo_url || "");
  const avatarInitials = $derived(computeInitials(user, displayName));
  const canOpenUser = $derived(
    user.user_id !== undefined && user.user_id !== null && user.user_id !== ""
  );
  const identityMeta = $derived(
    [user.email, canOpenUser ? `ID ${user.user_id}` : ""].filter(Boolean).join(" / ") || "—"
  );
  const contextItems = $derived([
    { label: at("support_tariff", {}, "Tariff"), value: snapshot?.tariff || "—" },
    {
      label: at("support_status", {}, "Status"),
      value: statusLabel || snapshot?.panel_status || "—",
    },
    { label: at("support_remaining", {}, "Remaining"), value: snapshot?.remaining || "—" },
  ]);

  function computeInitials(u: SupportUserLike, fallback: string | number | null): string {
    const source =
      [u?.first_name, u?.last_name].filter(Boolean).join(" ").trim() ||
      u?.username ||
      u?.email ||
      String(fallback || "");
    const clean = String(source).replace(/^@/, "").trim();
    const parts = clean.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
    return (clean.slice(0, 2) || "U").toUpperCase();
  }
</script>

{#snippet person()}
  <span class="support-user-context-avatar" aria-hidden="true">
    {#if avatarUrl}
      <img src={avatarUrl} alt="" loading="lazy" referrerpolicy="no-referrer" />
    {:else}
      {avatarInitials}
    {/if}
  </span>
  <span class="support-user-context-identity">
    <strong>{displayName}</strong>
    <small>{identityMeta}</small>
    {#if user.is_banned}
      <AdminBadge variant="danger">{at("status_banned", {}, "Banned")}</AdminBadge>
    {/if}
  </span>
{/snippet}

<section class="support-user-context" aria-label={at("support_user_context", {}, "User")}>
  {#if canOpenUser}
    <button
      type="button"
      class="support-user-context-head is-actionable"
      title={at("support_open_user", {}, "User card")}
      onclick={() => onOpenUser(user.user_id ?? "")}
    >
      {@render person()}
    </button>
  {:else}
    <div class="support-user-context-head">{@render person()}</div>
  {/if}

  <div class="support-user-context-metrics">
    {#each contextItems as item (item.label)}
      <span>
        <small>{item.label}</small>
        <strong>{item.value}</strong>
      </span>
    {/each}
  </div>

  <div class="support-user-context-actions">
    <AdminButton
      class="support-user-card-btn"
      data-admin-action="open-support-user-card"
      size="sm"
      disabled={!canOpenUser}
      onclick={() => onOpenUser(user.user_id ?? "")}
    >
      <User size={14} />{at("support_open_user", {}, "User card")}
    </AdminButton>
  </div>
</section>

<style>
  .is-actionable {
    padding: 0;
    border: 0;
    border-radius: 6px;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .is-actionable:hover strong {
    text-decoration: underline;
  }

  .is-actionable:focus-visible {
    outline: 2px solid var(--admin-ring);
    outline-offset: 2px;
  }
</style>
