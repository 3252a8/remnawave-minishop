/**
 * The facts of the subscription as the views draw them (FactList): when it ends, which
 * stands with the tariff, and what it gives — the traffic left and the devices — a group
 * of its own.
 */
import type { Fact } from "$components/patterns/webapp/index.js";
import { CalendarDays, Clock, Database, Smartphone } from "$components/ui/icons.js";
import { unitPluralBucket } from "$lib/webapp/plurals.js";
import type { HomeViewData } from "../homeViews.js";
import type { HomeSays } from "./homeSays.js";

/** The end of the term in `text`; nothing for a customer without a subscription. */
export function endFacts(says: HomeSays, text = says.end, strong = ""): Fact[] {
  if (says.care.state === "none" || !(text || strong)) return [];
  const { soon } = says.care;
  return [{ icon: soon ? Clock : CalendarDays, text, strong, tone: soon ? "warn" : undefined }];
}

/**
 * What the subscription gives; `meter`: the view draws the traffic itself, as a bar, and
 * leaves it to the block of the traffic where there is one.
 */
export function givenFacts(
  says: HomeSays,
  { home, language, beside }: Pick<HomeViewData, "home" | "language" | "beside">,
  { meter = false }: { meter?: boolean } = {}
): Fact[] {
  const { t } = home;
  const facts: Fact[] = [];
  if (!(meter && (says.traffic || beside.has("traffic")))) {
    if (says.care.state === "depleted")
      facts.push({ icon: Database, text: t("wa_home_traffic_depleted"), tone: "bad" });
    else if (says.traffic)
      facts.push({
        icon: Database,
        text: t("wa_home_left_traffic", { traffic: says.traffic.left }),
      });
    else if (says.unlimited) facts.push({ icon: Database, text: t("wa_unlimited_traffic") });
  }
  if (says.devices) facts.push(devicesFact(says.devices, t, language));
  return facts;
}

/** «3 of 5», or «5 devices» while the shop has not asked who is connected. */
export function devicesFact(
  { taken, max }: NonNullable<HomeSays["devices"]>,
  t: HomeViewData["home"]["t"],
  language: string
): Fact {
  if (taken !== null)
    return {
      icon: Smartphone,
      label: t("wa_nav_devices"),
      text: t("wa_devices_count", { current: taken, max }),
    };
  const text = t(`wa_co_devices_${unitPluralBucket(max, language)}`, { count: max });
  return { icon: Smartphone, text: text.replace(/ /g, "\u00a0") };
}
