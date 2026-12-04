import type { components } from "$lib/api/openapi.generated.js";

type GiveawayStatus = components["schemas"]["GiveawayStatusOut"];
type AdminGiveawayOverview = components["schemas"]["AdminGiveawayOverviewOut"];

let demoJoined = true;

function buildDemoStatus(joinState: GiveawayStatus["join_state"] = null): GiveawayStatus {
  const joined = demoJoined;
  return {
    enabled: true,
    slug: "giveaway-ym",
    joined,
    joined_at: joined ? "2026-05-02T09:00:00Z" : null,
    channel_required: true,
    channel_verified: joined ? true : null,
    channel_url: "https://t.me/example_channel",
    telegram_linked: true,
    has_active_access: true,
    active_access_status: "paid",
    eligible: joined,
    base_tickets: joined ? 1 : 0,
    payment_qualified: true,
    payment_tickets: joined ? 3 : 0,
    qualified_referrals_count: 1,
    referral_tickets: joined ? 2 : 0,
    total_tickets: joined ? 6 : 0,
    starts_at: "2026-05-01T00:00:00Z",
    ends_at: "2026-05-15T23:59:59Z",
    min_payment_rub: 199,
    min_payment_xtr: 200,
    join_state: joinState,
  };
}

function buildAdminOverview(): AdminGiveawayOverview {
  return {
    enabled: true,
    slug: "giveaway-ym",
    channel_required: true,
    channel_url: "https://t.me/example_channel",
    starts_at: "2026-05-01T00:00:00Z",
    ends_at: "2026-05-15T23:59:59Z",
    min_payment_rub: 199,
    min_payment_xtr: 200,
    confirmations_total: 2,
    eligible_participants: 2,
    disqualified_participants: 0,
    total_tickets: 7,
    payment_bonuses_count: 1,
    qualified_referrals_total: 1,
    participants: [
      {
        user_id: 1001,
        telegram_id: 100001,
        username: "alice_demo",
        masked_participant: "@al***mo",
        joined_at: "2026-05-02T09:00:00Z",
        active_access_status: "paid",
        channel_verified: true,
        eligible: true,
        disqualification_reason: "",
        base_tickets: 1,
        payment_tickets: 3,
        qualifying_payment_id: 501,
        referral_tickets: 2,
        qualified_referrals_count: 1,
        total_tickets: 6,
        ticket_from: 1,
        ticket_to: 6,
      },
      {
        user_id: 1002,
        telegram_id: 100002,
        username: "bob_demo",
        masked_participant: "@bo***mo",
        joined_at: "2026-05-03T12:15:00Z",
        active_access_status: "trial",
        channel_verified: true,
        eligible: true,
        disqualification_reason: "",
        base_tickets: 1,
        payment_tickets: 0,
        qualifying_payment_id: null,
        referral_tickets: 0,
        qualified_referrals_count: 0,
        total_tickets: 1,
        ticket_from: 7,
        ticket_to: 7,
      },
    ],
  };
}

export function giveawayDemoResponse(cleanPath: string, options: RequestInit): unknown {
  const method = String(options?.method || "GET").toUpperCase();
  if (cleanPath === "/giveaway/status" && method === "GET") {
    return { ok: true, giveaway: buildDemoStatus() };
  }
  if (cleanPath === "/giveaway/join" && method === "POST") {
    const already = demoJoined;
    demoJoined = true;
    return { ok: true, giveaway: buildDemoStatus(already ? "already_joined" : "joined") };
  }
  if (cleanPath === "/admin/giveaway" && method === "GET") {
    return { ok: true, giveaway: buildAdminOverview() };
  }
  return undefined;
}
