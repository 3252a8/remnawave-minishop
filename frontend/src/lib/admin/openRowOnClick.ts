import type { Attachment } from "svelte/attachments";

// A click anywhere on a table row or card opens its record. Controls inside the
// row keep their own action: buttons, links, form fields and anything matching
// `skip`. Keyboard users open the record through the row's own button.
export function openRowOnClick(open: () => void, skip = ""): Attachment<HTMLElement> {
  const controls = ["button", "a", "input", "label", "textarea", skip].filter(Boolean).join(", ");
  return (element) => {
    function handleClick(event: MouseEvent) {
      if (
        event.defaultPrevented ||
        !(event.target instanceof Element) ||
        event.target.closest(controls) ||
        window.getSelection()?.toString()
      ) {
        return;
      }
      open();
    }

    element.addEventListener("click", handleClick);
    return () => element.removeEventListener("click", handleClick);
  };
}
