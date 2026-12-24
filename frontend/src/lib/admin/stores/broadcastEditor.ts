import { telegramHtmlToDoc, type InlineNode } from "$lib/richtext/telegramHtml";
import type { BroadcastHistoryItem } from "./broadcastHistory";
import type { BroadcastButtonDraft } from "./broadcastDraft";
import type { BroadcastState } from "./broadcastStore.svelte";

function inlineTitle(nodes: InlineNode[] = []): string {
  return nodes
    .map((node) => {
      if (node.type === "text") return node.text;
      if (node.type === "shortcode") return `{${node.attrs.name}}`;
      if (node.type === "customEmoji") return node.attrs.fallback;
      return " ";
    })
    .join("");
}

export function draftTitle(
  item: Pick<BroadcastHistoryItem, "broadcastId" | "emailSubjects" | "texts">
) {
  const subject = Object.values(item.emailSubjects).find((value) => value.trim());
  const message = Object.values(item.texts).find((value) => value.trim());
  const title =
    subject ??
    telegramHtmlToDoc(message ?? "")
      .content.flatMap((block) =>
        block.type === "blockquote"
          ? block.content.map((line) => inlineTitle(line.content))
          : inlineTitle(block.content)
      )
      .join(" ");
  return [`#${item.broadcastId}`, [...title.trim()].slice(0, 60).join("")]
    .filter(Boolean)
    .join(" · ");
}

export function editorSnapshot(
  item: BroadcastHistoryItem,
  image: File | null,
  nextId: () => number
): Partial<BroadcastState> {
  const draft = item.status === "draft" || item.status === "draft_scheduled";
  const texts = { ...item.texts };
  const buttons: BroadcastButtonDraft[] = [];
  let surveyId = item.surveyId ?? null;
  let attachedSurvey = false;
  for (const button of item.buttons) {
    const { kind } = button;
    if (kind === "survey_vote") {
      // Delivery appends the survey prompt and answer buttons. The editor attaches it once.
      attachedSurvey = true;
      surveyId ??= Number(button.section.split(":")[0]) || null;
      continue;
    }
    if (
      kind !== "url" &&
      kind !== "webapp_section" &&
      kind !== "promo_bot" &&
      kind !== "promo_webapp"
    )
      throw new Error("unsupported_button");
    buttons.push({ ...button, kind, id: nextId(), labels: { ...button.labels } });
  }
  if (attachedSurvey) {
    for (const [lang, text] of Object.entries(texts)) {
      const split = text.lastIndexOf("\n\n");
      texts[lang] = split === -1 ? "" : text.slice(0, split);
    }
  }
  const scheduled = item.status === "draft_scheduled";
  const date = new Date(item.scheduledAt);
  return {
    broadcastDraftId: draft ? item.broadcastId : null,
    broadcastDraftRevision: draft ? item.updatedAt : null,
    broadcastTarget: item.targets?.length ? item.targets.join(",") : item.target,
    broadcastExcludeBlocked: item.excludeBlockedTelegram,
    broadcastText: "",
    broadcastTexts: texts,
    broadcastEmailSubject: "",
    broadcastEmailSubjects: { ...item.emailSubjects },
    broadcastLanguage: Object.keys(texts).find((key) => texts[key]) ?? "",
    broadcastTelegramEnabled: item.channels.includes("telegram"),
    broadcastEmailEnabled: item.channels.includes("email"),
    broadcastSelectedPlugins: item.channels.filter((channel) => channel.includes(":")),
    broadcastSurveyId: surveyId,
    broadcastButtons: buttons,
    broadcastImage: image,
    broadcastScheduleEnabled: scheduled,
    broadcastScheduledAt: scheduled
      ? new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
      : "",
    broadcastPreviewResult: null,
  };
}

export function messageFingerprint(form: BroadcastState) {
  return JSON.stringify([
    form.broadcastTarget,
    form.broadcastTexts,
    form.broadcastText,
    form.broadcastEmailSubject,
    form.broadcastEmailSubjects,
    form.broadcastSurveyId,
    form.broadcastTelegramEnabled,
    form.broadcastEmailEnabled,
    form.broadcastSelectedPlugins,
    form.broadcastButtons,
    form.broadcastScheduleEnabled,
    form.broadcastScheduledAt,
    form.broadcastImage && [
      form.broadcastImage.name,
      form.broadcastImage.size,
      form.broadcastImage.lastModified,
    ],
  ]);
}

export function emptyMessage(): Partial<BroadcastState> {
  return {
    broadcastDraftId: null,
    broadcastDraftRevision: null,
    broadcastExcludeBlocked: null,
    broadcastPreviewResult: null,
    broadcastSurveyId: null,
    broadcastText: "",
    broadcastTexts: {},
    broadcastImage: null,
    broadcastLanguage: "",
    broadcastButtons: [],
    broadcastEmailSubject: "",
    broadcastEmailSubjects: {},
    broadcastScheduleEnabled: false,
    broadcastScheduledAt: "",
  };
}
