// How many devices an account had the last time its list was shown on this
// device. The profile does not carry the count, so the first visit to Devices
// after a start showed a one-line "Loading devices..." card that the list then
// replaced, pushing everything below. With the count the screen draws that
// many placeholder cards of the real card's shape instead. Only a number is
// kept, never the devices themselves.

const KEY_PREFIX = "minishop:devices-count:";
// Placeholders are drawn for what fits the first screen; more would only be
// replaced off screen.
export const DEVICE_PLACEHOLDERS_MAX = 3;

export function rememberedDevicesCount(account: string): number {
  if (!account) return 0;
  try {
    const value = Number(window.localStorage?.getItem(KEY_PREFIX + account));
    return Number.isInteger(value) && value > 0 ? Math.min(value, DEVICE_PLACEHOLDERS_MAX) : 0;
  } catch {
    return 0;
  }
}

export function rememberDevicesCount(account: string, count: number): void {
  if (!account || !Number.isInteger(count) || count < 0) return;
  try {
    const key = KEY_PREFIX + account;
    if (count === 0) window.localStorage?.removeItem(key);
    else window.localStorage?.setItem(key, String(Math.min(count, DEVICE_PLACEHOLDERS_MAX)));
  } catch {
    // Blocked site data: the next first visit shows the loading card again.
  }
}
