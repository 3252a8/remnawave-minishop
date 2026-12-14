import { describe, expect, it } from "vitest";

import { builtinCheckoutLayout } from "$lib/checkout/builtins.js";
import { resolveCheckoutScenario, type ResolvedCheckoutBlock } from "$lib/checkout/resolve.js";
import { checkoutColumns } from "./checkoutColumns.js";

const block = (type: string, view = ""): ResolvedCheckoutBlock =>
  ({ type, view, id: type }) as ResolvedCheckoutBlock;
const types = (blocks: ResolvedCheckoutBlock[]) => blocks.map((item) => item.type);

describe("the columns of a wide window", () => {
  it("keeps the choices left, the payment right and the small print under the button", () => {
    const screen = resolveCheckoutScenario(builtinCheckoutLayout("showcase")!, "first_purchase");
    const body = screen.blocks.filter((item) => item.type !== "header");
    const columns = checkoutColumns(body, body.at(-1));
    expect(types(columns.choices)).toEqual(["tariffs", "limits", "periods", "addons"]);
    expect(types(columns.order)).toEqual(["methods", "promo", "balance"]);
    expect(types(columns.after)).toEqual(["description"]);
  });

  it("moves loose text with the block after it", () => {
    const summary = block("summary", "inline");
    const columns = checkoutColumns(
      [
        block("methods"),
        block("text"),
        block("delivery"),
        block("divider"),
        summary,
        block("description"),
      ],
      undefined
    );
    expect(types(columns.choices)).toEqual(["text", "delivery"]);
    expect(types(columns.order)).toEqual(["methods", "divider", "summary"]);
    expect(types(columns.after)).toEqual(["description"]);
  });
});
