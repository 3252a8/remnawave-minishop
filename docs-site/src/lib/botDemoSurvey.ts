import type { Button, ButtonRow, ChatMessage, Format, Language, Popup } from './botDemoConversation';

type Mode = 'survey-quick' | 'survey-multi';
type SurveyString = 'wa_survey_start' | 'wa_survey_step' | 'wa_survey_thanks' | 'survey_callback_previous';

type Chat = {
  language: () => Language;
  t: (key: SurveyString, values?: Format) => string;
  append: (text: string, rows?: ButtonRow[]) => ChatMessage;
  creditDays: (days: number) => void;
};

// The administrator supplies this broadcast and the questions in the actual bot.
const sample = {
  ru: {
    quick: 'Где вам удобнее получать новости сервиса?',
    quickReward: 'За ответ мы добавим 2 дня к вашей подписке.',
    quickChoices: ['В Telegram', 'В личном кабинете', 'По электронной почте'],
    invitation: 'Как вы подключаетесь к сервису?',
    multiReward: 'Ответьте на три вопроса о подключении. После последнего ответа мы добавим 3 дня к вашей подписке.',
    questions: [
      { title: 'Какое устройство вы используете чаще всего?', choices: ['Телефон', 'Компьютер', 'Планшет'] },
      { title: 'Как вы впервые настроили подключение?', choices: ['По инструкции', 'С помощью поддержки', 'Самостоятельно'] },
      { title: 'О чём рассказать подробнее?', choices: ['Дополнительные устройства', 'Настройка приложений', 'Управление подпиской'] },
    ],
  },
  en: {
    quick: 'Where would you like to receive service updates?',
    quickReward: 'Answer to receive 2 extra subscription days.',
    quickChoices: ['On Telegram', 'In my account', 'By email'],
    invitation: 'How do you connect to the service?',
    multiReward: 'Answer three questions about your setup. Complete the last question to receive 3 extra subscription days.',
    questions: [
      { title: 'Which device do you use most often?', choices: ['Phone', 'Computer', 'Tablet'] },
      { title: 'How did you set up your first connection?', choices: ['With the guide', 'With support', 'On my own'] },
      { title: 'What would you like to learn more about?', choices: ['Additional devices', 'App setup', 'Managing my subscription'] },
    ],
  },
};

export class BotDemoSurvey {
  private delivered = false;
  private answers: number[] = [];

  constructor(private readonly mode: Mode, private readonly chat: Chat) {}

  clearDelivery() {
    this.delivered = false;
  }

  deliver() {
    if (this.delivered) return;
    this.delivered = true;
    const copy = sample[this.chat.language()];
    if (this.mode === 'survey-quick') {
      this.chat.append(`<b>${copy.quick}</b>\n\n${copy.quickReward}`, copy.quickChoices.map((label, choice) => ({
        label, callbackData: `survey:41:${choice}`, activate: () => this.quickAnswer(choice),
      })));
    } else {
      this.chat.append(`<b>${copy.invitation}</b>\n\n${copy.multiReward}`, [{
        label: this.chat.t('wa_survey_start'), callbackData: 'survey:42:start', activate: () => this.start(),
      }]);
    }
  }

  private alert(key: 'wa_survey_thanks' | 'survey_callback_previous'): Popup {
    return { kind: 'alert', title: 'Remnawave Minishop', text: this.chat.t(key) };
  }

  private quickAnswer(choice: number) {
    if (this.answers.length) return this.alert('survey_callback_previous');
    this.answers.push(choice);
    this.chat.creditDays(2);
    return this.alert('wa_survey_thanks');
  }

  private start() {
    if (this.complete) return this.alert('survey_callback_previous');
    this.showStep(this.chat.append(''));
  }

  private get complete() {
    return this.answers.length === sample[this.chat.language()].questions.length;
  }

  private showStep(message: ChatMessage) {
    const step = this.answers.length;
    const { questions } = sample[this.chat.language()];
    const question = questions[step];
    const progress = this.chat.t('wa_survey_step', { step: step + 1, total: questions.length });
    message.text = `${progress}\n\n<b>${question.title}</b>`;
    message.rows = question.choices.map((label, choice): Button => ({
      label,
      callbackData: `survey:42:${step}:${choice}`,
      activate: () => this.answerStep(message, step, choice),
    }));
  }

  private answerStep(message: ChatMessage, step: number, choice: number) {
    if (step !== this.answers.length) return this.alert('survey_callback_previous');
    this.answers.push(choice);
    if (this.complete) {
      this.chat.creditDays(3);
      message.text = this.chat.t('wa_survey_thanks');
      message.rows = undefined;
    } else {
      this.showStep(message);
    }
  }
}
