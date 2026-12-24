import { formatCompactNumber } from "$lib/webapp/formatters.js";
import type { TariffChangeAction, Translate } from "$lib/webapp/types.js";

/** Title of a tariff change option (moved out of TariffDialogs as is). */
export function tariffChangeActionTitle(
  action: TariffChangeAction | null,
  price: string,
  t: Translate
): string {
  const mode = String(action?.mode || "");
  if (mode === "recalc_days") {
    return t("wa_tariff_change_recalc_days", { days: Number(action?.days_after || 0) });
  }
  if (mode === "convert_days_to_gb") {
    return t("wa_tariff_change_convert_gb", {
      gb: formatCompactNumber(action?.converted_gb || 0),
    });
  }
  if (mode === "paid_diff") return t("wa_tariff_change_pay_diff", { price });
  if (mode === "buy_package") {
    return t("wa_tariff_change_buy_package", {
      gb: formatCompactNumber(action?.traffic_gb || 0),
      price,
    });
  }
  if (mode === "buy_period") return `${action?.title || ""} - ${price}`;
  return String(action?.title || mode);
}
