<script lang="ts">
  import { onDestroy, onMount, tick } from "svelte";
  import {
    AdminButton,
    AdminEmptyState,
    AdminField,
    AdminListToolbar,
    AdminSelect,
    AdminSortableHeader,
    AdminTable,
  } from "$components/patterns/admin/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { Input, Textarea } from "$components/ui/index.js";
  import { FileText, Pencil, RefreshCw, Trash2 } from "$components/ui/icons.js";
  import { getAdminApi, getUsersStore } from "$lib/admin/context";
  import { adminErrorMessage } from "$lib/admin/errors";
  import { sortAdminRows, type AdminSortColumn } from "$lib/admin/tableSort";
  import type { components } from "$lib/api/openapi.generated";
  import { deviceClientLabel } from "$lib/webapp/deviceClient";
  import {
    buildAdminUserDevicesPath,
    buildAdminUserEditDevicePath,
    buildAdminUserDisconnectDevicePath,
  } from "$lib/webapp/adminUserPanelPaths";
  import { unwrap } from "$lib/webapp/publicApi";
  import type { DateFormatter, TranslateFn } from "./userDetailTypes";

  type Device = components["schemas"]["AdminDeviceOut"];
  type Props = { at: TranslateFn; fmtDate: DateFormatter; userId: number | string };
  let { at, fmtDate, userId }: Props = $props();
  const api = getAdminApi();
  const reads = new AbortController();
  const users = getUsersStore();
  let devices = $state<Device[] | null>(null);
  let sort = $state("");
  function lastConnection(device: Device): number | null {
    const time = Date.parse(device.last_connected_at || "");
    return Number.isFinite(time) ? time : null;
  }
  const columns = $derived([
    {
      label: at("user_device", {}, "Device"),
      asc: "device_asc",
      desc: "device_desc",
      defaultDirection: "asc",
      value: (device) => device.display_name.trim(),
    },
    {
      label: at("user_device_platform", {}, "Platform"),
      asc: "platform_asc",
      desc: "platform_desc",
      defaultDirection: "asc",
      value: (device) => device.platform_label.trim(),
    },
    {
      label: at("user_device_client", {}, "Connection app"),
      asc: "client_asc",
      desc: "client_desc",
      defaultDirection: "asc",
      value: (device) => deviceClientLabel(device.user_agent),
    },
    {
      label: at("user_device_last_seen", {}, "Last subscription refresh"),
      asc: "date_asc",
      desc: "date_desc",
      defaultDirection: "desc",
      value: lastConnection,
    },
  ] satisfies Array<AdminSortColumn<Device> & { label: string }>);
  const sortedDevices = $derived(sortAdminRows(devices ?? [], sort, columns));
  const sortItems = $derived([
    { value: "none", label: at("sort_off", {}, "Not sorted") },
    ...columns.flatMap((column) => {
      if (column.asc === "date_asc")
        return [
          {
            value: column.desc,
            label: `${column.label} · ${at("sort_updated_desc", {}, "Newest first")}`,
          },
          {
            value: column.asc,
            label: `${column.label} · ${at("sort_updated_asc", {}, "Oldest first")}`,
          },
        ];
      return [
        {
          value: column.asc,
          label: at("user_device_sort_az", { column: column.label }, "{column} · A to Z"),
        },
        {
          value: column.desc,
          label: at("user_device_sort_za", { column: column.label }, "{column} · Z to A"),
        },
      ];
    }),
  ]);
  let selected = $state<Device | null>(null);
  let editing = $state<Device | null>(null);
  const originalName = $derived(
    editing?.default_name ||
      editing?.device_model ||
      (editing?.custom_name ? "" : editing?.display_name) ||
      editing?.platform ||
      ""
  );
  let name = $state("");
  let note = $state("");
  let editError = $state("");
  let busy = $state(false);
  let error = $state("");
  let refreshButton: HTMLDivElement;
  let trigger: HTMLButtonElement | null = null;

  function updateCount(count: number) {
    const detail = users.openedUserDetail;
    if (detail?.user.user_id !== userId || !detail.hwid_devices) return;
    users.updateState({
      openedUserDetail: {
        ...detail,
        hwid_devices: { ...detail.hwid_devices, current_devices: count },
      },
    });
  }

  async function load() {
    if (busy) return;
    busy = true;
    error = "";
    try {
      const response = await api(buildAdminUserDevicesPath(userId), { signal: reads.signal });
      if (reads.signal.aborted) return;
      if (!response?.ok) throw response;
      devices = unwrap(response).devices;
      updateCount(devices.length);
    } catch (cause) {
      devices = null;
      error = adminErrorMessage(
        cause,
        at,
        at("user_devices_load_failed", {}, "Could not load the registered devices.")
      );
    } finally {
      busy = false;
    }
  }

  async function close() {
    if (busy) return;
    selected = null;
    editing = null;
    await tick();
    if (trigger?.isConnected) trigger.focus();
    else refreshButton?.querySelector("button")?.focus();
  }

  async function saveEdit() {
    if (!editing || busy) return;
    const original = editing;
    busy = true;
    editError = "";
    try {
      const response = await api(buildAdminUserEditDevicePath(userId), {
        method: "PUT",
        body: JSON.stringify({
          device_token: original.token,
          name,
          note,
          previous_name: original.custom_name ?? "",
          previous_note: original.admin_note ?? "",
        }),
      });
      if (!response?.ok) throw response;
      const updated = unwrap(response);
      devices =
        devices?.map((device) => (device.token === original.token ? updated : device)) ?? null;
      users.invalidateUsersQueries(userId);
    } catch (cause) {
      editError = adminErrorMessage(cause, at, at("user_device_save_failed"));
      return;
    } finally {
      busy = false;
    }
    await close();
  }

  async function disconnect() {
    if (!selected || busy) return;
    const token = selected.token;
    busy = true;
    error = "";
    try {
      const response = await api(buildAdminUserDisconnectDevicePath(userId), {
        method: "POST",
        body: JSON.stringify({ device_token: token }),
      });
      if (!response?.ok) throw response;
      users.invalidateUsersQueries(userId);
      devices = devices?.filter((device) => device.token !== token) ?? null;
      if (devices) updateCount(devices.length);
    } catch (cause) {
      error = adminErrorMessage(
        cause,
        at,
        at(
          "user_device_remove_failed",
          {},
          "Could not remove this device. Refresh the list and try again."
        )
      );
    } finally {
      busy = false;
      await close();
    }
  }

  onMount(() => {
    void load();
  });
  onDestroy(() => reads.abort());
</script>

<AdminListToolbar total={devices?.length} totalLabel={at("total", {}, "Total")}>
  {#snippet actions()}
    <div bind:this={refreshButton}>
      <AdminButton size="sm" disabled={busy} onclick={load}>
        <RefreshCw size={14} />{at("refresh", {}, "Refresh")}
      </AdminButton>
    </div>
  {/snippet}
  {#snippet footer()}
    {#if devices?.length}
      <div class="device-mobile-sort">
        <AdminSelect
          value={sort || "none"}
          items={sortItems}
          ariaLabel={at("sort", {}, "Sort")}
          onValueChange={(value) => (sort = value === "none" ? "" : value)}
        />
      </div>
    {/if}
  {/snippet}
</AdminListToolbar>
{#if error}<p class="admin-field-error" role="alert">{error}</p>{/if}
{#if devices === null}
  {#if busy}<p class="admin-muted" role="status">{at("loading", {}, "Loading…")}</p>{/if}
{:else if !devices.length}
  <AdminEmptyState title={at("user_devices_empty", {}, "No registered devices")} tone="card" />
{:else}
  <AdminTable class="admin-table-compact" minWidth="680px" layout="fixed">
    <thead>
      <tr>
        {#each columns as column (column.asc)}
          <AdminSortableHeader
            label={column.label}
            {column}
            currentSort={sort}
            {at}
            onSort={(value) => (sort = value)}
          />
        {/each}
        <th class="device-actions-heading">{at("actions", {}, "Actions")}</th>
      </tr>
    </thead>
    <tbody>
      {#each sortedDevices as device (device.token || device.index)}
        <tr>
          <td class="admin-cell-wrap" data-label={at("user_device", {}, "Device")}>
            <strong>{device.display_name}</strong>
            {#if device.custom_name && device.default_name && device.custom_name !== device.default_name}<div
                class="admin-muted">{device.default_name}</div
              >{/if}
            {#if device.admin_note}
              {const noteLabel = $derived(at("user_device_note_label"))}
              <div class="device-private-note" title={noteLabel}>
                <FileText size={12} aria-hidden="true" />
                <span><span class="sr-only">{noteLabel}: </span>{device.admin_note}</span>
              </div>
            {/if}
            {#if device.hwid_short}<div class="admin-muted"><code>{device.hwid_short}</code></div
              >{/if}
          </td>
          <td class="admin-cell-wrap" data-label={at("user_device_platform", {}, "Platform")}>
            {device.platform_label || "—"}
          </td>
          <td class="admin-cell-wrap" data-label={at("user_device_client", {}, "Connection app")}>
            {deviceClientLabel(device.user_agent) ||
              at("user_device_client_unknown", {}, "Not reported")}
          </td>
          <td data-label={at("user_device_last_seen", {}, "Last subscription refresh")}>
            {lastConnection(device) !== null ? fmtDate(device.last_connected_at) : "—"}
          </td>
          <td data-label={at("actions", {}, "Actions")}>
            <div class="device-actions">
              <AdminButton
                size="icon"
                variant="icon"
                disabled={busy || !device.token}
                aria-label={at("user_device_edit_named", { device: device.display_name })}
                onclick={(event) => {
                  trigger =
                    event.currentTarget instanceof HTMLButtonElement ? event.currentTarget : null;
                  name = device.custom_name ?? "";
                  note = device.admin_note ?? "";
                  editError = "";
                  editing = device;
                }}><Pencil size={14} /></AdminButton
              >
              <AdminButton
                size="sm"
                variant="dangerSoft"
                disabled={busy || !device.can_disconnect || !device.token}
                aria-label={at(
                  "user_device_remove_named",
                  { device: device.display_name },
                  "Remove {device}"
                )}
                onclick={(event) => {
                  trigger =
                    event.currentTarget instanceof HTMLButtonElement ? event.currentTarget : null;
                  selected = device;
                }}><Trash2 size={14} />{at("delete", {}, "Delete")}</AdminButton
              >
            </div>
          </td>
        </tr>
      {/each}
    </tbody>
  </AdminTable>
{/if}

<Dialog
  open={Boolean(editing)}
  title={at("user_device_edit_title")}
  closeLabel={at("close")}
  onclose={close}
  portal
  class="admin-dialog"
  showCloseButton={!busy}
>
  {#if editing}
    <div class="device-edit-fields">
      {#if originalName}
        <dl class="device-original-name">
          <dt class="admin-muted">{at("user_device_original_name")}</dt>
          <dd>{originalName}</dd>
        </dl>
      {/if}
      <AdminField label={at("user_device_name_label")}>
        <Input
          id="admin-device-name"
          bind:value={name}
          maxlength={32}
          placeholder={originalName}
          disabled={busy}
        />
      </AdminField>
      <AdminField label={at("user_device_note_label")}>
        <Textarea
          id="admin-device-note"
          bind:value={note}
          maxlength={500}
          rows={3}
          disabled={busy}
        />
      </AdminField>
      {#if editError}<p role="alert" class="admin-field-error">{editError}</p>{/if}
    </div>
    <div class="admin-dialog-actions">
      <AdminButton onclick={close} disabled={busy}>{at("btn_cancel")}</AdminButton>
      <AdminButton onclick={saveEdit} variant="primary" disabled={busy}>{at("save")}</AdminButton>
    </div>
  {/if}
</Dialog>

<Dialog
  open={Boolean(selected)}
  title={at("user_device_remove_title", {}, "Remove this device?")}
  description={at(
    "user_device_remove_hint",
    { device: selected?.display_name || "" },
    "{device} can register again when it reconnects."
  )}
  closeLabel={at("close", {}, "Close")}
  onclose={close}
  portal
  class="admin-dialog"
>
  {#if selected?.hwid_short}<code>{selected.hwid_short}</code>{/if}
  <div class="admin-dialog-actions">
    <AdminButton disabled={busy} onclick={close}>{at("btn_cancel", {}, "Cancel")}</AdminButton>
    <AdminButton disabled={busy} variant="danger" onclick={disconnect}
      >{at("delete", {}, "Delete")}</AdminButton
    >
  </div>
</Dialog>

<style>
  .device-edit-fields {
    display: grid;
    gap: 12px;
  }
  .device-original-name {
    display: grid;
    gap: 4px;
    margin: 0;
  }
  .device-original-name dd {
    margin: 0;
    overflow-wrap: anywhere;
    font-weight: 600;
  }
  .device-actions-heading {
    text-align: end;
  }
  .device-actions {
    justify-content: flex-end;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  /* The icon tells the admin's own note apart from the original name and the
     HWID, which share the muted grey under the device name. The note is the
     containing block of its visually hidden label, which otherwise lands
     outside the admin scroller and lets scrollIntoView shift the whole page. */
  .device-private-note {
    position: relative;
    display: flex;
    align-items: flex-start;
    gap: 4px;
    min-width: 0;
    font-size: 12px;
    line-height: 1.4;
  }
  .device-private-note :global(svg) {
    flex: none;
    margin-top: 2px;
    color: var(--admin-muted);
  }
  .device-private-note > span {
    min-width: 0;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .device-mobile-sort {
    min-width: 0;
  }
  @media (min-width: 721px) {
    .device-mobile-sort {
      display: none;
    }
  }
</style>
