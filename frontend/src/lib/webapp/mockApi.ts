import { apiTokensResponse } from "./mockApi/apiTokensDemo";
import { buildAdminDemoFixtures } from "./mockApi/adminFixtures";
import { adminFallbackResponse } from "./mockApi/adminFallback";
import { defaultClone, type MockApiContext } from "./mockApi/dataset";
import { demoApiResponse } from "./mockApi/datasetApi";
import { partnerProgramDemoResponse } from "./mockApi/partnerProgramResponse";
import { webappFallbackResponse } from "./mockApi/webappFallback";
import { giftsDemoResponse } from "./mockApi/giftsDemo";
import { familyAdminDemoResponse, familyDemoResponse } from "./mockApi/familyDemo";
import { checkoutLayoutsResponse } from "./mockApi/checkoutLayouts";
import { checkoutEmailDemo } from "./mockApi/checkoutEmail";
import { advertisingDemoResponse } from "./mockApi/advertisingDemo";
import { telegramMenuDemoResponse } from "./mockApi/telegramMenuDemo";
import { accountMergeDemoResponse } from "./mockApi/accountMerge";
import { issueReviewDemoResponse } from "./mockApi/issueReview";
import { demoPaymentHistoryItems, paymentHistoryDemoResponse } from "./mockApi/paymentHistory";
import { DATASET } from "./mockApi/dataset";
import { trialCaptchaDemoResponse } from "./mockApi/trialCaptcha";
import { paymentFallbackDemoResponse } from "./mockApi/paymentFallback.js";
import { subscriptionDaysDemoResponse } from "./mockApi/subscriptionDays.js";

export async function mockApi(
  path: string,
  options: RequestInit = {},
  context: MockApiContext = {}
): Promise<unknown> {
  const {
    currentLang = "ru",
    normalizeLangCode = (value: unknown) => String(value || "ru"),
    clone = defaultClone,
  } = context;
  await new Promise((resolve) => window.setTimeout(resolve, 120));
  const [cleanPath, query = ""] = String(path || "").split("?");
  const emailGate = checkoutEmailDemo(cleanPath, options);
  if (emailGate !== undefined) return emailGate;
  const supportImage =
    /^\/api\/(?:support\/images|admin\/message-images)\/demo-ticket-(mobile|desktop)$/.exec(
      cleanPath
    );
  if (supportImage) {
    const file = supportImage[1] === "mobile" ? "preview-mobile.webp" : "preview.webp";
    return (await fetch(`/demo/runtime/themes/dark/${file}`)).blob();
  }
  if (cleanPath === "/support/payment-options") {
    const scenario = new URLSearchParams(window.location.search).get("mock");
    if (scenario === "support-payments-error") return { ok: false, error: "unavailable" };
    return {
      ok: true,
      recent_days: 7,
      items: (scenario === "support-payments-empty"
        ? []
        : demoPaymentHistoryItems(Number(DATASET.currentUser?.user_id))
      )
        .filter((item) => !["completed", "refunded"].includes(item.history_state))
        .slice(0, 100)
        .map(
          ({
            payment_id,
            transaction_id,
            amount,
            currency,
            provider,
            created_at,
            history_state,
          }) => ({
            payment_id,
            transaction_id,
            amount,
            currency,
            provider,
            created_at,
            history_state,
          })
        ),
    };
  }
  const subscriptionDays = subscriptionDaysDemoResponse(path, options);
  if (subscriptionDays !== undefined) return subscriptionDays;
  const paymentFallback = paymentFallbackDemoResponse(cleanPath, options);
  if (paymentFallback !== undefined) return paymentFallback;
  const trialCaptcha = trialCaptchaDemoResponse(cleanPath, options);
  if (trialCaptcha !== undefined) return trialCaptcha;
  const paymentHistory = paymentHistoryDemoResponse(path);
  if (paymentHistory !== undefined) return paymentHistory;
  const issueReview = issueReviewDemoResponse(path, options, currentLang);
  if (issueReview !== undefined) return issueReview;
  const mergeResponse = accountMergeDemoResponse(cleanPath, options);
  if (mergeResponse !== undefined) return mergeResponse;
  const telegramMenu = telegramMenuDemoResponse(path, options);
  if (telegramMenu !== undefined) return telegramMenu;
  const advertising = advertisingDemoResponse(path, options);
  if (advertising !== undefined) return advertising;
  if (cleanPath === "/theme-effects") return { ok: true, effect: null };
  const giftsResponse = giftsDemoResponse(cleanPath, options, path);
  if (giftsResponse !== undefined) return giftsResponse;
  const familyResponse = familyDemoResponse(cleanPath, options);
  if (familyResponse !== undefined) return familyResponse;
  const familyAdminResponse = familyAdminDemoResponse(
    cleanPath,
    new URLSearchParams(query),
    (DATASET.adminUsers || []).map((user) => Number(user.user_id))
  );
  if (familyAdminResponse !== undefined) return familyAdminResponse;
  const checkoutLayouts = checkoutLayoutsResponse(cleanPath, options, query);
  if (checkoutLayouts !== undefined) return checkoutLayouts;
  const apiTokens = apiTokensResponse(cleanPath, options);
  if (apiTokens !== undefined) return apiTokens;
  const resolvedContext: MockApiContext = { clone, currentLang, normalizeLangCode };
  const demoResponse = demoApiResponse(path, cleanPath, options, resolvedContext);
  if (
    cleanPath === "/admin/support/stats" &&
    new URLSearchParams(path.split("?")[1]).get("include_partner_attention") === "1"
  ) {
    const support = demoResponse as { stats: Record<string, unknown> };
    const attentionPath = "/admin/partners/attention";
    const attention = partnerProgramDemoResponse(
      attentionPath,
      attentionPath,
      {},
      resolvedContext
    ) as { total: number } | undefined;
    return {
      ...support,
      stats: { ...support.stats, partner_attention_total: attention?.total ?? 0 },
    };
  }
  if (demoResponse !== undefined) return demoResponse;
  const partnerResponse = partnerProgramDemoResponse(path, cleanPath, options, resolvedContext);
  if (partnerResponse !== undefined) return partnerResponse;
  const fixtures = buildAdminDemoFixtures();
  const adminResponse = adminFallbackResponse(path, cleanPath, options, resolvedContext, fixtures);
  if (adminResponse !== undefined) return adminResponse;
  return webappFallbackResponse(path, cleanPath, options, resolvedContext, fixtures);
}
