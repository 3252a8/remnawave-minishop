/**
 * Words of the checkout builder's demo tariffs in each demo language. These
 * are demo fixtures, like the rest of previewMock, not interface strings: a
 * real shop sends its tariff names from its own catalog, already in the
 * buyer's language. Unknown languages fall back to Russian, as the backend's
 * `Tariff.name(lang)` does.
 */
export type DemoTextLanguage = "ru" | "en";

type DemoTariffText = { name: string; description: string; corner: string };

export function demoTextLanguage(language?: string | null): DemoTextLanguage {
  const code = String(language || "")
    .trim()
    .toLowerCase()
    .split(/[-_]/)[0];
  return code === "en" ? "en" : "ru";
}

const TARIFFS: Record<DemoTextLanguage, Record<string, DemoTariffText>> = {
  ru: {
    trial: { name: "Пробный", description: "Неделя, чтобы попробовать", corner: "Т" },
    base: { name: "Базовый", description: "Базовые локации", corner: "Б" },
    standard: {
      name: "Стандарт",
      description: "Все обычные локации",
      corner: "С",
    },
    premium: {
      name: "Премиум",
      description: "Все локации и премиум-серверы",
      corner: "П",
    },
  },
  en: {
    trial: { name: "Trial", description: "A week to try it out", corner: "T" },
    base: { name: "Basic", description: "Basic locations", corner: "B" },
    standard: {
      name: "Standard",
      description: "All regular locations",
      corner: "S",
    },
    premium: {
      name: "Premium",
      description: "All locations and premium servers",
      corner: "P",
    },
  },
};

const WORDS = {
  ru: {
    payDifference: "Доплатить разницу",
    recalcDays: "Пересчитать дни",
    sbp: "СБП",
  },
  en: {
    payDifference: "Pay the difference",
    recalcDays: "Recalculate days",
    sbp: "SBP",
  },
} satisfies Record<DemoTextLanguage, Record<string, string>>;

/** Caption of the demo template's highlighted tariff card. */
export const DEMO_POPULAR_LABEL: Record<DemoTextLanguage, string> = {
  ru: "Популярный",
  en: "Popular",
};

export type DemoWord = keyof (typeof WORDS)["ru"];

/** Name, description and corner mark of a demo tariff. */
export function demoTariffText(key: string, language?: string | null): DemoTariffText {
  const lang = demoTextLanguage(language);
  return TARIFFS[lang][key] || TARIFFS.ru[key] || { name: key, description: "", corner: "" };
}

export function demoWord(word: DemoWord, language?: string | null): string {
  return WORDS[demoTextLanguage(language)][word];
}

function russianPlural(count: number, one: string, few: string, many: string): string {
  const tens = count % 100;
  const units = count % 10;
  if (tens >= 11 && tens <= 14) return many;
  if (units === 1) return one;
  if (units >= 2 && units <= 4) return few;
  return many;
}

/** A period's subtitle, worded as the backend words it ("3 месяца", "1 year"). */
export function demoPeriodTitle(
  amount: number,
  unit: "days" | "months",
  language?: string | null
): string {
  const en = demoTextLanguage(language) === "en";
  if (unit === "days") {
    return en
      ? `${amount} ${amount === 1 ? "day" : "days"}`
      : `${amount} ${russianPlural(amount, "день", "дня", "дней")}`;
  }
  if (amount > 0 && amount % 12 === 0) {
    const years = amount / 12;
    return en
      ? `${years} ${years === 1 ? "year" : "years"}`
      : `${years} ${russianPlural(years, "год", "года", "лет")}`;
  }
  return en
    ? `${amount} ${amount === 1 ? "month" : "months"}`
    : `${amount} ${russianPlural(amount, "месяц", "месяца", "месяцев")}`;
}
