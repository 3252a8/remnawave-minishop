// Retry only a known failed stylesheet. Keep its position in the cascade and
// the same node so that references held by other views stay valid.
const failed = new WeakSet<HTMLLinkElement>();

export function watchPluginStyle(link: HTMLLinkElement): void {
  let retries = 0;
  link.onload = () => failed.delete(link);
  link.onerror = () => {
    failed.add(link);
    if (retries++ === 0)
      setTimeout(() => {
        if (link.isConnected) retryPluginStyle(link);
      }, 2000);
  };
}

export function retryPluginStyle(link: HTMLLinkElement): void {
  if (!failed.delete(link)) return;
  const href = link.href;
  link.removeAttribute("href");
  link.href = href;
}
