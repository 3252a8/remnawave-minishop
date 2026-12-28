/** Public API for trusted theme adapters. This is a lifecycle contract, not a sandbox. */
import type { ThemeEffectPart, ThemeEffectSurfaceName } from "$lib/theme/effectTargets";
import type { SubscriptionState, TrafficState } from "$lib/theme/shellStates";

/** A surface the Core keeps under the content, or a part to lay a layer over. */
export type ThemeEffectTarget = ThemeEffectSurfaceName | ThemeEffectPart;
export interface ThemeEffectContext {
  variant: "light" | "dark";
  colors: Record<string, string>;
  language: string;
  reducedMotion: boolean;
  /**
   * What the shell says in `data-screen`, `data-sub` and `data-traffic` (theme contract).
   * Absent in the Core versions before these fields.
   */
  screen?: string;
  sub?: SubscriptionState;
  traffic?: TrafficState;
}
/** The fields of the context that change while the customer uses the Mini App. */
export type ThemeEffectState = Required<Pick<ThemeEffectContext, "screen" | "sub" | "traffic">>;
export interface ThemeEffectInstance {
  update(context: ThemeEffectContext): void | Promise<void>;
  dispose(): void | Promise<void>;
  /**
   * `true` asks for `update()` when `screen`, `sub` or `traffic` changes too. Without it
   * the fields are in the context, but only a change of the look calls `update()`.
   */
  watchState?: boolean;
}
export interface ThemeEffectHost {
  signal: AbortSignal;
  targets(name: ThemeEffectTarget): HTMLElement[];
  watchTargets(callback: () => void): () => void;
  asset(name: string): string;
  listen(target: EventTarget, name: string, callback: EventListener): () => void;
  animation(callback: (time: number) => void): () => void;
  timeout(callback: () => void, milliseconds: number): () => void;
  observe(target: Element, callback: ResizeObserverCallback): () => void;
}
export interface ThemeEffectModule {
  mount(
    host: ThemeEffectHost,
    context: ThemeEffectContext
  ): ThemeEffectInstance | Promise<ThemeEffectInstance>;
}

const SURFACES: readonly string[] = [
  "shell.background",
  "home.header.surface",
  "home.card.surface",
] satisfies ThemeEffectSurfaceName[];
/** The layer over a part: an element of its own, so no rule of the Core takes it for content. */
export const THEME_LAYER = "theme-layer";
const LAYERED = "data-theme-layered";

export function createThemeEffectHost(
  // As the manifest gives them, checked by the server (theme_packages/effects.py).
  allowed: readonly string[],
  assets: Record<string, string>
) {
  const controller = new AbortController();
  const cleanups = new Set<() => void>();
  function register(cleanup: () => void) {
    let active = true;
    const cancel = () => {
      if (!active) return;
      active = false;
      cleanups.delete(cancel);
      cleanup();
    };
    cleanups.add(cancel);
    if (controller.signal.aborted) cancel();
    return cancel;
  }
  /**
   * The layer over a part, made on the first call. The Core may drop it when it draws the
   * part anew: the next call makes another, and `watchTargets` tells of it.
   */
  function layerOver(part: HTMLElement, name: string): HTMLElement {
    const own = Array.from(part.children).find((child) => child.localName === THEME_LAYER);
    if (own) return own as HTMLElement;
    const layer = document.createElement(THEME_LAYER);
    layer.dataset.themeEffectTarget = name;
    layer.setAttribute("aria-hidden", "true");
    if (getComputedStyle(part).position === "static") part.setAttribute(LAYERED, "");
    part.append(layer);
    return layer;
  }
  function targets(name: string): HTMLElement[] {
    if (!allowed.includes(name) || controller.signal.aborted) return [];
    if (SURFACES.includes(name))
      return Array.from(
        document.querySelectorAll<HTMLElement>(`[data-theme-effect-target="${name}"]`)
      );
    return Array.from(document.querySelectorAll<HTMLElement>(`[data-part="${name}"]`), (part) =>
      layerOver(part, name)
    );
  }
  const host: ThemeEffectHost = {
    signal: controller.signal,
    targets,
    asset(name) {
      if (!Object.hasOwn(assets, name)) throw new Error("undeclared_theme_asset");
      return assets[name];
    },
    watchTargets(callback) {
      let previous = allowed.flatMap(targets);
      const observer = new MutationObserver(() => {
        const next = allowed.flatMap(targets);
        if (next.length === previous.length && next.every((item, i) => item === previous[i]))
          return;
        previous = next;
        callback();
      });
      observer.observe(document.body, { childList: true, subtree: true });
      return register(() => observer.disconnect());
    },
    listen(target, name, callback) {
      target.addEventListener(name, callback, { signal: controller.signal });
      return register(() => target.removeEventListener(name, callback));
    },
    animation(callback) {
      let cancelled = false;
      let frame = 0;
      const render = (time: number) => {
        if (cancelled || controller.signal.aborted) return;
        callback(time);
        if (!cancelled && !controller.signal.aborted) frame = requestAnimationFrame(render);
      };
      frame = requestAnimationFrame(render);
      return register(() => {
        cancelled = true;
        cancelAnimationFrame(frame);
      });
    },
    timeout(callback, milliseconds) {
      const timer = window.setTimeout(
        () => {
          cancel();
          if (!controller.signal.aborted) callback();
        },
        Math.max(0, milliseconds)
      );
      const cancel = register(() => clearTimeout(timer));
      return cancel;
    },
    observe(target, callback) {
      const observer = new ResizeObserver(callback);
      observer.observe(target);
      return register(() => observer.disconnect());
    },
  };
  return {
    host,
    dispose() {
      controller.abort();
      for (const cancel of [...cleanups]) {
        try {
          cancel();
        } catch {
          /* Continue releasing the other owned resources. */
        }
      }
      for (const layer of document.querySelectorAll(THEME_LAYER)) layer.remove();
      for (const part of document.querySelectorAll(`[${LAYERED}]`)) part.removeAttribute(LAYERED);
    },
  };
}
