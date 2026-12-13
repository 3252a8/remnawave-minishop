import { DEV_MOCK } from "../previewMock.js";
import { demoSettingsChanges } from "./state";
import { demoAuthConfig, applyDemoEmailLink } from "./authDemo";
import { beginDemoEmailMerge } from "./accountMerge";
import { jsonBody } from "../demoMockRuntime";

let linked = false;
let challenged = "";
const paymentPaths = new Set([
  "/payments",
  "/balance/topup",
  "/tariffs/change-payment",
  "/extensions/checkout",
]);
export function checkoutEmailDemo(path: string, options: RequestInit) {
  const scenario = new URLSearchParams(window.location.search).get("mock") || "";
  const review = scenario === "checkout-email" || scenario === "checkout-email-merge";
  const required =
    review || demoSettingsChanges.get("CHECKOUT_VERIFIED_EMAIL_REQUIRED")?.value === true;
  if (path === "/me" && review) {
    DEV_MOCK.data.user.checkout_email_required = !linked;
    DEV_MOCK.data.user.email_verified = linked;
    if (!linked) DEV_MOCK.data.user.email = "";
  } else if (path === "/me")
    DEV_MOCK.data.user.checkout_email_required = required && !DEV_MOCK.data.user.email_verified;
  if (!required || options.method?.toUpperCase() !== "POST") return undefined;
  if (paymentPaths.has(path) && !(review ? linked : DEV_MOCK.data.user.email_verified)) {
    return { ok: false, error: "checkout_email_required" };
  }
  if (!review) return undefined;
  const body = jsonBody(options);
  if (path === "/account/email/request") {
    challenged = String(body.email || "").trim();
    return { ok: true, email_code: demoAuthConfig().code };
  }
  if (path === "/account/email/verify") {
    if (!challenged || body.email !== challenged || String(body.code) !== demoAuthConfig().code)
      return { ok: false, error: "invalid_code" };
    if (scenario === "checkout-email-merge") {
      beginDemoEmailMerge(() => {
        linked = true;
        applyDemoEmailLink(challenged);
      }, challenged);
      return { ok: false, error: "account_merge_required" };
    }
    linked = true;
    applyDemoEmailLink(challenged);
    return { ok: true, csrf_token: "local-preview-csrf" };
  }
  return undefined;
}
