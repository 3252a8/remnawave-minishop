/**
 * The subscription of the samples the purchase windows are previewed with. Its end is counted
 * from today: a date written in the code would be over one day, and a renewal would start
 * from a day that has passed.
 */
import { formatCheckoutDate } from "./endDate.js";

/** The days the sample customer still has. */
export const SAMPLE_DAYS_LEFT = 18;

/** The day the sample subscription ends, or some days after it. */
export function sampleEndDate(daysAfter = 0, today = new Date()): Date {
  return new Date(today.getTime() + (SAMPLE_DAYS_LEFT + daysAfter) * 86_400_000);
}

/** The same day as the core writes it, dd.mm.yyyy. */
export function sampleEndText(daysAfter = 0, today = new Date()): string {
  return formatCheckoutDate(sampleEndDate(daysAfter, today));
}
