import type { Attachment } from "svelte/attachments";

// Reports whether the element's content no longer fits its own height, i.e. the
// screen has to scroll. It re-measures whenever the element or a child resizes.
export function watchOverflow(report: (overflowing: boolean) => void): Attachment<HTMLElement> {
  return (element) => {
    const measure = () => report(element.scrollHeight > element.clientHeight + 1);
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    for (const child of element.children) observer.observe(child);
    measure();
    return () => observer.disconnect();
  };
}
