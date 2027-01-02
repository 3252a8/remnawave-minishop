import type { TranslateFn } from "$lib/admin/stores/usersStoreState";

type Kind = "referral" | "partner" | "family";

/** The connection and what the other person is in it, seen from the selected user. */
export function relationshipText(at: TranslateFn, kind: Kind, outgoing: boolean): string {
  if (kind === "family")
    return [
      at("relationships_family", {}, "Shared subscription"),
      outgoing
        ? at("relationships_family_outgoing", {}, "Uses the subscription")
        : at("relationships_family_incoming", {}, "Shares the subscription"),
    ].join(" · ");
  return [
    kind === "partner"
      ? at("relationships_partner", {}, "Partner")
      : at("relationships_referral", {}, "Referral"),
    outgoing
      ? at("relationships_outgoing", {}, "Invited")
      : at("relationships_incoming", {}, "Invited by"),
  ].join(" · ");
}
