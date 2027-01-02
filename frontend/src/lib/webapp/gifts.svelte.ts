import type { components } from "$lib/api/openapi.generated.js";
import type { PendingPaymentView } from "$lib/webapp/types.js";
import { cameByLink, dropArrivalLink, isArrivalToken, linkedArrivalToken } from "./arrivalLinks.js";
import { GIFT_STORAGE_KEY as STORAGE_KEY } from "./session.js";

export type GiftView = components["schemas"]["GiftView"];
/** A gift as the person who has its link sees it, signed in or not. */
export type GiftPreview = components["schemas"]["GiftPreviewView"];
const QUEUE_KEY = "minishop.savedGifts";
function savedTokens(): string[] {
  const raw: unknown = JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]");
  return Array.isArray(raw) ? raw.filter(isArrivalToken) : [];
}

function readGiftToken(): { token: string; entryIntent: boolean } {
  if (typeof window === "undefined") return { token: "", entryIntent: false };
  const linked = linkedArrivalToken("gift");
  try {
    const saved = savedTokens();
    const previous = localStorage.getItem(STORAGE_KEY) || "";
    const token = linked || previous || saved[0] || "";
    if (!isArrivalToken(token)) return { token: "", entryIntent: false };
    localStorage.setItem(STORAGE_KEY, token);
    localStorage.setItem(
      QUEUE_KEY,
      JSON.stringify([...new Set([token, ...saved, previous].filter(isArrivalToken))])
    );
    return { token, entryIntent: cameByLink("gift", token, Boolean(linked)) };
  } catch {
    return { token: linked, entryIntent: Boolean(linked) };
  }
}

const initialGift = readGiftToken();
export const giftState = $state({
  token: initialGift.token,
  entryIntent: initialGift.entryIntent,
  open: false,
  purchaseRequested: false,
  enabled: false,
  revision: 0,
  gifts: [] as GiftView[],
  loading: false,
  error: "",
  pending: null as PendingPaymentView | null,
  receiptId: 0,
  recipientEmail: "",
  showSender: false,
});

export function forgetGift(): void {
  const consumed = giftState.token;
  giftState.token = "";
  giftState.entryIntent = false;
  try {
    const remaining = savedTokens().filter((token) => token !== consumed);
    localStorage.setItem(QUEUE_KEY, JSON.stringify(remaining));
    localStorage.removeItem(STORAGE_KEY);
    giftState.token = remaining[0] || "";
  } catch {
    /* Storage may be unavailable in private browsing. */
  }
  dropArrivalLink("gift");
}
