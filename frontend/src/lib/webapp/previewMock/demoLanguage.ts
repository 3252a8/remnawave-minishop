import { writeDemoLanguage } from "../demoMockRuntime.js";
import { relocalizeCheckoutDemo } from "./checkoutLayoutDemo";
import { DEV_MOCK } from "./devMock";

/** The demo user's language switch: kept for the next visit, demo data re-worded. */
export function switchDemoLanguage(language: string): void {
  DEV_MOCK.data.user.language_code = language;
  DEV_MOCK.config.language = language;
  writeDemoLanguage(language);
  relocalizeCheckoutDemo(language);
}
