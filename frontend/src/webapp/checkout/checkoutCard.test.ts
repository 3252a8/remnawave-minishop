import { describe, expect, it } from "vitest";

import { builtinCheckoutLayout } from "$lib/checkout/builtins.js";
import { resolveCheckoutScenario } from "$lib/checkout/resolve.js";
import { checkoutCardAttributes, checkoutDialogVariant } from "./checkoutCard.js";

describe("a window's card", () => {
  const purchase = resolveCheckoutScenario(builtinCheckoutLayout("showcase")!, "first_purchase");

  it("tells styles and themes its window kind and the light behind it", () => {
    expect(checkoutCardAttributes(purchase, "desktop")).toMatchObject({
      "data-window": "center",
      "data-backdrop": "tariff",
    });
    const steps = resolveCheckoutScenario(builtinCheckoutLayout("steps")!, "first_purchase");
    expect(checkoutCardAttributes(steps, "phone")).toMatchObject({
      "data-window": "sheet",
      "data-backdrop": "none",
    });
  });

  it("sits in a dialog the shell knows", () => {
    expect(checkoutDialogVariant(purchase, "desktop")).toBe("center");
    expect(checkoutDialogVariant(purchase, "phone")).toBe("page");
  });
});
