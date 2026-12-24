import { builtinCheckoutLayout } from "./builtins.js";
import { describe, expect, it } from "vitest";
import {
  demoCheckoutAppearance,
  demoCheckoutLayout,
  demoCheckoutPaymentMethods,
  demoCheckoutPlans,
  demoTariffChangeOptions,
  demoTariffLooks,
  demoTariffName,
  looksOver,
} from "./demoData.js";

const CYRILLIC = /[Ѐ-ӿ]/;

describe("demo tariffs in the shown language", () => {
  it("are Russian by default", () => {
    const plans = demoCheckoutPlans();
    const standard = plans.find((plan) => plan.id === "standard:period:3")!;
    expect(standard.tariff_name).toBe("Стандарт");
    expect(standard.title).toBe("Стандарт");
    expect(standard.subtitle).toBe("3 месяца");
    expect(plans.find((plan) => plan.id === "trial:period:7d")!.subtitle).toBe("7 дней");
    expect(plans.find((plan) => plan.id === "base:period:12")!.subtitle).toBe("1 год");
    expect(demoCheckoutAppearance().standard.corner).toBe("С");
    expect(demoTariffChangeOptions().current.title).toBe("Стандарт");
  });

  it("keep their pictures when the owner writes a caption on one of them", () => {
    const looks = demoTariffLooks(builtinCheckoutLayout("poster")!);
    const own = looksOver(looks, { standard: { label: { ru: "Хит" } } });
    expect(own.standard).toEqual({ ...looks.standard, label: { ru: "Хит" } });
    expect(own.trial).toEqual(looks.trial);
  });

  it("carry no Russian text in English", () => {
    const plans = demoCheckoutPlans(null, "en");
    const standard = plans.find((plan) => plan.id === "standard:period:3")!;
    expect(standard.tariff_name).toBe("Standard");
    expect(standard.subtitle).toBe("3 months");
    expect(plans.find((plan) => plan.id === "trial:period:7d")!.subtitle).toBe("7 days");
    expect(plans.find((plan) => plan.id === "base:period:1")!.subtitle).toBe("1 month");
    expect(plans.find((plan) => plan.id === "base:period:12")!.subtitle).toBe("1 year");
    expect(demoTariffName("premium", "en")).toBe("Premium");

    const texts = [
      ...plans.flatMap((plan) => [
        plan.tariff_name,
        plan.tariff_description,
        plan.description,
        plan.title,
        plan.subtitle,
      ]),
      ...Object.values(demoCheckoutAppearance("en")).map((look) => look.corner || ""),
      ...demoCheckoutPaymentMethods("en").map((method) => method.name),
      JSON.stringify(demoTariffChangeOptions("en")),
      JSON.stringify(demoCheckoutLayout("showcase", "en")!.tariffs),
    ];
    expect(texts.filter((text) => CYRILLIC.test(text.replace(/"ru":"[^"]*"/g, "")))).toEqual([]);
    expect(Object.values(demoCheckoutAppearance("en")).map((look) => look.corner)).toEqual([
      "T",
      "B",
      "S",
      "P",
    ]);
  });

  it("keeps prices and ids the same in every language", () => {
    const strip = (plans: ReturnType<typeof demoCheckoutPlans>) =>
      plans.map(({ id, price, months, duration_days }) => ({ id, price, months, duration_days }));
    expect(strip(demoCheckoutPlans(null, "en"))).toEqual(strip(demoCheckoutPlans()));
    expect(demoCheckoutPlans(["base"], "en").every((plan) => plan.tariff_key === "base")).toBe(
      true
    );
  });

  it("falls back to Russian for other languages, as the backend does", () => {
    expect(demoTariffName("standard", "de")).toBe("Стандарт");
    expect(demoTariffName("standard", "en-US")).toBe("Standard");
  });
});
