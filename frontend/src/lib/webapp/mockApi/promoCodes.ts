import { DEV_MOCK } from "../previewMock.js";
import type { DemoRecord } from "./dataset";
import { demoPromos } from "./state";

export function createDemoPromo(body: DemoRecord): DemoRecord {
  const promo = {
    ...body,
    id: 3900 + demoPromos().length + 1,
    code: body.code || "DEMO",
    bonus_days: Number(body.bonus_days ?? 7),
    balance_amount_minor: Number(body.balance_amount_minor || 0),
    balance_currency: body.balance_amount_minor ? "RUB" : null,
    max_activations: Number(body.max_activations || 1),
    new_customers_only: Boolean(body.new_customers_only),
    max_uses_per_user: body.max_uses_per_user === null ? null : Number(body.max_uses_per_user ?? 1),
    current_activations: 0,
    is_active: true,
    valid_until: new Date(Date.now() + Number(body.valid_days || 30) * 86400000).toISOString(),
    created_at: new Date().toISOString(),
    created_by_admin_id: DEV_MOCK.data.user?.id || DEV_MOCK.data.user?.user_id,
  };
  demoPromos().unshift(promo);
  return promo;
}
