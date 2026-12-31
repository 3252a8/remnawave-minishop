import type { HealthAlert } from "$lib/admin/stores/healthStore";
import type { Translate } from "$lib/webapp/types";

/** What the server found wrong, in words. */
export function problemText(alert: HealthAlert, at: Translate): string {
  return at(`health_${alert.message_key}`, alert.params || {}, alert.message_key);
}
