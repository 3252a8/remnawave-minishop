import { describe, expect, it } from "vitest";

import en from "../../../../locales/en.json";
import ru from "../../../../locales/ru.json";
import { createI18n } from "../webapp/i18n.js";
import { logEventName } from "./logEvents";

function translator(language: string) {
  const { t } = createI18n({ messages: { ru, en }, defaultLang: language });
  return (key: string, params: Record<string, unknown> = {}, fallback = "") =>
    t(`admin_${key}`, params, fallback);
}

describe("journal event names", () => {
  it.each([
    ["webapp:payment_create", "Платёж создан", "Payment created"],
    ["admin_extend_subscription_webapp", "Подписка продлена", "Subscription extended"],
    ["reward.granted", "Награда выдана", "Reward granted"],
    ["admin:traffic_grant", "Трафик начислен в боте", "Traffic granted in the bot"],
    ["command:/start", "Команда /start", "Command /start"],
    ["callback:main_action", "Кнопка в боте", "Bot button"],
    ["message:ContentType.PHOTO", "Сообщение боту", "Message to the bot"],
    ["plugin:sample:sample.done", "Плагин sample: sample.done", "Plugin sample: sample.done"],
    ["webapp:something_new", "Действие в кабинете", "Cabinet action"],
  ])("names %s", (code, russian, english) => {
    expect(logEventName(code, translator("ru"))).toBe(russian);
    expect(logEventName(code, translator("en"))).toBe(english);
  });

  it("falls back to the code of an unknown event", () => {
    expect(logEventName("some_future_event", translator("ru"))).toBe("some_future_event");
    expect(logEventName("", translator("ru"))).toBe("—");
  });
});
