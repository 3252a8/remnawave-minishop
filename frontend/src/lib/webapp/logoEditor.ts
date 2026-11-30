export type LogoMode = "desktop" | "mobile";
export type LogoSize = { width: number; height: number };
export type LogoSizes = Record<LogoMode, LogoSize>;
export type LogoSession = { id: string; sizes: LogoSizes };
export const logoChannel = (id: string) => "minishop-logo-editor-" + id;
const prefix = "minishop-logo-draft-";

export function logoLimit(value: number): number {
  return Math.min(300, Math.max(50, Math.round(value / 5) * 5));
}

export function validLogoSizes(value: unknown): value is LogoSizes {
  if (!value || typeof value !== "object") return false;
  return (["desktop", "mobile"] as const).every((mode) => {
    const size = Reflect.get(value, mode);
    return (
      size &&
      ["height", "width"].every(
        (axis) => Number.isFinite(size[axis]) && logoLimit(size[axis]) === size[axis]
      )
    );
  });
}

export function startLogoSession(target: string, sizes: LogoSizes): { id: string; url: string } {
  const key = crypto.randomUUID();
  const url = new URL(target, location.href);
  url.searchParams.set("logo_editor", key);
  for (let i = localStorage.length - 1; i >= 0; i--) {
    const existing = localStorage.key(i);
    if (existing?.startsWith(prefix)) {
      try {
        if (JSON.parse(localStorage.getItem(existing) || "{}").expires < Date.now())
          localStorage.removeItem(existing);
      } catch {
        localStorage.removeItem(existing);
      }
    }
  }
  localStorage.setItem(prefix + key, JSON.stringify({ expires: Date.now() + 3_600_000, sizes }));
  return { id: key, url: url.href };
}

export function currentLogoSession(): LogoSession | null {
  if (typeof window === "undefined") return null;
  const url = new URL(window.location.href);
  const id = url.searchParams.get("logo_editor");
  if (!id || !/^[0-9a-f-]{36}$/i.test(id)) return null;
  try {
    const raw = localStorage.getItem(prefix + id);
    localStorage.removeItem(prefix + id);
    url.searchParams.delete("logo_editor");
    window.history.replaceState(window.history.state, "", url);
    const value = JSON.parse(raw || "null");
    return value?.expires > Date.now() && validLogoSizes(value.sizes)
      ? { id, sizes: value.sizes }
      : null;
  } catch {
    return null;
  }
}
