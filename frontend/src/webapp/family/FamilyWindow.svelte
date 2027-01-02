<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import {
    familyErrorKey,
    familyState,
    loadFamily,
    planForDevice,
    type FamilyView,
  } from "$lib/webapp/family.svelte";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi.js";
  import type { Translate } from "$lib/webapp/types.js";
  import FamilyForm, { type FamilyFormValue } from "./FamilyForm.svelte";
  import FamilyLink from "./FamilyLink.svelte";

  // The forms and questions of sharing, over the screen they were opened from. A screen opens
  // them through `familyState.view`; the code comes with the first one (FamilyFeature).
  let {
    api,
    language = "ru",
    openLink,
    onchanged,
    onleft,
    t,
  }: {
    api: ApiClient["api"];
    language?: string;
    openLink: (url: string) => void;
    /** Limits or the subscription changed: the cabinet reads them again. */
    onchanged: () => unknown;
    /** The person left somebody's subscription: its page has nothing more for them. */
    onleft: () => void;
    t: Translate;
  } = $props();

  let busy = $state(false);
  let error = $state("");
  /** An answer that comes after its window was closed must not touch the next one. */
  let opened = 0;
  /** A question asked from the list goes back to the list, one from the form to the form. */
  let asked = $state<FamilyView>("");

  const member = $derived(
    familyState.members.find((item) => item.id === familyState.memberId) ?? null
  );
  const view = $derived<FamilyView>(
    // A refresh may bring that the person is gone or has accepted the link meanwhile.
    ["link", "member", "close"].includes(familyState.view) && !member
      ? ""
      : familyState.view === "link" && member?.status !== "invited"
        ? "member"
        : familyState.view
  );
  const title = $derived.by(() => {
    if (view === "invite") return t("wa_family_invitation");
    if (view === "link") return t("wa_family_link_title", { name: member?.name ?? "" });
    if (view === "member") return member?.name ?? "";
    if (view === "close") return t("wa_family_close_title", { name: member?.name ?? "" });
    return view ? t("wa_family_leave_title") : "";
  });

  function date(value: string | null | undefined): string {
    if (!value) return "";
    return new Intl.DateTimeFormat(language, { day: "numeric", month: "long" }).format(
      new Date(value)
    );
  }

  function show(next: FamilyView) {
    error = "";
    if (!next) asked = "";
    familyState.view = next;
  }

  async function act(
    request: () => Promise<unknown>,
    next: FamilyView | (() => void)
  ): Promise<void> {
    if (busy) return;
    const window = opened;
    busy = true;
    error = "";
    try {
      await request();
    } catch (value) {
      if (window === opened) error = familyErrorKey(value);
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
    if (window !== opened) return;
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
      ""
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
      ""
    );
  const leave = () =>
    act(
      async () => unwrap(await api("/family/leave", post({}))),
      () => {
        show("");
        onleft();
      }
    );

  function close() {
    opened += 1;
    familyState.view = "";
    familyState.device = null;
    asked = "";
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
    {#if view === "invite" && familyState.plan}
      <FamilyForm
        plan={planForDevice(familyState.plan, familyState.members, familyState.device)}
        members={familyState.members}
        {busy}
        {language}
        deviceName={familyState.device?.name ?? ""}
        submitLabel={t("wa_family_create_link")}
        onsubmit={invite}
        {t}
      />
    {:else if view === "link" && member}
      <FamilyLink {member} {busy} oncancel={closeMember} {openLink} {date} {t} />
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
        {#snippet extra()}{@render closing("button")}{/snippet}
      </FamilyForm>
    {:else if view === "member" && member}
      <!-- Without a plan there is nothing to divide, but access can be closed. -->
      <p class="family-text">
        {t(familyState.active ? "wa_family_frozen" : "wa_family_owner_ended")}
      </p>
      {@render closing()}
    {:else if view === "close" && member}
      <p class="family-text">
        {t(member.status === "invited" ? "wa_family_close_link_hint" : "wa_family_close_hint")}
        {#if familyState.plan?.capacity}{t("wa_family_close_places")}{/if}
      </p>
      <Button variant="outline" class="wide family-danger" disabled={busy} onclick={closeMember}
        >{t("wa_family_close_access")}</Button
      >
      {@render back(asked)}
    {:else if view === "leave"}
      <p class="family-text">{t("wa_family_leave_hint")}</p>
      <Button variant="outline" class="wide family-danger" disabled={busy} onclick={leave}
        >{t("wa_family_leave")}</Button
      >
      {@render back("")}
    {/if}
    {#if error}<p class="family-error" role="alert">{t(error)}</p>{/if}
  </div>
</Dialog>

{#snippet closing(type?: "button")}
  <Button
    {type}
    variant="ghost"
    class="wide family-danger"
    onclick={() => {
      asked = "member";
      show("close");
    }}>{t("wa_family_close_access")}</Button
  >
{/snippet}

{#snippet back(to: FamilyView)}
  <Button type="button" variant="secondary" class="wide" onclick={() => (to ? show(to) : close())}
    >{t("wa_family_keep_access")}</Button
  >
{/snippet}

<style>
  .family-body {
    display: grid;
    min-width: 0;
    gap: 16px;
  }
  .family-body > p {
    margin: 0;
  }
  .family-text {
    line-height: 1.5;
  }
  .family-error {
    color: var(--danger);
    line-height: 1.45;
  }
  .family-body :global(.family-danger) {
    color: var(--danger);
  }
</style>
