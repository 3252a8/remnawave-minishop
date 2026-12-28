import { describe, expect, it } from "vitest";
import { builtinCheckoutLayout } from "$lib/checkout/builtins.js";
import type { CheckoutScenario } from "$lib/checkout/layout.js";
import { resolveCheckoutScenario, type ResolvedCheckoutBlock } from "$lib/checkout/resolve.js";
import { splitColumns } from "./checkoutColumns.js";
import { picturedTariffs, tariffPicture, twoDigits } from "./checkoutPictures.js";
import { tariffPosterFigure, type CheckoutTariffFact } from "./checkoutTariffs.js";
import { captionLines, leadLetters } from "../parts/leadPrint.js";
import { pictureRoomCut } from "./pictureRoom.js";
import { posterStyle } from "../parts/posterMotion.js";
import { stripRows, stripSpans, STRIP_TRACKS } from "../parts/stripSpans.js";

describe("strips", () => {
  it("fill every row and never put more than four cells in one", () => {
    expect([1, 2, 4, 5, 6, 7, 8, 9].map((count) => stripRows(count))).toEqual([
      [1],
      [2],
      [4],
      [3, 2],
      [3, 3],
      [4, 3],
      [4, 4],
      [3, 3, 3],
    ]);
    expect(stripRows(0)).toEqual([]);
    for (let count = 1; count <= 13; count += 1) {
      const spans = stripSpans(count);
      expect(spans).toHaveLength(count);
      const rows = stripRows(count).length;
      expect(spans.reduce((sum, span) => sum + span, 0)).toBe(rows * STRIP_TRACKS);
    }
  });

  it("hold two cells in a row where four do not fit", () => {
    expect(stripSpans(5, 2)).toEqual([6, 6, 6, 6, 12]);
  });
});

describe("tariffs on cards", () => {
  const tariffs = [
    { key: "a", image: "" },
    { key: "b", image: "/own.webp" },
  ];
  const screen = (key: string, name: CheckoutScenario = "first_purchase") =>
    resolveCheckoutScenario(builtinCheckoutLayout(key)!, name);

  it("have the pictures they have behind the window, and their own ones first", () => {
    expect(picturedTariffs(tariffs, ["z", "a"], screen("poster"))).toEqual([
      { key: "a", image: "builtin:sphere" },
      tariffs[1],
    ]);
    expect(picturedTariffs(tariffs, ["a"], screen("prism"))[0].image).toBe("builtin:spark");
  });

  it("keep the letter in a template that draws none", () => {
    expect(picturedTariffs(tariffs, ["a"], screen("showcase"))).toEqual(tariffs);
  });

  it("have them on every screen when one screen of the template does", () => {
    const layout = builtinCheckoutLayout("compact")!;
    const mixed = { ...layout, scenarios: { gift: { backdrop: "picture" as const } } };
    const plain = resolveCheckoutScenario(mixed, "renewal");
    expect(plain.backdrop).toBe("none");
    expect(picturedTariffs(tariffs, ["a"], plain)[0].image).toBe("builtin:horizon");
  });
});

describe("the place of a picture", () => {
  const roomy = { room: 300, least: 12, missing: 0, missingChoices: 0 };

  it("stays whole while everything fits", () => {
    expect(pictureRoomCut(roomy)).toBe(0);
    expect(pictureRoomCut({ ...roomy, missing: -80, missingChoices: -200 })).toBe(0);
  });

  it("gives a part for the last rows, and as much as it takes for the choices", () => {
    expect(pictureRoomCut({ ...roomy, missing: 40, missingChoices: -60 })).toBe(40);
    const part = pictureRoomCut({ ...roomy, missing: 400, missingChoices: -10 });
    expect(part).toBeGreaterThan(60);
    expect(part).toBeLessThan(90);
    expect(pictureRoomCut({ ...roomy, missing: 400, missingChoices: 210 })).toBe(210);
  });

  it("keeps the strip that is asked for", () => {
    const pressed = { ...roomy, missing: 900, missingChoices: 800 };
    expect(pictureRoomCut(pressed)).toBe(288);
    expect(pictureRoomCut({ ...pressed, least: 44 })).toBe(256);
  });
});

describe("the name of a screen in small print", () => {
  it("takes two even lines only when one is too long", () => {
    expect(captionLines("Выбор тарифа")).toEqual(["Выбор тарифа"]);
    expect(captionLines("Купить устройства")).toEqual(["Купить устройства"]);
    expect(captionLines("Подписка в подарок")).toEqual(["Подписка", "в подарок"]);
    expect(captionLines("Продление подписки")).toEqual(["Продление", "подписки"]);
    expect(captionLines("Abonnementsverlängerung")).toEqual(["Abonnementsverlängerung"]);
  });
});

describe("pictures of tariffs", () => {
  const order = ["trial", "base", "pro"];

  it("follow the tariff's place in the store on every screen", () => {
    expect(tariffPicture({ key: "base", image: "" }, order)).toBe("builtin:sphere");
    expect(tariffPicture({ key: "pro", image: "" }, order)).toBe("builtin:wave");
    expect(tariffPicture({ key: "retired", image: "" }, order)).toBe("builtin:ribbon");
    expect(tariffPicture(null)).toBe("builtin:horizon");
  });

  it("are the owner's own where there is one", () => {
    expect(tariffPicture({ key: "base", image: "/own.webp" }, order)).toBe("/own.webp");
  });

  it("are counted in two digits", () => {
    expect([1, 9, 12].map(twoDigits)).toEqual(["01", "09", "12"]);
  });
});

describe("poster print", () => {
  it("counts a short name whole and a long one by its longest word", () => {
    expect(leadLetters("Стандарт")).toBe(8);
    expect(leadLetters("3 → 4")).toBe(5);
    expect(leadLetters("Безлимитный семейный расширенный")).toBe(11);
    expect(leadLetters("")).toBe(1);
  });

  it("says units with the number and names premium traffic", () => {
    const t = (key: string, params?: Record<string, unknown>) =>
      key === "wa_co_per_month_value" ? `${String(params?.value)} a month` : key;
    const fact = (kind: string, units: number): CheckoutTariffFact =>
      ({
        kind,
        units,
        known: true,
        label: "LTE",
        period: "month",
      }) as unknown as CheckoutTariffFact;
    expect(tariffPosterFigure(fact("traffic", 150), t, "en")).toMatchObject({
      units: 150,
      words: "a month",
    });
    expect(tariffPosterFigure(fact("premium_traffic", 50), t, "en").words).toBe("LTE");
    expect(tariffPosterFigure(fact("devices", 3), t, "en")).toMatchObject({ value: "3", unit: "" });
  });
});

describe("turning posters", () => {
  it("moves and fades the neighbours and hides everything further", () => {
    expect(posterStyle(0, "slide")).toBe("transform: none; opacity: 1");
    expect(posterStyle(0.25, "slide")).toContain("translate3d(25.00%, 0, 0); opacity: 0.750");
    expect(posterStyle(-1, "slide")).toContain("visibility: hidden");
  });

  it("only fades when motion is reduced", () => {
    expect(posterStyle(0.5, "fade")).toBe("transform: translate3d(0.00%, 0, 0); opacity: 0.500");
  });
});

describe("split window", () => {
  const block = (type: string, view = "row") =>
    ({ type, view, id: `${type}-${view}` }) as unknown as ResolvedCheckoutBlock;

  it("puts the tariff over the picture and ends the choices with the ways to pay", () => {
    const summary = block("summary", "sticky");
    const blocks = [
      block("tariffs", "poster"),
      block("periods", "strip"),
      block("methods", "strip"),
      block("promo"),
      block("description", "plain"),
      summary,
    ];
    const columns = splitColumns(blocks, summary);
    expect(columns.choices.map((item) => item.type)).toEqual(["tariffs"]);
    expect(columns.order.map((item) => item.type)).toEqual([
      "periods",
      "promo",
      "methods",
      "description",
    ]);
  });

  it("gives a half with nothing on it the first choice, but never a way to pay", () => {
    const blocks = [block("amount", "field"), block("methods"), block("summary", "inline")];
    const types = (empty: boolean, list = blocks) =>
      splitColumns(list, undefined, { empty }).choices.map((item) => item.type);
    expect(types(true)).toEqual(["amount"]);
    expect(types(false)).toEqual([]);
    expect(types(true, blocks.slice(1))).toEqual([]);
    expect(types(true, [block("periods"), block("tariffs", "list")])).toEqual(["tariffs"]);
  });

  it("gives a half with nothing on it the first choice, but never a way to pay", () => {
    const blocks = [block("amount", "field"), block("methods"), block("summary", "inline")];
    const types = (empty: boolean, list = blocks) =>
      splitColumns(list, undefined, { empty }).choices.map((item) => item.type);
    expect(types(true)).toEqual(["amount"]);
    expect(types(false)).toEqual([]);
    expect(types(true, blocks.slice(1))).toEqual([]);
    expect(types(true, [block("periods"), block("tariffs", "list")])).toEqual(["tariffs"]);
  });

  it("leaves ways to pay of other views where the owner put them", () => {
    const blocks = [block("methods", "row"), block("promo"), block("summary", "inline")];
    expect(splitColumns(blocks, undefined).order.map((item) => item.type)).toEqual([
      "methods",
      "promo",
      "summary",
    ]);
  });
});
