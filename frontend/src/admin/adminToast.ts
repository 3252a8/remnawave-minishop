/**
 * The admin shows toasts through the app shell's `onToast`. Code outside the
 * component tree (runtime plugin views) reaches it through this hand-off.
 */

type ToastHandler = (message: string) => void;

let handler: ToastHandler | null = null;

export function setAdminToast(next: ToastHandler): () => void {
  handler = next;
  return () => {
    if (handler === next) handler = null;
  };
}

export function adminToast(message: string): void {
  const text = String(message ?? "").trim();
  if (text) handler?.(text);
}
