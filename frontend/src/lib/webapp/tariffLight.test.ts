import { afterEach, describe, expect, it } from "vitest";
import { setShopTariffLooks } from "$lib/checkout/tariffAppearance.svelte";
import { tariffLightColour } from "./tariffLight.svelte";

describe("the colour of the light of the tariff", () => {
  afterEach(() => setShopTariffLooks({}));

  it("is the tariff's own colour from «Tariffs», or none for the accent", () => {
    setShopTariffLooks({ pro: { accent: "#3366FF" }, odd: { accent: "blue" } });
    expect(tariffLightColour("pro")).toBe("#3366FF");
    expect(tariffLightColour("odd")).toBe("");
    expect(tariffLightColour("free")).toBe("");
    expect(tariffLightColour("")).toBe("");
  });
});
