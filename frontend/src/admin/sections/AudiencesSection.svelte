<script lang="ts">
  import { onMount, tick } from "svelte";
  import { registerSectionCreate } from "$lib/admin/sectionActions.svelte";
  import AudienceMembersTable from "./audiences/AudienceMembersTable.svelte";
  import { getAdminApi, getBroadcastStore } from "$lib/admin/context";
  import { unwrap, type GetResponse, type PostResponse } from "$lib/webapp/publicApi";
  import { AdminButton, AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { DateInput, Input } from "$components/ui/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import {
    directoryFilterOptions,
    panelFilterOptions,
    premiumFilterOptions,
  } from "$lib/admin/directoryFilterOptions";
  import { broadcastClients } from "$lib/webapp/deviceClient";
  import { ArrowLeft, UsersRound, Pencil, Trash2 } from "$components/ui/icons.js";

  let {
    at,
    currentLang = "en",
    onOpenUserCard,
  }: {
    at: TranslateFn;
    currentLang?: string;
    onOpenUserCard?: (userId: number) => void;
  } = $props();
  const api = getAdminApi(),
    store = getBroadcastStore();
  type Catalog = Extract<GetResponse<"/api/admin/audiences">, { ok: true }>;
  type MemberPage = Extract<PostResponse<"/api/admin/audiences/members">, { ok: true }>;
  type Item = Catalog["saved"][number];
  type Draft = Record<string, string>;
  let catalog = $state<Catalog | null>(null),
    search = $state("");
  let edit = $state(false),
    editingId = $state(""),
    legacyTarget = $state(""),
    name = $state(""),
    rules = $state<Draft>({}),
    ext = $state<Record<string, string>>({});
  let busy = $state(false),
    error = $state(""),
    draftError = $state(""),
    pendingDelete = $state<Item | null>(null);
  let systemItem = $state<{ value: string; label: string; group?: string } | null>(null);
  let persistedTarget = $state("");
  let initialFilterKey = $state("");
  let initialName = $state("");
  let expanded = $state(false);
  let memberPage = $state<MemberPage | null>(null),
    cursor = $state({ key: "", page: 0 }),
    memberError = $state("");
  let memberRequest = 0;
  let pageHeading = $state<HTMLElement>();
  let catalogTrigger = "";
  let revision = $state(0);
  const filterKey = $derived(JSON.stringify(filters()));
  const page = $derived(cursor.key === filterKey ? cursor.page : 0);
  // A saved audience opened without edits has nothing to save; new and legacy ones always do.
  const dirty = $derived(
    !persistedTarget.startsWith("saved:") ||
      filterKey !== initialFilterKey ||
      name.trim() !== initialName.trim()
  );
  const displayedTarget = $derived(
    systemItem?.value || (filterKey === initialFilterKey ? persistedTarget : "")
  );
  $effect(() => {
    if (!edit) return registerSectionCreate("audiences", at("audience_new"), () => openEdit());
  });
  $effect(() => {
    if (!edit) return;
    revision;
    const target = displayedTarget,
      snapshot = filterKey,
      currentPage = page;
    const seq = ++memberRequest;
    memberPage = null;
    memberError = "";
    const timeout = setTimeout(() => void fetchMembers(target, snapshot, currentPage, seq), 240);
    return () => {
      clearTimeout(timeout);
      memberRequest++;
    };
  });

  async function focusDetail() {
    await tick();
    pageHeading?.focus();
  }
  async function returnToCatalog() {
    edit = false;
    await tick();
    if (catalogTrigger) document.getElementById(catalogTrigger)?.focus();
    else document.querySelector<HTMLElement>('[data-admin-action="create-audiences"]')?.focus();
  }
  const system = $derived(
    store.BROADCAST_TARGET_OPTIONS.filter(
      (x) =>
        !x.value.startsWith("saved:") &&
        !x.value.startsWith("user:") &&
        !catalog?.saved.some((s) => s.target === x.value)
    )
  );
  const savedRows = $derived(
    (catalog?.saved ?? []).filter((x) => x.name.toLowerCase().includes(search.trim().toLowerCase()))
  );
  const automatic = $derived(
    system.filter((x) => x.label.toLowerCase().includes(search.trim().toLowerCase()))
  );
  const any = $derived({ value: "all", label: at("filter_all") });
  const fields = $derived([
    {
      title: "audience_people",
      fields: [
        { key: "filter", label: "users_filters_title", items: directoryFilterOptions(at) },
        { key: "panel_status", label: "audience_panel_status", items: panelFilterOptions(at) },
        {
          key: "premium_traffic",
          label: "premium_traffic_filter_label",
          items: premiumFilterOptions(at),
        },
        {
          key: "tariff_filter",
          label: "audience_tariff",
          items: [
            any,
            ...[
              { value: "trial", label: at("audience_tariff_trial") },
              { value: "no_subscription", label: at("audience_tariff_no_subscription") },
              { value: "no_tariff", label: at("audience_tariff_no_tariff") },
            ],
            ...Object.entries(catalog?.tariffs ?? {}).map(([value, label]) => ({
              value: "tariff:" + value,
              label,
            })),
          ],
        },
        {
          key: "payments",
          label: "users_advanced_payments",
          items: [
            { ...any, value: "" },
            ...[
              { value: "paid", label: at("users_advanced_paid") },
              { value: "unpaid", label: at("users_advanced_unpaid") },
            ],
          ],
        },
        { key: "q", label: "audience_user_search" },
      ],
    },
    {
      title: "audience_dates",
      fields: ["registered_from", "registered_to", "expires_from", "expires_to"].map((key) => ({
        key,
        label: "users_advanced_" + key,
        type: "date",
      })),
    },
    {
      title: "users_advanced_connection",
      fields: [
        {
          key: "platform",
          label: "users_advanced_platform",
          items: [
            { ...any, value: "" },
            ...["Android", "iOS", "iPadOS", "Windows", "Linux", "macOS", "tvOS"].map((value) => ({
              value,
              label: value,
            })),
          ],
        },
        { key: "device", label: "users_advanced_device" },
        { key: "squad", label: "users_advanced_squad" },
        { key: "client", label: "users_advanced_client" },
        {
          key: "app",
          label: "broadcast_client_app",
          items: [
            { ...any, value: "" },
            ...broadcastClients.map((c) => ({ value: c.key, label: c.name })),
          ],
        },
        {
          key: "comparison",
          label: "audience_compare",
          items: [
            { value: "lt", label: at("audience_cmp_lt") },
            { value: "eq", label: at("audience_cmp_eq") },
            { value: "gte", label: at("audience_cmp_gte") },
          ],
        },
        { key: "version", label: "audience_version" },
      ],
    },
  ] as {
    title: string;
    fields: {
      key: string;
      label: string;
      type?: string;
      items?: { value: string; label: string }[];
    }[];
  }[]);
  const extOptions = $derived(
    (catalog?.extension_filters ?? []) as {
      id: string;
      label: string;
      options: { value: string; label: string }[];
    }[]
  );
  const summary = $derived([
    ...fields.flatMap((group) =>
      group.fields.flatMap((field) => {
        const value = rules[field.key];
        if (!value || value === "all" || (field.key === "comparison" && !rules.version)) return [];
        return [field.items?.find((item) => item.value === value)?.label || value];
      })
    ),
    ...extOptions.flatMap((field) =>
      field.options.filter((option) => option.value === ext[field.id]).map((option) => option.label)
    ),
  ]);
  const systemConditions = $derived.by(() => {
    if (!systemItem) return [];
    const { value, label, group } = systemItem;
    const account = { label: at("users_filters_title"), value: at("filter_not_banned") };
    const subscription = (key: string) => ({ label: at("audience_panel_status"), value: at(key) });
    if (value === "all") return [account];
    const subscriptionFilters: Record<string, string> = {
      active: "filter_active_subscription",
      inactive: "filter_inactive_subscription",
      expired: "filter_expired_subscription",
      never: "audience_never_subscribed",
    };
    if (value in subscriptionFilters) return [account, subscription(subscriptionFilters[value])];
    if (value.startsWith("tariff:"))
      return [
        account,
        subscription("filter_active_subscription"),
        { label: at("audience_tariff"), value: catalog?.tariffs[value.slice(7)] || label },
      ];
    if (value.startsWith("platform:"))
      return [account, { label: at("users_advanced_platform"), value: label }];
    if (value === "active_never_connected")
      return [
        account,
        subscription("filter_active_subscription"),
        { label: at("users_advanced_connection"), value: at("audience_never_connected") },
      ];
    return [{ label: group || at("audience_conditions"), value: label }];
  });
  async function refresh() {
    try {
      error = "";
      catalog = unwrap(await api("/admin/audiences"));
      await store.loadCounts({ force: true });
    } catch {
      error = at("audience_load_error");
    }
  }
  onMount(() => {
    void refresh();
  });
  function openEdit(item?: Item, view = false) {
    systemItem = null;
    persistedTarget = item?.target || "";
    expanded = !view;
    cursor = { key: "", page: 0 };
    catalogTrigger = item ? (view ? "audience-members-" : "audience-edit-") + item.target : "";
    legacyTarget = item?.target.startsWith("client:") ? item.target : "";
    editingId = item?.target.startsWith("saved:")
      ? item.target.slice(6)
      : crypto.randomUUID().replaceAll("-", "");
    name = item?.name ?? "";
    rules = Object.fromEntries(
      Object.entries(item?.filters ?? {}).filter(([, v]) => typeof v === "string")
    ) as Draft;
    ext = Object.fromEntries((item?.filters.extensions ?? []).map((x) => x.split("=")));
    draftError = "";
    initialFilterKey = JSON.stringify(filters());
    initialName = name;
    edit = true;
    void focusDetail();
  }
  function filters() {
    const result = Object.fromEntries(
      Object.entries(rules).filter(
        ([k, v]) => v && v !== "all" && (!["version", "comparison"].includes(k) || rules.app)
      )
    );
    return {
      ...result,
      extensions: Object.entries(ext)
        .filter(([, v]) => v)
        .map(([k, v]) => k + "=" + v),
    };
  }
  async function save() {
    if (busy || systemItem || !name.trim()) return;
    busy = true;
    draftError = "";
    try {
      unwrap(
        await api("/admin/audiences", {
          method: "POST",
          body: JSON.stringify({
            id: editingId,
            legacy_target: legacyTarget || null,
            name: name.trim(),
            filters: filters(),
          }),
        })
      );
      await refresh();
      await returnToCatalog();
    } catch {
      draftError = at("audience_save_error");
    } finally {
      busy = false;
    }
  }
  async function remove(item: Item) {
    if (busy) return;
    busy = true;
    try {
      unwrap(
        await api("/admin/audiences", {
          method: "POST",
          body: JSON.stringify({
            id: item.target.startsWith("saved:") ? item.target.slice(6) : crypto.randomUUID(),
            legacy_target: item.target.startsWith("client:") ? item.target : null,
            action: "remove",
          }),
        })
      );
      pendingDelete = null;
      await refresh();
    } catch {
      error = at("audience_save_error");
      pendingDelete = null;
    } finally {
      busy = false;
    }
  }
  function openSystem(item: { value: string; label: string; group?: string }) {
    openEdit();
    expanded = false;
    systemItem = item;
    name = item.label;
    catalogTrigger = "audience-members-" + item.value;
  }
  async function fetchMembers(
    target: string,
    snapshot: string,
    currentPage: number,
    request: number
  ) {
    try {
      const result = unwrap(
        await api("/admin/audiences/members", {
          method: "POST",
          body: JSON.stringify({
            ...(target ? { target } : { filters: JSON.parse(snapshot) }),
            page: currentPage,
            page_size: 25,
          }),
        })
      );
      if (request === memberRequest) memberPage = result;
    } catch {
      if (request === memberRequest) memberError = at("audience_members_error");
    }
  }
</script>

{#if !edit}
  <div class="audience-page">
    <div class="toolbar">
      <Input
        type="search"
        aria-label={at("audience_search")}
        placeholder={at("audience_search")}
        bind:value={search}
      />
    </div>
    {#if error}<p role="alert"
        >{error} <AdminButton size="sm" onclick={refresh}>{at("retry")}</AdminButton></p
      >{/if}
    {#if !catalog && !error}
      <p class="muted">{at("loading")}</p>
    {:else if catalog}
      {#if savedRows.length || !search.trim()}
        <section class="audience-group" aria-labelledby="audience-saved">
          <h3 id="audience-saved">{at("audience_saved")}</h3>
          {#each savedRows as item (item.target)}<div class="aud-row"
              ><div
                ><strong>{item.name}</strong><small
                  >{at("audience_rules_count", {
                    count: Object.entries(item.filters).filter(
                      ([k, v]) =>
                        v && v !== "all" && k !== "comparison" && (!Array.isArray(v) || v.length)
                    ).length,
                  })}</small
                ></div
              >
              <div class="actions"
                ><AdminButton
                  id={"audience-members-" + item.target}
                  size="sm"
                  onclick={() => openEdit(item, true)}
                  ><UsersRound size={15} />{at("audience_members")}</AdminButton
                ><AdminButton
                  size="sm"
                  variant="ghost"
                  id={"audience-edit-" + item.target}
                  aria-label={at("btn_edit") + " " + item.name}
                  onclick={() => openEdit(item)}><Pencil size={16} /></AdminButton
                ><AdminButton
                  size="sm"
                  variant="ghost"
                  aria-label={at("delete") + " " + item.name}
                  onclick={() => (pendingDelete = item)}><Trash2 size={16} /></AdminButton
                ></div
              ></div
            >{/each}
          {#if !savedRows.length}<p class="muted"
              >{at("audience_no_saved")}. {at("audience_empty_hint")}</p
            >{/if}
        </section>
      {/if}
      {#if automatic.length}
        <section class="audience-group" aria-labelledby="audience-system">
          <h3 id="audience-system">{at("audience_system")}</h3>
          {#each automatic as item (item.value)}<div class="aud-row"
              ><div
                ><strong>{item.label}</strong>{#if item.group}<small>{item.group}</small>{/if}</div
              ><AdminButton
                size="sm"
                id={"audience-members-" + item.value}
                disabled={item.disabled}
                onclick={() => openSystem(item)}
                ><UsersRound size={15} />{at("audience_members")}</AdminButton
              ></div
            >{/each}
        </section>
      {/if}
      {#if !savedRows.length && !automatic.length && search.trim()}<p class="empty"
          >{at("audience_no_matches")}</p
        >{/if}
    {/if}
  </div>
{:else}
  <section class="audience-page admin-card" aria-labelledby="audience-editor-title">
    <header class="detail-header">
      <AdminButton variant="ghost" size="sm" onclick={returnToCatalog}
        ><ArrowLeft size={16} />{at("audience_back_catalog")}</AdminButton
      >
      <h3 class="detail-heading" id="audience-editor-title" tabindex="-1" bind:this={pageHeading}
        >{name || at("audience_new")}</h3
      >
    </header>
    {#if systemItem}
      <div class="audience-criteria">
        <h4>{at("audience_conditions")}</h4>
        <div class="field-grid">
          {#each systemConditions as condition (condition.label)}
            <AdminField label={condition.label}
              ><Input value={condition.value} disabled aria-label={condition.label} /></AdminField
            >
          {/each}
        </div>
        <small class="muted">{at("audience_system_locked")}</small>
      </div>
    {:else}
      <details class="audience-criteria" bind:open={expanded}>
        <summary
          ><strong>{at("audience_conditions")}</strong><span
            >{summary.length ? summary.join(" · ") : at("filter_all")}</span
          ></summary
        >
        <div class="aud-fields">
          <AdminField label={at("audience_name")}
            ><Input maxlength={100} bind:value={name} /></AdminField
          >
          {#each fields as group (group.title)}<fieldset
              ><legend>{at(group.title)}</legend><div class="field-grid">
                {#each group.fields as f (f.key)}{#if !["comparison", "version"].includes(f.key) || rules.app}<AdminField
                      label={at(f.label)}
                    >
                      {#if f.items}<AdminSelect
                          value={rules[f.key] ?? f.items[0].value}
                          items={f.items}
                          ariaLabel={at(f.label)}
                          onValueChange={(v) => (rules[f.key] = v)}
                        />
                      {:else if f.type === "date"}<DateInput
                          value={rules[f.key] ?? ""}
                          ariaLabel={at(f.label)}
                          locale={currentLang}
                          clearLabel={at("ads_clear_date")}
                          onValueChange={(v) => (rules[f.key] = v)}
                        />{:else}<Input
                          type="text"
                          maxlength={128}
                          aria-label={at(f.label)}
                          value={rules[f.key] ?? ""}
                          oninput={(e) => (rules[f.key] = e.currentTarget.value)}
                        />{/if}
                    </AdminField>{/if}{/each}</div
              ></fieldset
            >{/each}
          {#if extOptions.length}<fieldset
              ><legend>{at("audience_extensions")}</legend><div class="field-grid"
                >{#each extOptions as x (x.id)}<AdminField label={x.label}
                    ><AdminSelect
                      items={[{ ...any, value: "" }, ...x.options]}
                      value={ext[x.id] ?? ""}
                      ariaLabel={x.label}
                      onValueChange={(v) => (ext[x.id] = v)}
                    /></AdminField
                  >{/each}</div
              ></fieldset
            >{/if}
          {#if draftError}<p role="alert">{draftError}</p>{/if}</div
        >
      </details>
      <div class="editor-actions">
        <AdminButton variant="primary" disabled={busy || !name.trim() || !dirty} onclick={save}
          >{at("save")}</AdminButton
        >
      </div>
    {/if}
    <section class="member-section" aria-labelledby="audience-members-title">
      <header class="members-header"
        ><h4 id="audience-members-title">{at("audience_members")}</h4>
        {#if memberPage}<small class="muted"
            >{at("audience_member_count", { count: memberPage.total })}</small
          >{/if}
      </header>
      {#if memberError}<p role="alert"
          >{memberError}
          <AdminButton size="sm" onclick={() => revision++}>{at("retry")}</AdminButton></p
        >
      {:else if !memberPage}<p role="status">{at("loading")}</p>
      {:else if memberPage.users.length}
        <AudienceMembersTable
          {at}
          {currentLang}
          users={memberPage.users}
          tariffs={catalog?.tariffs ?? {}}
          {rules}
          target={systemItem?.value || ""}
          onopenuser={onOpenUserCard}
        />
        {#if memberPage.total > 25}
          <div class="toolbar"
            ><AdminButton
              disabled={!page}
              onclick={() => (cursor = { key: filterKey, page: page - 1 })}
              >{at("prev_page")}</AdminButton
            >
            <span>{page + 1} / {Math.ceil(memberPage.total / 25)}</span>
            <AdminButton
              disabled={(page + 1) * 25 >= memberPage.total}
              onclick={() => (cursor = { key: filterKey, page: page + 1 })}
              >{at("next_page")}</AdminButton
            ></div
          >
        {/if}
      {:else}<p class="muted">{at("audience_empty_members")}</p>{/if}
    </section>
  </section>
{/if}
{#if pendingDelete}<Dialog
    open
    portal
    title={at("audience_remove")}
    closeLabel={at("close")}
    onclose={() => (pendingDelete = null)}
    ><p>{pendingDelete.name}</p>{#snippet footer()}<div class="actions"
        ><AdminButton onclick={() => (pendingDelete = null)}>{at("cancel")}</AdminButton
        ><AdminButton
          variant="danger"
          disabled={busy}
          onclick={() => pendingDelete && remove(pendingDelete)}>{at("delete")}</AdminButton
        ></div
      >{/snippet}</Dialog
  >{/if}

<style>
  .audience-page,
  .aud-fields {
    display: grid;
    gap: 12px;
  }
  .toolbar,
  .actions {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .toolbar {
    justify-content: space-between;
    flex-wrap: wrap;
  }
  /* Title on the left, actions on the right at every width, so long names
     wrap inside their column instead of pushing the button below. */
  .aud-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 8px 12px;
  }
  .aud-row,
  .empty {
    padding: 12px 16px;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--admin-surface);
  }
  .aud-row > div:first-child {
    display: grid;
    gap: 3px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .aud-row small,
  .muted,
  .empty {
    color: var(--admin-muted);
  }
  .empty {
    display: grid;
    justify-items: center;
    text-align: center;
    gap: 8px;
    padding: 28px;
  }
  .aud-fields fieldset {
    min-width: 0;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    padding: 12px;
  }
  .aud-fields legend {
    padding-inline: 6px;
    font-weight: 600;
  }
  .field-grid {
    display: grid;
    gap: 12px;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 175px), 1fr));
  }
  .audience-group {
    display: grid;
    gap: 8px;
  }
  .audience-group + .audience-group {
    border-top: 1px solid var(--admin-border);
    padding-top: 16px;
  }
  .audience-page h3,
  .audience-page p {
    margin: 0;
  }
  .audience-group h3 {
    font-size: 1rem;
  }
  .detail-heading {
    font-size: 1.15rem;
  }
  .detail-heading:focus {
    outline: none;
  }
  .audience-page.admin-card {
    padding: clamp(12px, 2vw, 20px);
  }
  .detail-header {
    display: grid;
    justify-items: start;
    gap: 12px;
  }
  .editor-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
  .audience-criteria {
    display: grid;
    gap: 8px;
    min-width: 0;
    padding: 14px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
  }
  details.audience-criteria {
    display: block;
  }
  .audience-criteria summary {
    cursor: pointer;
  }
  .audience-criteria summary span {
    margin-inline-start: 8px;
    color: var(--admin-muted);
    overflow-wrap: anywhere;
  }
  .audience-criteria .aud-fields {
    margin-top: 14px;
  }
  .member-section {
    display: grid;
    gap: 12px;
    min-width: 0;
    border-top: 1px solid var(--admin-border);
    padding-top: 16px;
  }
  .members-header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }
  .audience-page h4 {
    margin: 0;
  }
</style>
