<script lang="ts">
  import { onMount } from "svelte";
  import { ScreenHeading } from "$components/patterns/webapp/index.js";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import { Users } from "$components/ui/icons.js";
  import {
    familyState,
    inviteStop,
    startInvitation,
    type FamilyMember,
    type FamilyView,
  } from "$lib/webapp/family.svelte";
  import type { Translate, VoidAction } from "$lib/webapp/types.js";
  import FamilyAccess from "../family/FamilyAccess.svelte";
  import FamilyPeople from "../family/FamilyPeople.svelte";
  import FamilyStory from "../family/FamilyStory.svelte";
  import FamilyWaiting from "../family/FamilyWaiting.svelte";

  // Sharing has a page of its own, so a button of a message can lead to it. It explains itself
  // to an owner without people, lists them to one who has some, and tells an invited person
  // whose subscription it is. Forms and questions open over it (FamilyWindow).
  let {
    canChangeTariff = false,
    devicesEnabled = true,
    goDevices,
    goHome,
    openInstall,
    openPayment,
    openTariffChange,
    language,
    t,
  }: {
    canChangeTariff?: boolean;
    /** The shop may have no screen of devices. */
    devicesEnabled?: boolean;
    goDevices: VoidAction;
    goHome: VoidAction;
    openInstall: VoidAction;
    openPayment: VoidAction;
    openTariffChange: VoidAction;
    language: string;
    t: Translate;
  } = $props();

  const reload = () => (familyState.visits += 1);
  onMount(reload);

  const { access, members, active, plan, offer, excess, enabled, loaded, loadFailed } =
    $derived(familyState);
  const stop = $derived(inviteStop());
  /** Back to the screen with the way here: an invited person has it at home. */
  const goBack = $derived(devicesEnabled && !familyState.shared ? goDevices : goHome);
  /** The invitation this person put off: it is here until it is taken or refused. */
  const waiting = $derived(Boolean(familyState.token));
  /** Worth telling about only while there are places: here or on a tariff to move to. */
  const story = $derived(!access && !members.length && enabled && Boolean(plan?.seats || offer));

  function open(view: FamilyView, member: FamilyMember) {
    familyState.memberId = member.id;
    familyState.view = view;
  }
  function date(value: string | null | undefined): string {
    if (!value) return "";
    return new Intl.DateTimeFormat(language || undefined, {
      day: "numeric",
      month: "long",
    }).format(new Date(value));
  }
</script>

<main class="content with-nav family-screen">
  <Card>
    <ScreenHeading
      title={t(access ? "wa_family_access" : "wa_family_title")}
      back={{ label: t("wa_back"), onclick: goBack }}
    >
      {#snippet icon()}<Users />{/snippet}
    </ScreenHeading>
  </Card>

  {#if waiting}
    <FamilyWaiting {t} />
  {/if}

  {#if !loaded && loadFailed}
    <Card class="family-plain">
      <p role="alert">{t("wa_family_failed")}</p>
      <Button variant="secondary" class="wide" onclick={reload}>{t("wa_retry")}</Button>
    </Card>
  {:else if !loaded}
    <Card class="family-plain">
      <div class="family-pending" role="status" aria-label={t("wa_loading")}>
        <Skeleton variant="title" /><Skeleton variant="line" /><Skeleton variant="short" />
      </div>
    </Card>
  {:else}
    {#if access}
      <FamilyAccess
        {access}
        paused={familyState.shared?.paused}
        oninstall={openInstall}
        onbuy={openPayment}
        onleave={() => (familyState.view = "leave")}
        {language}
        {t}
      />
    {/if}
    {#if members.length}
      <FamilyPeople
        {plan}
        {active}
        {offer}
        {excess}
        {members}
        {stop}
        {canChangeTariff}
        oninvite={() => startInvitation()}
        onopen={(member) => open(member.status === "invited" ? "link" : "member", member)}
        onremove={(member) => open("close", member)}
        onchangetariff={openTariffChange}
        onbuy={openPayment}
        {date}
        {language}
        {t}
      />
    {:else if story}
      <FamilyStory
        {plan}
        {offer}
        {stop}
        {canChangeTariff}
        oninvite={() => startInvitation()}
        ondevices={devicesEnabled ? goDevices : undefined}
        onchangetariff={openTariffChange}
        onbuy={openPayment}
        {language}
        {t}
      />
    {:else if !access}
      <!-- The button of an old message may lead here after the shop has stopped sharing. -->
      <Card class="family-plain">
        <h2>{t("wa_family_off_title")}</h2>
        <p>
          {enabled && plan
            ? t("wa_family_no_places", { tariff: plan.tariff_title })
            : t("wa_family_off_hint")}
        </p>
        <Button class="wide" onclick={goHome}>{t("wa_arrival_go_home")}</Button>
      </Card>
    {/if}
  {/if}
</main>

<style>
  .family-screen :global(.card.family-plain),
  .family-pending {
    display: grid;
    min-width: 0;
    gap: 14px;
  }
  h2,
  p {
    margin: 0;
  }
  h2 {
    font-size: 16px;
    font-weight: 700;
  }
  p {
    line-height: 1.5;
  }
</style>
