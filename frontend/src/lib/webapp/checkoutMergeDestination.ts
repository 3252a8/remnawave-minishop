import type { CheckoutDeeplink } from "./deeplinks";
import { isCustomerSectionPath, stripRoutePrefix, withRoutePrefix } from "./routes";

const key = "minishop.checkout-email-merge-return";
const checkoutPath = /^\/checkout(?:\/[a-f0-9]{32})?$/;
const extensionPath = /^\/extensions\/[a-z][a-z0-9-]*\/[a-z][a-z0-9-]*$/;
const lifetime = 5 * 60 * 1000;

function allowed(path: string) {
  return checkoutPath.test(path) || extensionPath.test(path) || isCustomerSectionPath(path);
}

export function rememberCheckoutMergeDestination(deeplink?: Partial<CheckoutDeeplink> | null) {
  const url = new URL(window.location.href);
  const prefix = url.pathname.startsWith("/demo/runtime/") ? "/demo/runtime" : "";
  const path = stripRoutePrefix(url.pathname, prefix);
  if (deeplink) {
    const code = deeplink.accessCode || "";
    url.pathname = withRoutePrefix(
      /^[a-f0-9]{32}$/.test(code) ? "/checkout/" + code : "/checkout",
      prefix
    );
    url.search = "";
    if (deeplink.plan) url.searchParams.set("plan", deeplink.plan);
    for (const [param, value] of Object.entries({
      months: deeplink.months,
      devices: deeplink.addons?.deviceTotal,
      traffic: deeplink.addons?.regularLimitGb,
      premium: deeplink.addons?.premiumLimitGb,
    })) {
      if (value != null && Number.isFinite(value)) url.searchParams.set(param, String(value));
    }
  } else if (!allowed(path)) return;
  for (const param of ["login_token", "telegram_auth", "external_auth", "code", "state"])
    url.searchParams.delete(param);
  try {
    window.sessionStorage.setItem(
      key,
      JSON.stringify({ path: url.pathname + url.search, until: Date.now() + lifetime })
    );
  } catch {
    /* The provider can still verify the current account. */
  }
}

export function restoreCheckoutMergeDestination(prefix: string): boolean {
  const current = new URL(window.location.href);
  const params = current.searchParams;
  const marker = params.get("external_auth")?.split(":").at(-1) || params.get("telegram_auth");
  if (!marker?.startsWith("account_merge_")) return false;
  try {
    const raw = window.sessionStorage.getItem(key);
    window.sessionStorage.removeItem(key);
    if (
      !raw ||
      ![
        "account_merge_ready",
        "account_merge_required",
        "account_merge_confirmation_required",
      ].includes(marker)
    )
      return false;
    const saved = JSON.parse(raw);
    if (
      typeof saved.path !== "string" ||
      saved.path.length > 2048 ||
      !Number.isFinite(saved.until) ||
      saved.until < Date.now()
    )
      return false;
    const url = new URL(saved.path, current.origin);
    if (url.origin !== current.origin || !allowed(stripRoutePrefix(url.pathname, prefix)))
      return false;
    for (const param of ["external_auth", "telegram_auth"]) {
      const value = params.get(param);
      if (value) url.searchParams.set(param, value);
    }
    window.history.replaceState(window.history.state, "", url.pathname + url.search);
    return true;
  } catch {
    return false;
  }
}
