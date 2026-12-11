import type { LoadDataOptions } from "../dataClient";
import type { ApiClient, PostPayload, TrialActivateResponse } from "../publicApi";
import {
  buildPromoApplyPath,
  buildPromoStatusPath,
  buildReferralWelcomeBonusClaimPath,
  buildTrialActivatePath,
  unwrap,
} from "../publicApi";
import { formatPromoBalanceAmount, formatPromoEffectSummary } from "../promoEffectSummary.js";
import {
  formatPromoTariffSuccess,
  promoTariffPreviewFromPayload,
  type PromoTariffPreview,
} from "../promoTariffPreview.js";
import { failedRequestEnvelope, requestErrorMessage } from "../requestErrors.js";
import type { TermUnitLabel } from "../types.js";
import { createTrialCaptchaStore, type TrialCaptchaStore } from "./trialCaptchaStore.svelte.js";

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type MaybeRecord = Record<string, unknown>;
export type PromoDeeplinkStatus =
  "" | "confirm_tariff" | "activated" | "already_used" | "invalid" | "error";
export type PromoDeeplinkContext = { modalOpened?: boolean };
export type ActionsState = {
  trialCaptcha: TrialCaptchaStore;
  promoCode: string;
  promoBusy: boolean;
  promoStatus: string;
  promoIsError: boolean;
  promoFieldError: string;
  promoCheckoutCode: string;
  promoCheckoutSummary: string;
  promoDeeplinkOpen: boolean;
  promoDeeplinkStatus: PromoDeeplinkStatus;
  promoDeeplinkCode: string;
  promoDeeplinkMessage: string;
  promoDeeplinkEffectSummary: string;
  promoDeeplinkTariffPreview: PromoTariffPreview | null;
  trialBusy: boolean;
  trialActivationResult: Extract<TrialActivateResponse, { ok: true }> | null;
  trialActivationError: string;
};
type ActionsStoreDeps = {
  api: ApiClient["api"];
  t: Translate;
  showToast: (message: string) => void;
  loadData: (options?: LoadDataOptions & Record<string, unknown>) => Promise<unknown>;
  maybeShowActivationSuccessDialog: (context?: Record<string, unknown>) => Promise<boolean>;
  termUnitLabel: TermUnitLabel;
  /** The reader's language, for dates the cabinet formats itself. */
  currentLang?: () => string;
  startCheckoutPromo?: (code: string, options?: CheckoutPromoOptions) => void;
  prefillCheckoutPromo?: (code: string) => void;
};
/** planId: the checkout plan to open (a banner's offer); otherwise checkout's usual choice. */
export type CheckoutPromoOptions = { planId?: string | null };
export type ActionsStore = ActionsState & {
  setPromoCode(value: string): void;
  setPromoFieldError(value: string): void;
  clearPromoFieldError(): void;
  applyPromo(): Promise<void>;
  openPromoCheckout(): void;
  handlePromoDeeplink(code: string, context?: PromoDeeplinkContext): Promise<void>;
  /** Opens checkout with the code applied, on the given plan when there is one. */
  openCheckoutWithPromo(code: string, planId?: string | null): void;
  closePromoDeeplink(): void;
  saveRewardChoice(choice: "days" | "balance"): Promise<boolean>;
  confirmTariffUpgrade(): Promise<void>;
  claimReferralWelcomeBonus(): Promise<void>;
  activateTrial(): Promise<void>;
};

function asRecord(value: unknown): MaybeRecord {
  return value && typeof value === "object" ? (value as MaybeRecord) : {};
}

function stringField(value: unknown): string {
  return typeof value === "string" ? value : "";
}

/** Trial refusals whose `message` the server already wrote in the reader's language. */
const TRIAL_TRANSLATED_CODES = [
  "trial_feature_disabled",
  "trial_already_had_subscription_or_trial",
  "user_not_found_for_trial",
  "trial_activation_failed",
  "trial_activation_failed_db",
  "trial_activation_failed_panel_link",
  "trial_activation_failed_panel_update",
  "trial_captcha_required",
  "trial_captcha_unavailable",
  "trial_captcha_rate_limited",
  "trial_captcha_expired",
  "trial_captcha_invalid",
] as const;

/** A refused code: only this 4xx reply carries text the server translated for the reader. */
const PROMO_REFUSED_CODE = "promo_apply_failed";

export function createActionsStore({
  api,
  t,
  showToast,
  loadData,
  maybeShowActivationSuccessDialog,
  termUnitLabel,
  currentLang = () => "ru",
  startCheckoutPromo = () => {},
  prefillCheckoutPromo = () => {},
}: ActionsStoreDeps) {
  const state = $state<ActionsStore>({
    trialCaptcha: createTrialCaptchaStore(api, t),
    promoCode: "",
    promoBusy: false,
    promoStatus: "",
    promoIsError: false,
    promoFieldError: "",
    promoCheckoutCode: "",
    promoCheckoutSummary: "",
    promoDeeplinkOpen: false,
    promoDeeplinkStatus: "",
    promoDeeplinkCode: "",
    promoDeeplinkMessage: "",
    promoDeeplinkEffectSummary: "",
    promoDeeplinkTariffPreview: null,
    trialBusy: false,
    trialActivationResult: null,
    trialActivationError: "",
    setPromoCode,
    setPromoFieldError,
    clearPromoFieldError,
    applyPromo,
    openPromoCheckout,
    handlePromoDeeplink,
    openCheckoutWithPromo,
    closePromoDeeplink,
    saveRewardChoice,
    confirmTariffUpgrade,
    claimReferralWelcomeBonus,
    activateTrial,
  });

  function setPromoCode(value: string) {
    state.promoCode = value;
    state.promoStatus = "";
    state.promoIsError = false;
    state.promoFieldError = "";
    state.promoCheckoutCode = "";
    state.promoCheckoutSummary = "";
  }

  function setPromoFieldError(value: string) {
    state.promoFieldError = value;
  }

  function clearPromoFieldError() {
    setPromoFieldError("");
  }

  function trialActivationFailureMessage(error: unknown) {
    const errorRecord = failedRequestEnvelope(error);
    if (errorRecord.error === "trial_oauth_required" || errorRecord.message === "oauth_required") {
      return t(
        "wa_trial_oauth_required_error",
        {},
        "Link Telegram or another login provider to activate the trial."
      );
    }
    if (
      errorRecord.error === "trial_telegram_required" ||
      errorRecord.message === "telegram_required" ||
      errorRecord.message === "disposable_email"
    ) {
      return t("wa_trial_telegram_required_error", {}, "Link Telegram to activate the trial.");
    }
    return requestErrorMessage(error, t, {
      fallbackKey: "wa_trial_activation_failed",
      translatedCodes: TRIAL_TRANSLATED_CODES,
    });
  }

  function referralWelcomeFailureMessage(error: unknown) {
    const errorRecord = failedRequestEnvelope(error);
    if (
      errorRecord.error === "referral_welcome_telegram_required" ||
      errorRecord.message === "telegram_required" ||
      errorRecord.message === "disposable_email"
    ) {
      return t(
        "wa_referral_welcome_telegram_required_error",
        {},
        "Link Telegram to claim the referral bonus."
      );
    }
    return requestErrorMessage(error, t, { fallbackKey: "wa_referral_welcome_claim_failed" });
  }

  function promoFailureMessage(error: unknown) {
    // A server failure (5xx) repeats the code with English text, so it is not trusted.
    const refused = !(error instanceof Error);
    return requestErrorMessage(error, t, {
      fallbackKey: "wa_promo_activation_failed",
      translatedCodes: refused ? [PROMO_REFUSED_CODE] : [],
    });
  }

  async function applyPromo() {
    const code = state.promoCode.trim();
    if (!code) {
      setPromoFieldError(t("wa_promo_enter"));
      return;
    }
    state.promoFieldError = "";
    state.promoBusy = true;
    state.promoStatus = "";
    state.promoCheckoutCode = "";
    state.promoCheckoutSummary = "";
    try {
      const payload: PostPayload<"/api/promo/apply"> = { code };
      const response = await api(buildPromoApplyPath(), {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const responsePayload = unwrap(response);
      const payloadRecord = asRecord(responsePayload);
      if (showTariffPreview(payloadRecord, code)) return;
      if (payloadRecord.requires_checkout === true) {
        const summary = formatPromoEffectSummary(payloadRecord, { t, termUnitLabel });
        state.promoCheckoutCode = stringField(payloadRecord.code) || code;
        state.promoCheckoutSummary = summary;
        state.promoStatus =
          summary || t("wa_promo_requires_checkout", {}, "Apply this code at checkout.");
        state.promoIsError = false;
        startCheckoutPromo(state.promoCheckoutCode);
        return;
      }
      state.promoCode = "";
      const endDateText = stringField(payloadRecord.end_date_text);
      const balanceAmount = formatPromoBalanceAmount(payloadRecord, currentLang());
      state.promoStatus = balanceAmount
        ? t("wa_promo_balance_credited", { amount: balanceAmount })
        : payloadRecord.target_tariff_key
          ? formatPromoTariffSuccess(payloadRecord, t, currentLang())
          : endDateText
            ? t("wa_promo_activated_until", { date: endDateText })
            : t("wa_promo_activated");
      state.promoIsError = false;
      await loadData({ fresh: true });
    } catch (error: unknown) {
      const message = promoFailureMessage(error);
      state.promoStatus = message;
      state.promoIsError = true;
      state.promoFieldError = message;
    } finally {
      state.promoBusy = false;
    }
  }

  function openPromoCheckout() {
    const code = String(state.promoCheckoutCode || state.promoCode || "").trim();
    if (!code) return;
    startCheckoutPromo(code);
  }

  let previewTarget = "";

  function showTariffPreview(payload: Record<string, unknown>, code: string) {
    if (!payload.requires_confirmation) return false;
    previewTarget = stringField(payload.target_tariff_key);
    openPromoDeeplinkDialog(
      "confirm_tariff",
      code,
      stringField(payload.message),
      "",
      promoTariffPreviewFromPayload(payload)
    );
    return true;
  }

  async function confirmTariffUpgrade() {
    if (state.promoBusy || !previewTarget || state.promoDeeplinkStatus !== "confirm_tariff") return;
    state.promoBusy = true;
    try {
      await activatePromoDeeplinkCode(state.promoDeeplinkCode, "", previewTarget);
    } finally {
      state.promoBusy = false;
    }
  }

  function openPromoDeeplinkDialog(
    status: PromoDeeplinkStatus,
    code: string,
    message = "",
    effectSummary = "",
    tariffPreview: PromoTariffPreview | null = null
  ) {
    state.promoDeeplinkOpen = true;
    state.promoDeeplinkStatus = status;
    state.promoDeeplinkCode = code;
    state.promoDeeplinkMessage = message;
    state.promoDeeplinkEffectSummary = effectSummary;
    state.promoDeeplinkTariffPreview = tariffPreview;
  }

  function closePromoDeeplink() {
    previewTarget = "";
    state.promoDeeplinkOpen = false;
    state.promoDeeplinkStatus = "";
    state.promoDeeplinkCode = "";
    state.promoDeeplinkMessage = "";
    state.promoDeeplinkEffectSummary = "";
    state.promoDeeplinkTariffPreview = null;
  }

  function openCheckoutWithPromo(code: string, planId: string | null = null) {
    const value = code.trim();
    if (value) startCheckoutPromo(value, { planId });
  }

  async function handlePromoDeeplink(code: string, context: PromoDeeplinkContext = {}) {
    const trimmed = String(code || "").trim();
    if (!trimmed) return;
    try {
      const payload: PostPayload<"/api/promo/status"> = { code: trimmed };
      const response = await api(buildPromoStatusPath(), {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const statusPayload = asRecord(unwrap(response));
      const status = stringField(statusPayload.status);
      const resolvedCode = stringField(statusPayload.code) || trimmed;
      const message = stringField(statusPayload.message);
      const effectSummary = formatPromoEffectSummary(statusPayload, { t, termUnitLabel });
      if (status === "requires_checkout") {
        // The code adjusts a purchase — the checkout flow with the prefilled
        // code stays the right UX. Reuse the opened deeplink modal if any.
        if (context.modalOpened) {
          prefillCheckoutPromo(resolvedCode);
        } else {
          startCheckoutPromo(resolvedCode);
        }
        return;
      }
      if (status === "standalone") {
        // Bonus-days codes need no confirmation step: activate right away and
        // show the outcome in the dialog.
        await activatePromoDeeplinkCode(resolvedCode, effectSummary);
        return;
      }
      if (status === "already_used") {
        openPromoDeeplinkDialog("already_used", resolvedCode, message);
        return;
      }
      // not_found / throttled / anything unexpected: explain instead of
      // dropping the user into a checkout with a failing promo field.
      openPromoDeeplinkDialog(
        "invalid",
        resolvedCode,
        message || t("wa_promo_activation_failed", {}, "Failed to activate promo code")
      );
    } catch {
      // The status check never answers with translated text; its own hint covers a lost
      // connection and offers the manual way.
      openPromoDeeplinkDialog(
        "error",
        trimmed,
        t(
          "wa_promo_deeplink_check_failed",
          {},
          "Check your connection and try again — or enter the code manually on the home screen."
        )
      );
    }
  }

  async function activatePromoDeeplinkCode(
    code: string,
    effectSummary: string,
    confirmedTarget?: string
  ) {
    try {
      const payload = {
        code,
        ...(confirmedTarget ? { confirmed_target: confirmedTarget } : {}),
      } satisfies PostPayload<"/api/promo/apply">;
      const response = await api(buildPromoApplyPath(), {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const responsePayload = asRecord(unwrap(response));
      if (showTariffPreview(responsePayload, code)) return;
      if (responsePayload.requires_checkout === true) {
        // Race: the code switched to checkout-only between check and apply.
        startCheckoutPromo(stringField(responsePayload.code) || code);
        return;
      }
      const endDateText = stringField(responsePayload.end_date_text);
      const balanceAmount = formatPromoBalanceAmount(responsePayload, currentLang());
      openPromoDeeplinkDialog(
        "activated",
        code,
        balanceAmount
          ? t("wa_promo_balance_credited", { amount: balanceAmount })
          : responsePayload.target_tariff_key
            ? formatPromoTariffSuccess(responsePayload, t, currentLang())
            : endDateText
              ? t("wa_promo_activated_until", { date: endDateText })
              : t("wa_promo_activated"),
        balanceAmount ? "" : effectSummary
      );
      await loadData({ fresh: true });
    } catch (error: unknown) {
      // Race (used up / deactivated meanwhile): the refusal the server translated explains
      // it best; a server or transport failure gets a translated text instead.
      openPromoDeeplinkDialog("invalid", code, promoFailureMessage(error));
    }
  }

  async function saveRewardChoice(choice: "days" | "balance") {
    try {
      const response = await api("/referral/preference", {
        method: "POST",
        body: JSON.stringify({ choice } satisfies PostPayload<"/api/referral/preference">),
      });
      if (!response?.ok) return false;
      await loadData({ fresh: true });
      return true;
    } catch {
      return false;
    }
  }

  async function claimReferralWelcomeBonus() {
    try {
      const response = await api(buildReferralWelcomeBonusClaimPath(), {
        method: "POST",
        body: JSON.stringify({} as PostPayload<"/api/referral/welcome-bonus/claim">),
      });
      const responsePayload = unwrap(response);
      showToast(
        responsePayload.end_date_text
          ? t("wa_referral_welcome_claimed_until", { date: responsePayload.end_date_text })
          : t("wa_referral_welcome_claimed")
      );
      await loadData({ fresh: true });
      await maybeShowActivationSuccessDialog({ source: "referral_welcome", force: true });
    } catch (error: unknown) {
      showToast(referralWelcomeFailureMessage(error));
    }
  }

  async function activateTrial() {
    if (state.trialBusy) return;
    state.trialBusy = true;
    state.trialActivationResult = null;
    state.trialActivationError = "";
    try {
      if (!(await state.trialCaptcha.ensure())) return;
      const response = await api(buildTrialActivatePath(), {
        method: "POST",
        body: JSON.stringify({} as PostPayload<"/api/trial/activate">),
      });
      const responsePayload = unwrap(response);
      state.trialActivationResult = responsePayload;
      showToast(t("wa_trial_activated"));
      await loadData({ fresh: true });
      await maybeShowActivationSuccessDialog({ source: "trial", force: true });
    } catch (error: unknown) {
      const message = trialActivationFailureMessage(error);
      state.trialActivationError = message;
      showToast(message);
    } finally {
      state.trialBusy = false;
    }
  }

  return state;
}
