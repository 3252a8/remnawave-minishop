<script lang="ts">
  import { onMount, tick } from "svelte";
  import { registerSectionCreate } from "$lib/admin/sectionActions.svelte";
  import AudienceCatalog from "./audiences/AudienceCatalog.svelte";
  import AudienceMembersTable from "./audiences/AudienceMembersTable.svelte";
  import {
    audienceConditions,
    audienceFieldGroups,
    audienceFieldVisible,
    audienceRules,
    type AudienceCondition,
    type AudienceExtensionFilter,
  } from "./audiences/audienceFields";
  import { getAdminApi, getBroadcastStore } from "$lib/admin/context";
  import { unwrap, type GetResponse, type PostResponse } from "$lib/webapp/publicApi";
  import {
    AdminBadge,
    AdminButton,
    AdminField,
    AdminFormGrid,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import * as Card from "$components/ui/card/index.js";
  import { DateInput, Input } from "$components/ui/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { ArrowLeft, Pencil } from "$components/ui/icons.js";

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
  const PAGE_SIZE = 25;
  const DEFAULT_SORT = "registered_desc";
  type Catalog = Extract<GetResponse<"/api/admin/audiences">, { ok: true }>;
  type MemberPage = Extract<PostResponse<"/api/admin/audiences/members">, { ok: true }>;
  type Item = Catalog["saved"][number];
  type SystemItem = { value: string; label: string; group?: string; disabled?: boolean };
  type Draft = Record<string, string>;

  let catalog = $state<Catalog | null>(null);
  let error = $state("");
  // "edit" shows the condition form; "view" shows the conditions as text.
  let open = $state(false),
    mode = $state<"view" | "edit">("view"),
    editingId = $state(""),
    legacyTarget = $state(""),
    name = $state(""),
    rules = $state<Draft>({}),
    ext = $state<Record<string, string>>({});
  let busy = $state(false),
    draftError = $state(""),
    pendingDelete = $state<Item | null>(null);
  let systemItem = $state<SystemItem | null>(null);
  let persistedTarget = $state("");
  let initialFilterKey = $state("");
  let initialName = $state("");
  let memberPage = $state<MemberPage | null>(null),
    membersLoading = $state(false),
    memberError = $state(""),
    sort = $state(DEFAULT_SORT),
    cursor = $state({ key: "", page: 0 });
  let memberRequest = 0;
  let pageHeading = $state<HTMLElement>();
  let catalogTrigger = "";
  let revision = $state(0);

  const filterKey = $derived(JSON.stringify(filters()));
  const listKey = $derived(filterKey + "|" + sort);
  const page = $derived(cursor.key === listKey ? cursor.page : 0);
  const isSaved = $derived(persistedTarget.startsWith("saved:"));
  // A saved audience opened without edits has nothing to save; new and legacy ones always do.
  const dirty = $derived(
    !isSaved || filterKey !== initialFilterKey || name.trim() !== initialName.trim()
  );
  const displayedTarget = $derived(
    systemItem?.value || (filterKey === initialFilterKey ? persistedTarget : "")
  );
  const fieldGroups = $derived(audienceFieldGroups(at, catalog?.tariffs ?? {}));
  const extOptions = $derived((catalog?.extension_filters ?? []) as AudienceExtensionFilter[]);
  const dates = $derived(
    new Intl.DateTimeFormat(currentLang, { dateStyle: "medium", timeZone: "UTC" })
  );
  const formatDate = (iso: string) => {
    const parsed = new Date(iso + (iso.includes("T") ? "" : "T00:00:00Z"));
    return Number.isNaN(parsed.getTime()) ? iso : dates.format(parsed);
  };
  const draftConditions = $derived(
    audienceConditions(at, fieldGroups, extOptions, rules, ext, formatDate)
  );
  const system = $derived(
    store.BROADCAST_TARGET_OPTIONS.filter(
      (x) =>
        !x.value.startsWith("saved:") &&
        !x.value.startsWith("user:") &&
        !catalog?.saved.some((s) => s.target === x.value)
    )
  );
  const savedRows = $derived(
    (catalog?.saved ?? []).map((item) => {
      const parsed = audienceRules(item.filters);
      return {
        target: item.target,
        name: item.name,
        conditions: audienceConditions(
          at,
          fieldGroups,
          extOptions,
          parsed.rules,
          parsed.ext,
          formatDate
        ),
      };
    })
  );
  const systemConditions = $derived.by((): AudienceCondition[] => {
    if (!systemItem) return [];
    const { value, label, group } = systemItem;
    const account = {
      key: "account",
      label: at("users_filters_title"),
      value: at("filter_not_banned"),
    };
    const subscription = (key: string) => ({
      key: "subscription",
      label: at("audience_panel_status"),
      value: at(key),
    });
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
        {
          key: "tariff",
          label: at("audience_tariff"),
          value: catalog?.tariffs[value.slice(7)] || label,
        },
      ];
    if (value.startsWith("platform:"))
      return [account, { key: "platform", label: at("users_advanced_platform"), value: label }];
    if (value === "active_never_connected")
      return [
        account,
        subscription("filter_active_subscription"),
        {
          key: "connection",
          label: at("users_advanced_connection"),
          value: at("audience_never_connected"),
        },
      ];
    return [{ key: "group", label: group || at("audience_conditions"), value: label }];
  });
  const shownConditions = $derived(systemItem ? systemConditions : draftConditions);
  // The member count already sits on the members card; the head names the kind.
  const detailMeta = $derived(systemItem ? systemItem.group || at("audience_system") : "");

  $effect(() => {
    if (!open) return registerSectionCreate("audiences", at("audience_new"), () => openEdit());
  });
  $effect(() => {
    if (!open) return;
    void revision;
    const target = displayedTarget,
      snapshot = filterKey,
      order = sort,
      currentPage = page;
    const seq = ++memberRequest;
    // Keep the rows on screen while the next page or order loads.
    membersLoading = true;
    memberError = "";
    const timeout = setTimeout(
      () => void fetchMembers(target, snapshot, order, currentPage, seq),
      240
    );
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
    open = false;
    await tick();
    const trigger = catalogTrigger ? document.getElementById(catalogTrigger) : null;
    if (trigger) trigger.focus();
    else document.querySelector<HTMLElement>('[data-admin-action="create-audiences"]')?.focus();
  }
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
  function savedItem(target: string): Item | undefined {
    return catalog?.saved.find((item) => item.target === target);
  }
  function openEdit(item?: Item, view = false) {
    systemItem = null;
    persistedTarget = item?.target || "";
    mode = view ? "view" : "edit";
    cursor = { key: "", page: 0 };
    sort = DEFAULT_SORT;
    memberPage = null;
    catalogTrigger = item ? (view ? "audience-members-" : "audience-edit-") + item.target : "";
    legacyTarget = item?.target.startsWith("client:") ? item.target : "";
    editingId = item?.target.startsWith("saved:")
      ? item.target.slice(6)
      : crypto.randomUUID().replaceAll("-", "");
    name = item?.name ?? "";
    const parsed = audienceRules(item?.filters);
    rules = parsed.rules;
    ext = parsed.ext;
    draftError = "";
    initialFilterKey = JSON.stringify(filters());
    initialName = name;
    open = true;
    void focusDetail();
  }
  function openSystem(item: SystemItem) {
    openEdit();
    mode = "view";
    systemItem = item;
    name = item.label;
    catalogTrigger = "audience-members-" + item.value;
  }
  function cancelEdit() {
    const item = savedItem(persistedTarget);
    if (item) openEdit(item, true);
    else void returnToCatalog();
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
  async function fetchMembers(
    target: string,
    snapshot: string,
    order: string,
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
            page_size: PAGE_SIZE,
            sort: order || null,
          }),
        })
      );
      if (request === memberRequest) memberPage = result;
    } catch {
      if (request === memberRequest) memberError = at("audience_members_error");
    } finally {
      if (request === memberRequest) membersLoading = false;
    }
  }
</script>

{#if !open}
  <AudienceCatalog
    {at}
    {currentLang}
    loaded={Boolean(catalog)}
    {error}
    saved={savedRows}
    {system}
    counts={store.broadcastCounts ?? {}}
    countsLoading={store.broadcastCountsLoading}
    onretry={refresh}
    oncreate={() => openEdit()}
    onview={(target) => {
      const item = savedItem(target);
      if (item) openEdit(item, true);
    }}
    onedit={(target) => {
      const item = savedItem(target);
      if (item) openEdit(item);
    }}
    onremove={(target) => (pendingDelete = savedItem(target) ?? null)}
    onviewsystem={openSystem}
  />
{:else}
  <section class="audience-detail" aria-labelledby="audience-editor-title">
    <header class="audience-detail-header">
      <AdminButton onclick={returnToCatalog}
        ><ArrowLeft size={15} />{at("audience_back_catalog")}</AdminButton
      >
      <div class="audience-detail-title">
        <h2 id="audience-editor-title" tabindex="-1" bind:this={pageHeading}>
          {name || at("audience_new")}
        </h2>
        {#if detailMeta}<small>{detailMeta}</small>{/if}
      </div>
      {#if systemItem}
        <AdminBadge>{at("audience_system_badge")}</AdminBadge>
      {:else if mode === "view"}
        <AdminButton variant="ghost" onclick={() => (mode = "edit")}
          ><Pencil size={15} />{at("audience_edit_conditions")}</AdminButton
        >
      {:else}
        <div class="audience-detail-actions">
          {#if isSaved}<AdminButton variant="ghost" disabled={busy} onclick={cancelEdit}
              >{at("cancel")}</AdminButton
            >{/if}
          <AdminButton variant="primary" disabled={busy || !name.trim() || !dirty} onclick={save}
            >{at("save")}</AdminButton
          >
        </div>
      {/if}
    </header>

    {#if mode === "view"}
      <Card.Root>
        <Card.Header class="admin-cn-card-header--lead">
          <Card.Title class="admin-cn-card-title--section">{at("audience_conditions")}</Card.Title>
          {#if systemItem}<Card.Description>{at("audience_system_locked")}</Card.Description>{/if}
        </Card.Header>
        <Card.Content>
          {#if shownConditions.length}
            <dl class="audience-condition-list">
              {#each shownConditions as condition (condition.key)}
                <div>
                  <dt>{condition.label}</dt>
                  <dd>{condition.value}</dd>
                </div>
              {/each}
            </dl>
          {:else}
            <p class="audience-muted">{at("audience_everyone")}</p>
          {/if}
        </Card.Content>
      </Card.Root>
    {:else}
      <Card.Root>
        <Card.Header class="admin-cn-card-header--lead">
          <Card.Title class="admin-cn-card-title--section">{at("audience_editor")}</Card.Title>
          <Card.Description>{at("audience_empty_hint")}</Card.Description>
        </Card.Header>
        <Card.Content class="audience-editor">
          <div class="audience-name-field">
            <AdminField label={at("audience_name")}
              ><Input maxlength={100} bind:value={name} /></AdminField
            >
          </div>
          {#each fieldGroups as group (group.title)}
            <section class="audience-field-group" aria-label={at(group.title)}>
              <h3>{at(group.title)}</h3>
              <AdminFormGrid columns={4}>
                {#each group.fields as f (f.key)}
                  {#if audienceFieldVisible(f.key, rules)}
                    <AdminField label={at(f.label)}>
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
                    </AdminField>
                  {/if}
                {/each}
              </AdminFormGrid>
            </section>
          {/each}
          {#if extOptions.length}
            <section class="audience-field-group" aria-label={at("audience_extensions")}>
              <h3>{at("audience_extensions")}</h3>
              <AdminFormGrid columns={4}>
                {#each extOptions as x (x.id)}
                  <AdminField label={x.label}
                    ><AdminSelect
                      items={[{ value: "", label: at("filter_all") }, ...x.options]}
                      value={ext[x.id] ?? ""}
                      ariaLabel={x.label}
                      onValueChange={(v) => (ext[x.id] = v)}
                    /></AdminField
                  >
                {/each}
              </AdminFormGrid>
            </section>
          {/if}
          {#if draftError}<p class="audience-error" role="alert">{draftError}</p>{/if}
        </Card.Content>
      </Card.Root>
    {/if}

    <Card.Root>
      <Card.Header class="admin-cn-card-header--lead">
        <Card.Title class="admin-cn-card-title--section">{at("audience_members")}</Card.Title>
        {#if mode === "edit"}<Card.Description>{at("audience_members_live_hint")}</Card.Description
          >{/if}
        {#if memberPage}<Card.Action><AdminBadge>{memberPage.total}</AdminBadge></Card.Action>{/if}
      </Card.Header>
      <Card.Content class="admin-cn-card-content--flush">
        <AudienceMembersTable
          {at}
          {currentLang}
          members={memberPage}
          loading={membersLoading}
          error={memberError}
          {page}
          pageSize={PAGE_SIZE}
          {sort}
          tariffs={catalog?.tariffs ?? {}}
          {rules}
          target={systemItem?.value || ""}
          onsort={(next) => (sort = next)}
          onpage={(next) => (cursor = { key: listKey, page: next })}
          onretry={() => revision++}
          onopenuser={onOpenUserCard}
        />
      </Card.Content>
    </Card.Root>
  </section>
{/if}
{#if pendingDelete}<Dialog
    open
    portal
    class="admin-dialog"
    title={at("audience_remove")}
    description={pendingDelete.name}
    closeLabel={at("close")}
    showCloseButton={false}
    onclose={() => (pendingDelete = null)}
    >{#snippet footer()}<div class="audience-dialog-actions"
        ><AdminButton onclick={() => (pendingDelete = null)}>{at("cancel")}</AdminButton
        ><AdminButton
          variant="danger"
          disabled={busy}
          onclick={() => pendingDelete && remove(pendingDelete)}>{at("delete")}</AdminButton
        ></div
      >{/snippet}</Dialog
  >{/if}

<style>
  .audience-detail {
    display: grid;
    gap: 16px;
    min-width: 0;
  }
  .audience-detail-header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
  }
  .audience-detail-title {
    display: grid;
    gap: 3px;
    flex: 1;
    min-width: 180px;
  }
  .audience-detail-title h2 {
    margin: 0;
    font-size: 20px;
    overflow-wrap: anywhere;
  }
  .audience-detail-title h2:focus {
    outline: none;
  }
  .audience-detail-title small {
    color: var(--admin-muted);
    font-size: 12px;
    overflow-wrap: anywhere;
  }
  .audience-detail-actions,
  .audience-dialog-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .audience-condition-list {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(220px, 100%), 1fr));
    gap: 12px 24px;
    margin: 0;
  }
  .audience-condition-list div {
    display: grid;
    gap: 3px;
    min-width: 0;
  }
  .audience-condition-list dt {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .audience-condition-list dd {
    margin: 0;
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .audience-muted {
    margin: 0;
    color: var(--admin-muted);
  }
  .audience-detail :global(.audience-editor) {
    display: grid;
    gap: 20px;
  }
  .audience-name-field {
    max-width: 420px;
  }
  .audience-field-group {
    display: grid;
    gap: 12px;
    min-width: 0;
    padding-top: 16px;
    border-top: 1px solid var(--admin-border);
  }
  .audience-field-group h3 {
    margin: 0;
    font-size: 13px;
    font-weight: 650;
  }
  .audience-error {
    margin: 0;
    color: var(--danger);
  }
  @media (max-width: 720px) {
    .audience-detail-title {
      flex-basis: calc(100% - 150px);
      min-width: 0;
    }
    .audience-name-field {
      max-width: none;
    }
  }
</style>
