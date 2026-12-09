import type { Attachment } from "svelte/attachments";
import { openRowOnClick } from "$lib/admin/openRowOnClick";

// The user name is the keyboard action. A click on the surrounding row or card
// also opens it, without absorbing clicks on the selection control.
export function openUserOnClick(open: () => void): Attachment<HTMLElement> {
  return openRowOnClick(open, ".user-select-cell");
}
