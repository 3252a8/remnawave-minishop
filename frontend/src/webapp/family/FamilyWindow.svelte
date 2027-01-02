<script lang="ts">
  import { untrack } from "svelte";
  import Button from "$components/ui/button.svelte";
  import Checkbox from "$components/ui/checkbox.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import { CheckCircle2, EyeOff, RefreshCw, Smartphone, Zap } from "$components/ui/icons.js";
  import {
    familyDevices,
    familyErrorKey,
    familyState,
    forgetFamilyToken,
    loadFamily,
    planForDevice,
    type FamilyInvitation,
    type FamilyView,
  } from "$lib/webapp/family.svelte";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi.js";
  import type { Translate } from "$lib/webapp/types.js";
  import FamilyFace from "./FamilyFace.svelte";
  import FamilyForm, { type FamilyFormValue } from "./FamilyForm.svelte";
  import FamilyLink from "./FamilyLink.svelte";
  import FamilyPeople from "./FamilyPeople.svelte";

  // Every window of sharing, for the owner and for the invited person. The screens only open
  // them through `familyState.view`; the code comes with the first window (FamilyFeature).
  let {
    api,
    canChangeTariff = false,
    language = "ru",
    openLink,
    onchangetariff,
    onbuy,
    oninstall,
    onchanged,
    t,
  }: {
    api: ApiClient["api"];
    canChangeTariff?: boolean;
    language?: string;
    openLink: (url: string) => void;
    onchangetariff: () => void;
    onbuy: () => void;
    oninstall: () => void;
    /** Limits or the subscription changed: the cabinet reads them again. */
    onchanged: () => unknown;
    t: Translate;
  } = $props();

  let busy = $state(false);
  let error = $state("");
  let invitation = $state<FamilyInvitation | null>(null);
  let invitationLoading = $state(false);
  let accepted = $state(false);
  let keep = $state<number[]>([]);

  const DEAD_LINK = new Set([
    "wa_family_link_used",
    "wa_family_link_expired",
    "wa_family_own_link",
    "wa_family_already_open",
  ]);
  const member = $derived(
    familyState.members.find((item) => item.id === familyState.memberId) ?? null
  );
  const view = $derived<FamilyView>(
    // A refresh may bring that the person is gone or has accepted the link meanwhile.
    ["link", "member", "close"].includes(familyState.view) && !member
      ? "list"
      : familyState.view === "link" && member?.status !== "invited"
        ? "member"
        : familyState.view
  );
  const title = $derived.by(() => {
    if (view === "invite") return t("wa_family_invitation");
    if (view === "link") return t("wa_family_link_title", { name: member?.name ?? "" });
    if (view === "member") return member?.name ?? "";
    if (view === "close") return t("wa_family_close_title", { name: member?.name ?? "" });
    if (view === "choose") return t("wa_family_choose_action");
    if (view === "access" || view === "leave")
      return familyState.access?.owner_name
        ? t("wa_family_access_from", { name: familyState.access.owner_name })
        : t("wa_family_access");
    if (view === "incoming") return t(accepted ? "wa_family_accepted" : "wa_family_incoming");
    return t("wa_family_title");
  });
  const room = $derived.by(() => {
    const plan = familyState.plan;
    const kept = familyState.members.filter((item) => keep.includes(item.id));
    const devices = kept.reduce((sum, item) => sum + item.devices, 0);
    return Boolean(
      plan && kept.length <= plan.seats && (!plan.capacity || devices < plan.capacity)
    );
  });

  /** The same people the shop would keep by itself: those invited first, while they fit. */
  function firstThatFit(): number[] {
    const plan = familyState.plan;
    if (!plan) return [];
    let free = plan.capacity ? plan.capacity - 1 : Infinity;
    const kept: number[] = [];
    for (const item of familyState.members) {
      if (kept.length >= plan.seats || item.devices > free) continue;
      free -= item.devices;
      kept.push(item.id);
    }
    return kept;
  }

  function date(value: string | null | undefined): string {
    if (!value) return "";
    return new Intl.DateTimeFormat(language, { day: "numeric", month: "long" }).format(
      new Date(value)
    );
  }

  function show(next: FamilyView) {
    error = "";
    familyState.view = next;
  }

  async function act(
    request: () => Promise<unknown>,
    next: FamilyView | (() => void)
  ): Promise<void> {
    if (busy) return;
    busy = true;
    error = "";
    try {
      await request();
    } catch (value) {
      error = familyErrorKey(value);
      busy = false;
      // The answer usually means that the shown state is old.
      void loadFamily(api);
      return;
    }
    try {
      await Promise.all([loadFamily(api), onchanged()]);
    } catch {
      // It is done; only the fresh numbers did not come. They come with the next visit.
    }
    busy = false;
    if (typeof next === "function") next();
    else show(next);
  }

  const post = (body: unknown) => ({ method: "POST" as const, body: JSON.stringify(body) });

  function invite(value: FamilyFormValue) {
    const known = new Set(familyState.members.map((item) => item.id));
    void act(
      async () =>
        unwrap(
          await api(
            "/family/invite",
            post({ ...value, device_token: familyState.device?.token ?? null })
          )
        ),
      () => {
        familyState.device = null;
        familyState.memberId = familyState.members.find((item) => !known.has(item.id))?.id ?? 0;
        show("link");
      }
    );
  }

  const change = (value: FamilyFormValue) =>
    act(
      async () => unwrap(await api("/family/member", post({ id: familyState.memberId, ...value }))),
      "list"
    );
  const closeMember = () =>
    act(
      async () =>
        unwrap(
          await api(
            "/family/close",
            // What the owner sees: an invitation accepted a moment ago is not cancelled.
            post({ id: familyState.memberId, status: member?.status ?? null })
          )
        ),
      "list"
    );
  const settle = () =>
    act(async () => unwrap(await api("/family/keep", post({ ids: keep }))), "list");
  const leave = () => act(async () => unwrap(await api("/family/leave", post({}))), "");

  async function loadInvitation() {
    if (!familyState.token || invitationLoading) return;
    invitationLoading = true;
    error = "";
    try {
      const response = unwrap(await api("/family/invitation", post({ token: familyState.token })));
      invitation = response.invitation;
    } catch (value) {
      error = familyErrorKey(value);
      // Only a link that will never work is forgotten; after a lost connection it is tried again.
      if (DEAD_LINK.has(error)) forgetFamilyToken();
    } finally {
      invitationLoading = false;
    }
  }

  const accept = () =>
    act(
      async () => unwrap(await api("/family/accept", post({ token: familyState.token }))),
      () => {
        accepted = true;
        forgetFamilyToken();
      }
    );

  function close() {
    if (familyState.view === "incoming" && invitation?.conflict) forgetFamilyToken();
    familyState.view = "";
    familyState.device = null;
    error = "";
  }

  // The owner holds the code in front of the other person: show it when they have joined.
  $effect(() => {
    if (view !== "link") return;
    const timer = setInterval(() => {
      if (!document.hidden && !busy) void loadFamily(api);
    }, 10_000);
    return () => clearInterval(timer);
  });
  $effect(() => {
    if (familyState.view === "choose") keep = untrack(firstThatFit);
    else if (familyState.view === "incoming") untrack(() => void loadInvitation());
  });
</script>

<Dialog
  class="family-dialog"
  open={Boolean(view)}
  {title}
  closeLabel={t("wa_close")}
  focusKey={view}
  onclose={close}
>
  <div class="family-body">
    {#if (view === "list" || view === "access") && !familyState.loaded && !familyState.loadFailed}
      <p role="status">{t("wa_loading")}</p>
    {:else if view === "access" && !familyState.access}
      <p role="alert">{t("wa_family_panel_unavailable")}</p>
      <Button variant="secondary" class="wide" onclick={() => loadFamily(api)}
        >{t("wa_retry")}</Button
      >
    {:else if view === "list"}
      {#if familyState.loadFailed && !familyState.loaded}
        <p role="alert">{t("wa_family_panel_unavailable")}</p>
        <Button variant="secondary" class="wide" onclick={() => loadFamily(api)}
          >{t("wa_retry")}</Button
        >
      {:else}
        <FamilyPeople
          plan={familyState.plan}
          members={familyState.members}
          {canChangeTariff}
          oninvite={() => show("invite")}
          onopen={(item) => {
            familyState.memberId = item.id;
            show(item.status === "invited" ? "link" : "member");
          }}
          onchoose={() => show("choose")}
          onchangetariff={() => {
            close();
            onchangetariff();
          }}
          {date}
          {language}
          {t}
        />
      {/if}
    {:else if view === "invite" && familyState.plan}
      <FamilyForm
        plan={planForDevice(familyState.plan, familyState.device)}
        members={familyState.members}
        {busy}
        {language}
        submitLabel={t("wa_family_create_link")}
        onsubmit={invite}
        {t}
      >
        {#snippet extra()}{@render back("list")}{/snippet}
      </FamilyForm>
    {:else if view === "link" && member}
      <FamilyLink {member} {busy} oncancel={closeMember} {openLink} {date} {t} />
      {@render back("list")}
    {:else if view === "member" && member && familyState.plan}
      <FamilyForm
        plan={familyState.plan}
        members={familyState.members}
        {member}
        {busy}
        {language}
        submitLabel={t("wa_family_save")}
        onsubmit={change}
        {t}
      >
        {#snippet extra()}
          {@render back("list")}
          <Button
            type="button"
            variant="ghost"
            class="wide family-danger"
            onclick={() => show("close")}>{t("wa_family_close_access")}</Button
          >
        {/snippet}
      </FamilyForm>
    {:else if view === "member" && member}
      <!-- Without an active subscription there is nothing to divide, but access can be closed. -->
      <p class="family-text">{t("wa_family_owner_ended")}</p>
      {@render back("list")}
      <Button variant="ghost" class="wide family-danger" onclick={() => show("close")}
        >{t("wa_family_close_access")}</Button
      >
    {:else if view === "close" && member}
      <p class="family-text">{t("wa_family_close_hint")}</p>
      <Button variant="outline" class="wide family-danger" disabled={busy} onclick={closeMember}
        >{t("wa_family_close_access")}</Button
      >
      {@render back("member", "wa_family_keep_access")}
    {:else if view === "choose" && familyState.plan}
      <p class="family-text">
        {familyState.plan.capacity
          ? t("wa_family_choose_limit", {
              count: familyState.plan.seats,
              devices: Math.max(0, familyState.plan.capacity - 1),
            })
          : t("wa_family_choose_limit_people", { count: familyState.plan.seats })}
      </p>
      <ul class="family-pick">
        {#each familyState.members as item, order (item.id)}
          <li>
            <label>
              <FamilyFace name={item.name} index={order + 1} />
              <span>
                <strong>{item.name}</strong>
                <small>{familyDevices(t, language, item.devices)}</small>
              </span>
              <Checkbox
                checked={keep.includes(item.id)}
                onCheckedChange={(checked) =>
                  (keep = checked ? [...keep, item.id] : keep.filter((id) => id !== item.id))}
              />
            </label>
          </li>
        {/each}
      </ul>
      {#if !room}<p class="family-hint" role="status">{t("wa_family_choose_too_many")}</p>{/if}
      <Button
        variant={keep.length ? "default" : "outline"}
        class={keep.length ? "wide" : "wide family-danger"}
        disabled={busy || !room}
        onclick={settle}
        >{t(keep.length ? "wa_family_choose_save" : "wa_family_choose_nobody")}</Button
      >
    {:else if view === "access" && familyState.access}
      {#if familyState.shared?.paused}
        <p class="family-text">{t("wa_family_paused_access")}</p>
      {:else}
        <ul class="family-facts">
          <li>
            <Smartphone size={19} aria-hidden="true" />
            {familyState.access.occupied === null || familyState.access.occupied === undefined
              ? familyDevices(t, language, familyState.access.devices)
              : t("wa_family_occupied", {
                  used: familyState.access.occupied,
                  total: familyState.access.devices,
                })}
          </li>
          <li><RefreshCw size={19} aria-hidden="true" />{t("wa_family_access_renews")}</li>
        </ul>
      {/if}
      <div class="family-own">
        <strong>{t("wa_family_own_plan")}</strong>
        <p class="family-hint">{t("wa_family_own_plan_hint")}</p>
        <Button
          variant="secondary"
          class="wide"
          onclick={() => {
            close();
            onbuy();
          }}>{t("wa_family_choose_plan")}</Button
        >
      </div>
      <Button variant="ghost" class="wide family-danger" onclick={() => show("leave")}
        >{t("wa_family_leave")}</Button
      >
    {:else if view === "leave"}
      <p class="family-text">{t("wa_family_leave_hint")}</p>
      <Button variant="outline" class="wide family-danger" disabled={busy} onclick={leave}
        >{t("wa_family_leave")}</Button
      >
      {@render back("access", "wa_family_keep_access")}
    {:else if view === "incoming"}
      {#if accepted}
        <div class="family-hello is-done">
          <CheckCircle2 size={44} aria-hidden="true" />
          <p class="family-text">{t("wa_family_accepted_hint")}</p>
        </div>
        <Button
          class="wide"
          onclick={() => {
            close();
            oninstall();
          }}>{t("wa_family_install")}</Button
        >
      {:else if invitation}
        <div class="family-hello">
          <FamilyFace name={invitation.owner_name || "?"} index={0} size={64} />
          <p class="family-lead">
            {invitation.owner_name
              ? t("wa_family_shares", { name: invitation.owner_name })
              : t("wa_family_shares_unnamed")}
          </p>
        </div>
        {#if invitation.conflict}
          <p class="family-text">
            {t(`wa_${invitation.conflict}`)}
            {#if invitation.own_subscription_ends_at}
              {t("wa_family_own_until", { date: date(invitation.own_subscription_ends_at) })}
            {/if}
          </p>
          <Button class="wide" onclick={close}>{t("wa_close")}</Button>
        {:else}
          <ul class="family-facts">
            <li>
              <Smartphone size={19} aria-hidden="true" />{familyDevices(
                t,
                language,
                invitation.devices
              )}
            </li>
            <li><Zap size={19} aria-hidden="true" />{t("wa_family_free")}</li>
            <li><EyeOff size={19} aria-hidden="true" />{t("wa_family_private")}</li>
          </ul>
          <Button class="wide" disabled={busy} onclick={accept}>{t("wa_family_accept")}</Button>
          <Button variant="ghost" class="wide" onclick={close}>{t("wa_family_later")}</Button>
        {/if}
      {:else if invitationLoading}
        <p role="status">{t("wa_loading")}</p>
      {:else if familyState.token}
        <Button variant="secondary" class="wide" onclick={loadInvitation}>{t("wa_retry")}</Button>
      {/if}
    {/if}
    {#if error}<p class="family-error" role="alert">{t(error)}</p>{/if}
  </div>
</Dialog>

{#snippet back(to: FamilyView, label = "wa_back")}
  <Button type="button" variant="secondary" class="wide" onclick={() => show(to)}>{t(label)}</Button
  >
{/snippet}

<style>
  .family-body {
    display: grid;
    min-width: 0;
    gap: 16px;
  }
  .family-body > p,
  .family-hello p,
  .family-own p {
    margin: 0;
  }
  .family-text {
    line-height: 1.5;
  }
  .family-hint {
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
  .family-error {
    color: var(--danger);
    line-height: 1.45;
  }
  .family-hello {
    display: grid;
    justify-items: center;
    gap: 12px;
    text-align: center;
  }
  .family-hello.is-done {
    color: var(--success);
  }
  .family-hello.is-done p {
    color: var(--text);
  }
  .family-lead {
    font-size: 18px;
    font-weight: 700;
    line-height: 1.3;
  }
  .family-own {
    display: grid;
    padding: 14px;
    gap: 6px;
    border: 1px solid var(--border);
    border-radius: var(--radius-inner, 12px);
  }
  .family-own :global(.btn) {
    margin-top: 6px;
  }
  ul {
    display: grid;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .family-facts {
    gap: 12px;
  }
  .family-facts li {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    line-height: 1.4;
  }
  .family-facts :global(svg) {
    flex: none;
    color: var(--accent);
  }
  .family-pick li + li {
    border-top: 1px solid var(--border);
  }
  .family-pick label {
    display: flex;
    align-items: center;
    min-height: 62px;
    gap: 12px;
    cursor: pointer;
  }
  .family-pick span {
    display: grid;
    flex: 1;
    min-width: 0;
    gap: 2px;
  }
  .family-pick strong {
    overflow-wrap: anywhere;
  }
  .family-pick small {
    color: var(--muted);
    font-size: 13px;
  }
  .family-body :global(.family-danger) {
    color: var(--danger);
  }
</style>
