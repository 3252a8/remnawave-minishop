<script lang="ts">
  import {
    CheckCircle2,
    Clock,
    EyeOff,
    Gauge,
    Gift,
    Link2,
    Smartphone,
    Zap,
  } from "$components/ui/icons.js";
  import { arrivalState, arrivalStop } from "$lib/webapp/arrival.svelte";
  import { familyDevices, sentence } from "$lib/webapp/family.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import FamilyFace from "../family/FamilyFace.svelte";
  import { giftFacts, giftTerm } from "../gifts/giftsView";
  import ArrivalIntro, { type ArrivalFact } from "./ArrivalIntro.svelte";

  // The words and the picture of the link that is open now, by its kind and its state.
  let {
    guest = false,
    language,
    t,
  }: { guest?: boolean; language: string; t: Translate } = $props();

  const kind = $derived(arrivalState.current?.kind ?? "family");
  const { invitation, gift, accepted, loaded } = $derived(arrivalState);
  const stop = $derived(arrivalStop());
  // The link is saved: without an answer a guest is told what it is, and signs in all the same.
  const problem = $derived(guest && stop?.retry ? null : stop);
  const owner = $derived(invitation?.owner_name ?? "");
  const own = $derived(problem?.key === "wa_family_own_link" || problem?.key === "wa_gift_own");

  /** Nothing can be taken by this link any more. */
  const off = $derived(Boolean(problem?.dead) && !own && problem?.key !== "wa_family_already_open");

  const title = $derived.by(() => {
    if (accepted) return t(kind === "gift" ? "wa_gift_activated_title" : "wa_family_accepted");
    if (own) return t("wa_arrival_own_link");
    if (problem?.key === "wa_family_already_open") return t("wa_arrival_already_open");
    if (problem?.key === "wa_gift_used") return t("wa_arrival_gift_used");
    if (problem?.dead) return t("wa_arrival_link_failed");
    if (kind === "gift")
      return gift?.sender_name
        ? t("wa_gift_received_from", { name: gift.sender_name })
        : t("wa_gift_received_title");
    return owner ? t("wa_family_shares", { name: owner }) : t("wa_family_shares_unnamed");
  });
  const lead = $derived.by(() => {
    if (accepted)
      return t(kind === "gift" ? "wa_gift_activated_description" : "wa_family_accepted_hint");
    if (problem) {
      // The same link opened again after signing out: it did its work, the way on is to sign in.
      if (guest && problem.key === "wa_gift_used") return t("wa_gift_used_guest");
      if (guest && problem.key === "wa_family_link_used") return t("wa_family_link_used_guest");
      const until = invitation?.own_subscription_ends_at;
      return [
        t(problem.key),
        ...(until ? [t("wa_family_own_until", { date: date(until) })] : []),
      ].join(" ");
    }
    if (kind === "gift") return t(guest ? "wa_arrival_gift_guest" : "wa_arrival_gift_lead");
    return t(guest ? "wa_family_login_hint" : "wa_arrival_family_lead");
  });
  const facts = $derived.by((): ArrivalFact[] => {
    if (kind === "gift") {
      if (!gift || (problem?.dead && !own)) return [];
      return [
        {
          icon: Gift,
          strong: gift.tariff_title || t("wa_subscription_title"),
          text: t("wa_arrival_gift_term", { term: giftTerm(gift, t, language) }),
        },
        ...giftFacts(gift, t, language).map(({ icon, text }) => ({ icon, text })),
        ...(gift.extends_subscription && !accepted
          ? [{ icon: Clock, text: t("wa_gift_extension_note") }]
          : []),
      ];
    }
    if (!invitation || accepted || problem) return [];
    return [
      { icon: Smartphone, text: sentence(familyDevices(t, language, invitation.devices)) },
      ...(invitation.shares_traffic ? [{ icon: Gauge, text: t("wa_family_access_traffic") }] : []),
      { icon: Zap, text: t("wa_family_free") },
      { icon: EyeOff, text: t("wa_family_private") },
    ];
  });

  function date(value: string): string {
    return new Intl.DateTimeFormat(language || undefined, {
      day: "numeric",
      month: "long",
    }).format(new Date(value));
  }
</script>

<ArrivalIntro {title} {lead} {facts} loading={!loaded}>
  {#snippet picture()}
    {#if accepted}
      <span class="arrival-sign is-done"><CheckCircle2 size={36} aria-hidden="true" /></span>
    {:else if kind === "family" && invitation}
      <FamilyFace
        name={owner || "?"}
        avatar={invitation.owner_avatar_url ?? ""}
        index={0}
        size={84}
      />
    {:else if kind === "family"}
      <span class={["arrival-sign", { "is-off": off }]}><Link2 size={34} aria-hidden="true" /></span
      >
    {:else}
      <span class={["arrival-sign", { "is-off": off }]}><Gift size={36} aria-hidden="true" /></span>
    {/if}
  {/snippet}
</ArrivalIntro>

<style>
  .arrival-sign {
    display: grid;
    width: 84px;
    height: 84px;
    place-items: center;
    border-radius: 999px;
    background: color-mix(in srgb, var(--accent) 14%, transparent);
    color: var(--accent);
  }
  .arrival-sign.is-done {
    background: color-mix(in srgb, var(--success) 14%, transparent);
    color: var(--success);
  }
  .arrival-sign.is-off {
    background: var(--surface-muted);
    color: var(--muted);
  }
</style>
