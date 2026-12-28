/**
 * What plugins tell the cabinet's look (`host.appearance.signal`): an event of the
 * plugin goes on until a moment, with a shape for the effects that take it («the
 * holiday of the wheel: hearts»). A theme's effect with `when: event:<plugin>.<event>`
 * runs while its event goes on (`lib/theme/effects.ts`).
 *
 * The signals are remembered on the device until they end, so the next start draws
 * the effect at once instead of waiting for the plugin's code; the day of the year
 * (UTC) is kept here too, so a long session crosses midnight into the right dates.
 */
import { FALL_SHAPES, todayUtc, type FallShape } from "$lib/theme/effects";

export type AppearanceSignal = { until: number; shape?: FallShape };

const STORAGE_KEY = "rw_webapp_appearance_signals_v1";
const NAME = /^[a-z0-9][a-z0-9_.-]{0,63}\.[a-z][a-z0-9_-]{0,31}$/;
/** A signal without an end lasts this long: the plugin repeats it while its event goes on. */
const DEFAULT_LEASE_MS = 6 * 60 * 60 * 1000;
const MAX_LEASE_MS = 60 * 24 * 60 * 60 * 1000;

function read(): Record<string, AppearanceSignal> {
  if (typeof window === "undefined") return {};
  try {
    const raw = JSON.parse(window.localStorage?.getItem(STORAGE_KEY) || "{}") as unknown;
    const out: Record<string, AppearanceSignal> = {};
    if (!raw || typeof raw !== "object") return out;
    for (const [name, value] of Object.entries(raw as Record<string, AppearanceSignal>))
      if (NAME.test(name) && value && Number(value.until) > Date.now())
        out[name] = { until: Number(value.until), shape: shapeOf(value.shape) };
    return out;
  } catch {
    return {};
  }
}

function write(signals: Record<string, AppearanceSignal>): void {
  try {
    window.localStorage?.setItem(STORAGE_KEY, JSON.stringify(signals));
  } catch {
    /* Private mode: the effect waits for the plugin next time. */
  }
}

function shapeOf(value: unknown): FallShape | undefined {
  return (FALL_SHAPES as readonly unknown[]).includes(value) && value !== "event"
    ? (value as FallShape)
    : undefined;
}

export const appearanceState = $state({ signals: read(), today: todayUtc() });

/**
 * A plugin says its event goes on (`detail`: when it ends, ISO or ms, and a shape),
 * or that it ended (`null`). `owner` is the plugin's id, as the host knows it.
 */
export function signalAppearance(owner: string, name: string, detail: unknown): void {
  const key = `${owner}.${name}`;
  if (!NAME.test(key)) throw new Error("invalid_appearance_signal");
  const next = { ...appearanceState.signals };
  if (detail === null || detail === undefined) delete next[key];
  else {
    const raw = detail as { until?: unknown; shape?: unknown };
    const end = typeof raw.until === "number" ? raw.until : Date.parse(String(raw.until ?? ""));
    const now = Date.now();
    const until = Number.isFinite(end) ? Math.min(end, now + MAX_LEASE_MS) : now + DEFAULT_LEASE_MS;
    if (until <= now) delete next[key];
    else next[key] = { until, shape: shapeOf(raw.shape) };
  }
  appearanceState.signals = next;
  write(next);
}

/** The signals going on now. */
export function activeSignals(now = Date.now()): Record<string, AppearanceSignal> {
  return Object.fromEntries(
    Object.entries(appearanceState.signals).filter(([, signal]) => signal.until > now)
  );
}

/** Keeps the day and the signals current in a long session; returns what stops it. */
export function watchAppearanceTime(): () => void {
  const tick = () => {
    const today = todayUtc();
    if (today !== appearanceState.today) appearanceState.today = today;
    const signals = activeSignals();
    if (Object.keys(signals).length !== Object.keys(appearanceState.signals).length)
      appearanceState.signals = signals;
  };
  const timer = window.setInterval(tick, 60_000);
  return () => window.clearInterval(timer);
}
