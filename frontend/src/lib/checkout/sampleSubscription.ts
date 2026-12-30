/** Keep the checkout sample active regardless of when the preview opens. */
import { demoPeriodTitle } from "$lib/webapp/previewMock/checkoutDemoText.js";
import { formatCheckoutDate } from "./dateText.js";

/** The days the sample customer still has. */
export const SAMPLE_DAYS_LEFT = 18;

function afterDays(today: Date, days: number): Date {
  return new Date(today.getTime() + days * 86_400_000);
}

/** Match the ISO value used for calculations to the dates and days shown to the customer. */
export function sampleSubscriptionFields(
  daysLeft = SAMPLE_DAYS_LEFT,
  today = new Date(),
  language = "ru"
) {
  const end = afterDays(today, daysLeft);
  return {
    end_date: end.toISOString(),
    end_date_text: formatCheckoutDate(end),
    days_left: daysLeft,
    remaining_text: demoPeriodTitle(daysLeft, "days", language),
  };
}

/** The day the sample subscription ends, or some days after it. */
export function sampleEndDate(daysAfter = 0, today = new Date()): Date {
  return afterDays(today, SAMPLE_DAYS_LEFT + daysAfter);
}

/** The same day as the core writes it, dd.mm.yyyy. */
export function sampleEndText(daysAfter = 0, today = new Date()): string {
  return formatCheckoutDate(sampleEndDate(daysAfter, today));
}
