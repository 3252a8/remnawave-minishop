// The button of a home banner as the editor holds it, and as the API stores it.

export type BannerActionDraft = {
  kind: "" | "checkout_promo";
  promoCode: string;
  hideUnavailable: boolean;
};

type StoredAction = {
  kind: "checkout_promo";
  promo_code: string;
  hide_unavailable?: boolean;
} | null;

export const NO_BANNER_ACTION: BannerActionDraft = {
  kind: "",
  promoCode: "",
  hideUnavailable: true,
};

export function bannerActionDraft(action: StoredAction | undefined): BannerActionDraft {
  if (!action) return { ...NO_BANNER_ACTION };
  return {
    kind: action.kind,
    promoCode: action.promo_code,
    hideUnavailable: action.hide_unavailable !== false,
  };
}

export function bannerActionBody(draft: BannerActionDraft): StoredAction {
  const code = draft.promoCode.trim();
  if (!draft.kind || !code) return null;
  return { kind: draft.kind, promo_code: code, hide_unavailable: draft.hideUnavailable };
}

/** Why the button cannot be saved yet, as an admin locale key without its prefix. */
export function bannerActionProblem(
  draft: BannerActionDraft,
  texts: Record<string, { title: string; button?: string }>
): string {
  if (!draft.kind) return "";
  if (!draft.promoCode.trim()) return "banners_action_code_required";
  const unlabeled = Object.values(texts).some(
    (text) => text.title.trim() && !String(text.button || "").trim()
  );
  return unlabeled ? "banners_action_button_required" : "";
}

/** The admin locale key for a save refusal of the banner's code, if it is one. */
export function bannerPromoErrorKey(code: unknown): string {
  const match = /^banner_promo_(not_found|personal|plugin|not_checkout)$/.exec(String(code || ""));
  return match ? `banners_code_${match[1]}` : "";
}
