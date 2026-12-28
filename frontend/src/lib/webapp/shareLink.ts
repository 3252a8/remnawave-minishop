/**
 * «Share» of a link: the window of the system where there is one; without it the link is
 * copied and the notice says so. A window closed by the customer copies nothing.
 */
export async function shareLink(url: string, copy: (url: string) => unknown): Promise<void> {
  if (!url) return;
  if (typeof navigator !== "undefined" && typeof navigator.share === "function")
    try {
      await navigator.share({ url });
      return;
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") return;
    }
  await copy(url);
}
