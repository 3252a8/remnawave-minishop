type InstallPrompt = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};
let pending = $state<InstallPrompt | null>(null);
let installed = $state(false);
const platform = () => navigator as Navigator & { standalone?: boolean };
export function standalone() {
  return (
    installed ||
    platform().standalone === true ||
    window.matchMedia("(display-mode: standalone)").matches
  );
}
export function inTelegram() {
  return Boolean(
    (window as Window & { Telegram?: { WebApp?: { initData?: string } } }).Telegram?.WebApp
      ?.initData
  );
}
export function installPlatform() {
  return /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)
    ? "ios"
    : /android/i.test(navigator.userAgent)
      ? "android"
      : "desktop";
}
export function listenForInstall(prefix = "") {
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    pending = event as InstallPrompt;
  });
  window.addEventListener("appinstalled", () => {
    installed = true;
    pending = null;
  });
  if (
    window.isSecureContext &&
    "serviceWorker" in navigator &&
    !inTelegram() &&
    window.self === window.top
  ) {
    void navigator.serviceWorker
      .register(prefix + "/webapp-sw.js", { scope: prefix + "/" })
      .catch(() => {});
  }
}
export async function requestInstall(): Promise<boolean> {
  const choice = pending;
  if (!choice) return false;
  pending = null;
  try {
    await choice.prompt();
    await choice.userChoice;
    return true;
  } catch {
    return false;
  }
}
