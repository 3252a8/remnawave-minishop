/**
 * The gifts as the views of a theme say them («The box», «A line»): which one comes first,
 * what it holds and how it is told whether it was opened.
 */
import type { Fact } from "$components/patterns/webapp/index.js";
import { Crown, Database, Smartphone } from "$components/ui/icons.js";
import type { GiftPreview, GiftView } from "$lib/webapp/gifts.svelte.js";
import { unitPluralBucket } from "$lib/webapp/plurals";
import type { Translate } from "$lib/webapp/types.js";

/** The one something is to be done with comes first: not sent, being opened, opened, taken back. */
const ORDER = ["ready", "activating", "activated"];
const place = ({ status }: GiftView) =>
  (ORDER.indexOf(status) + ORDER.length + 1) % (ORDER.length + 1);

export function orderedGifts(gifts: readonly GiftView[]): GiftView[] {
  return [...gifts].sort((one, other) => place(one) - place(other));
}

/** «90 + 7 days»: the days of a promo code are named apart, as the buyer got them. */
export function giftTerm(gift: GiftPreview, t: Translate, language: string): string {
  const { duration_days: days, bonus_days: bonus } = gift;
  const value = bonus ? `${days}\u202f+\u202f${bonus}` : days;
  return t(`wa_referral_days_${unitPluralBucket(bonus || days, language)}`, { value });
}

export function giftState(gift: GiftView, t: Translate, language: string): string {
  if (gift.status === "ready") return t("wa_gift_box_ready");
  if (gift.status !== "activated" || !gift.activated_at) return t(`wa_gift_status_${gift.status}`);
  const date = new Date(gift.activated_at);
  const year = date.getFullYear() === new Date().getFullYear() ? undefined : "numeric";
  const text = new Intl.DateTimeFormat(language || undefined, {
    day: "numeric",
    month: "long",
    year,
  });
  return t("wa_gift_box_opened", { date: text.format(date) });
}

/** What is inside: the devices and the traffic with what a promo code added. */
export function giftFacts(gift: GiftPreview, t: Translate, language: string): Fact[] {
  const facts: Fact[] = [];
  const whole = (text: string) => text.replace(/ /g, "\u00a0");
  if (gift.devices != null)
    facts.push({
      icon: Smartphone,
      text:
        gift.devices > 0
          ? whole(
              t(`wa_co_devices_${unitPluralBucket(gift.devices, language)}`, {
                count: gift.devices,
              })
            )
          : t("wa_gift_devices_unlimited"),
    });
  const gigabytes = (limit: number | null, bonus: number) =>
    limit && bonus ? `${limit}\u202f+\u202f${bonus}` : String(limit || `+${bonus}`);
  if (gift.regular_limit_gb === 0)
    facts.push({ icon: Database, text: t("wa_gift_traffic_unlimited") });
  else if (gift.regular_limit_gb != null || gift.regular_bonus_gb)
    facts.push({
      icon: Database,
      text: whole(
        t("wa_referral_gb_amount", { gb: gigabytes(gift.regular_limit_gb, gift.regular_bonus_gb) })
      ),
    });
  if (gift.premium_unlimited) facts.push({ icon: Crown, text: t("wa_gift_premium_unlimited") });
  else if (gift.premium_limit_gb || gift.premium_bonus_gb)
    facts.push({
      icon: Crown,
      text: whole(
        t("wa_gift_fact_premium", { gb: gigabytes(gift.premium_limit_gb, gift.premium_bonus_gb) })
      ),
    });
  return facts;
}
