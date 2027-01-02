<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import { AdminButton, AdminPersonCell, AdminTable } from "$components/patterns/admin/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { getAdminApi, getUsersStore } from "$lib/admin/context";
  import { adminErrorMessage } from "$lib/admin/errors";
  import type { components } from "$lib/api/openapi.generated";
  import {
    buildAdminUserFamilyClosePath,
    buildAdminUserFamilyPath,
  } from "$lib/webapp/adminUserPanelPaths";
  import { unwrap } from "$lib/webapp/publicApi";
  import FamilyMemberCells from "../family/FamilyMemberCells.svelte";
  import type { TranslateFn } from "./userDetailTypes";

  // Devices that this customer gave to others, or the person who gave theirs. Nothing is
  // drawn for a customer who takes no part in sharing.
  type Family = components["schemas"]["AdminUserFamilyOut"];
  type Member = components["schemas"]["AdminFamilyMemberOut"];
  let { at, userId }: { at: TranslateFn; userId: number | string } = $props();
  const api = getAdminApi();
  const users = getUsersStore();
  const reads = new AbortController();
  let family = $state<Family | null>(null);
  let closing = $state<Member | null>(null);
  let busy = $state(false);
  let error = $state("");

  const openUser = (id: number) => void users.openUser(id);

  onMount(async () => {
    try {
      const response = await api(buildAdminUserFamilyPath(userId), { signal: reads.signal });
      if (!reads.signal.aborted) family = unwrap(response);
    } catch {
      // The devices above do not depend on it.
    }
  });
  onDestroy(() => reads.abort());

  async function close() {
    if (!closing || busy) return;
    busy = true;
    error = "";
    try {
      family = unwrap(
        await api(buildAdminUserFamilyClosePath(userId, closing.id), { method: "POST" })
      );
      closing = null;
    } catch (cause) {
      error = adminErrorMessage(cause, at, at("family_close_failed"));
    } finally {
      busy = false;
    }
  }
</script>

{#if family?.received}
  {const received = $derived(family.received)}
  {const owner = $derived(family.owner)}
  <section class="family-card">
    <h3>{at("family_received")}</h3>
    <div class="family-owner">
      <AdminPersonCell
        user={owner}
        title={at("payments_open_user", {}, "Open user card")}
        onopen={owner ? () => openUser(owner.user_id) : undefined}
      />
      <span
        >{received.devices
          ? at("family_devices_given", { count: received.devices })
          : at("family_devices_given_unlimited")}</span
      >
      <AdminButton size="sm" variant="dangerSoft" onclick={() => (closing = received)}
        >{at("family_close")}</AdminButton
      >
    </div>
  </section>
{/if}
{#if family?.given.length}
  <section class="family-card">
    <h3>{at("family_shared_with")}</h3>
    <AdminTable class="admin-table-compact" minWidth="620px">
      <thead>
        <tr>
          <th>{at("family_person")}</th>
          <th>{at("family_devices")}</th>
          <th>{at("status")}</th>
          <th class="family-actions-heading">{at("actions", {}, "Actions")}</th>
        </tr>
      </thead>
      <tbody>
        {#each family.given as member (member.id)}
          <tr>
            <FamilyMemberCells {member} {at} onOpenUserCard={openUser} />
            <td class="admin-cell-actions" data-label={at("actions", {}, "Actions")}>
              <AdminButton size="sm" variant="dangerSoft" onclick={() => (closing = member)}
                >{at("family_close")}</AdminButton
              >
            </td>
          </tr>
        {/each}
      </tbody>
    </AdminTable>
  </section>
{/if}

<Dialog
  open={closing !== null}
  title={at("family_close_title")}
  closeLabel={at("cancel", {}, "Cancel")}
  onclose={() => {
    if (!busy) closing = null;
  }}
>
  <p class="family-close-hint"
    >{at(closing?.status === "invited" ? "family_close_invitation_hint" : "family_close_hint", {
      name: closing?.name ?? "",
    })}
    {closing?.returns_devices ? at("family_close_devices_hint") : ""}</p
  >
  {#if error}<p class="admin-field-error" role="alert">{error}</p>{/if}
  {#snippet footer()}
    <AdminButton disabled={busy} onclick={() => (closing = null)}
      >{at("cancel", {}, "Cancel")}</AdminButton
    >
    <AdminButton variant="danger" disabled={busy} onclick={close}>{at("family_close")}</AdminButton>
  {/snippet}
</Dialog>

<style>
  .family-card {
    display: grid;
    min-width: 0;
    margin-top: 18px;
    gap: 10px;
  }
  h3 {
    margin: 0;
    font-size: 15px;
  }
  .family-owner {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 18px;
  }
  .family-owner > span {
    color: var(--admin-muted);
    font-size: 13px;
  }
  .family-owner > :global(:last-child) {
    margin-left: auto;
  }
  .family-actions-heading {
    text-align: right;
  }
  .family-close-hint {
    margin: 0;
    line-height: 1.5;
  }
</style>
