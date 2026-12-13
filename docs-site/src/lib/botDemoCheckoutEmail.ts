import type { Button, ChatMessage, Messages } from './botDemoConversation';

export const checkoutEmailKeys = [
  'wa_checkout_email_bot_start', 'wa_checkout_email_bot_begin', 'wa_checkout_email_bot_address',
  'wa_checkout_email_bot_code', 'wa_checkout_email_bot_error', 'wa_checkout_email_bot_conflict',
  'wa_checkout_email_bot_merge', 'wa_checkout_email_bot_other', 'wa_checkout_email_bot_verified',
  'wa_checkout_email_bot_resume', 'wa_resend_code', 'wa_email_sent_to', 'cancel_button',
  'telegram_confirmation_expired',
] as const;

type EmailKey = typeof checkoutEmailKeys[number];
type Step = 'address' | 'code' | 'merge' | 'done';
type Host = {
  phrases: () => Messages;
  append: (text:string, rows?:Button[]) => ChatMessage;
  acceptText: (listener?: (input:string)=>void) => void;
  notice: (text:string) => void;
  mainMenu: (message:ChatMessage) => void;
};

/** Mirrors `bot/handlers/user/checkout_email.py`, including its resend, other-address and cancel exits. */
export class CheckoutEmailDemo {
  private verified = false;
  private revision = 0;

  constructor(private readonly host: Host) {}

  reset() {
    this.revision++;
    this.verified = false;
  }

  pay(scenario:string, current:()=>boolean, resume:()=>void) {
    if (!current()) return;
    if (this.verified || (scenario !== 'checkout-email' && scenario !== 'checkout-email-merge')) {
      resume(); return;
    }
    const flow = ++this.revision;
    const text = (key:EmailKey, values:Record<string, string> = {}) =>
      this.host.phrases()[key].replace(/\{(\w+)\}/g, (match, name:string) => values[name] ?? match);
    const valid = () => current() && this.revision === flow;
    const expired = () => this.host.notice(text('telegram_confirmation_expired'));
    let step:Step = 'address';
    let address = '';
    const once = (key:EmailKey, action:()=>void, at?:Step):Button => {
      let used=false;
      return {label:text(key),activate:()=>{
        if (!valid() || used || (at && step !== at)) {expired();return;}
        used=true;action();
      }};
    };
    const input = (action:(value:string)=>void) => this.host.acceptText(value=>{
      if (valid()) action(value);
      else this.host.acceptText();
    });
    // `main_action:back_to_main` always clears the flow and turns its message into the main menu.
    const cancel = (message:ChatMessage):Button => ({label:text('cancel_button'),activate:()=>{
      if (this.revision === flow) {this.revision++;this.host.acceptText();}
      this.host.mainMenu(message);
    }});
    const other:Button = {label:text('wa_checkout_email_bot_other'),activate:()=>{
      if (!valid()) {expired();return;}
      if (step === 'done') {this.host.notice(text('wa_checkout_email_bot_error'));return;}
      askAddress();
    }};
    const resend:Button = {label:text('wa_resend_code'),activate:()=>{
      if (valid() && step === 'code') this.host.notice(text('wa_email_sent_to', {email:address}));
      else this.host.notice(text('wa_checkout_email_bot_error'));
    }};
    const say = (body:string, rows:(message:ChatMessage)=>Button[]) => {
      const message = this.host.append(body);
      message.rows = rows(message);
    };
    const finish = () => {
      step = 'done';
      this.verified = true;
      this.host.acceptText();
      this.host.append(text('wa_checkout_email_bot_verified'), [once('wa_checkout_email_bot_resume',resume)]);
    };
    let expires = 0;
    const conflict = () => say(text('wa_checkout_email_bot_conflict'), message => [
      once('wa_checkout_email_bot_merge', () => {
        if (Date.now() > expires) expired();
        else finish();
      }, 'merge'), other, cancel(message),
    ]);
    const codeExits = (message:ChatMessage) => [resend, other, cancel(message)];
    const askCode = () => {
      step = 'code';
      say(text('wa_checkout_email_bot_code'), codeExits);
      input(code=>{
        if (code.trim() !== '123456') {say(text('wa_checkout_email_bot_error'), codeExits);return;}
        if (scenario !== 'checkout-email-merge') {finish();return;}
        step = 'merge';
        expires = Date.now() + 300_000;
        conflict();
        input(conflict);
      });
    };
    const askAddress = () => {
      step = 'address';
      say(text('wa_checkout_email_bot_address'), message => [cancel(message)]);
      input(value=>{
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim())) {
          say(text('wa_checkout_email_bot_error'), message => [cancel(message)]);return;
        }
        address = value.trim().toLowerCase();
        askCode();
      });
    };
    this.host.acceptText();
    this.host.append(text('wa_checkout_email_bot_start'), [once('wa_checkout_email_bot_begin', askAddress)]);
  }
}
